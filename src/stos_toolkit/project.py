"""STOS-Toolkit projects: a manifest of how the graphics of a project are made, and the build that makes them.

A project is a folder (it can be a STOS Studio project).  Its manifest `stos-toolkit.json` lists items; each item says
"make this output file from these source files with these settings":

    {"version": 1,
     "items": [
       {"name": "balls", "type": "sprites", "source": "art/balls_sheet.png", "output": "assets/BALLS.MBK",
        "settings": {"grid": true, "cell": [32, 32], "margin": 1, "spacing": 1,
                     "transparent": "#ff00ff", "hotspot": "bottom"}},
       {"name": "title", "type": "screen", "source": "art/title.png", "output": "assets/TITLE.MBK",
        "settings": {"dither": "ordered"}},
       {"name": "tune", "type": "copy", "source": "music/tune.mbk", "output": "assets/TUNE.MBK"}]}

Item types: "sprites" (picture or sheet -> sprite bank .MBK/.SPR), "screen" (picture -> .NEO/.PI1/.PAC/.MBK, chosen by
the output name), "copy" (the file is copied as it is: music, data...).  The settings are the ones of the converters
(convert_job.ScreenSettings / SpriteSettings); colours are written "#rrggbb"; only settings that differ from the
default need to be listed.

build() makes what is missing or out of date and leaves the rest alone.  What it remembers (a hash of the sources and
settings, and of the output it wrote) is kept in `.stos-toolkit/state.json`.  It never silently overwrites a file that was
changed by hand since the last build, or one that this project did not build: use force=True for that.
See docs/project-manifest.md.
"""
import hashlib
import json
import os
import re
import tempfile
from dataclasses import dataclass, field, fields

from .convert_job import (ScreenSettings, SpriteSettings, convert_screen, convert_sprites, sprite_bank_bytes)
from .png_convert import palette_from_file
from .png_sprites import apply_transparent_colour, build_sprite_bank
from .screen import screen_bytes
from .screen_to_png import open_picture

MANIFEST_NAME = "stos-toolkit.json"
STATE_DIR = ".stos-toolkit"
STATE_NAME = "state.json"
MANIFEST_VERSION = 1
ENGINE_VERSION = 1             # raise it when the converters change their results: everything is then rebuilt
ITEM_TYPES = ("sprites", "screen", "copy")

# Atari TOS file names: up to 8 characters, a dot, up to 3 characters
_NAME_CHARS = r"[A-Za-z0-9_!#$%&'()@^{}~-]"
ATARI_NAME = re.compile(r"^%s{1,8}(\.%s{0,3})?$" % (_NAME_CHARS, _NAME_CHARS))

# item statuses
UP_TO_DATE, OUT_OF_DATE, MISSING = "up to date", "out of date", "missing"
EDITED, UNMANAGED, NO_SOURCE = "edited by hand", "not built by this project", "source missing"
BUILT, FAILED = "built", "failed"


class ProjectError(ValueError):
    """Something is wrong with the manifest or the project folder (the message says what)."""


# ---- settings <-> JSON ---------------------------------------------------------------------
def parse_colour(text, where="colour"):
    """'#rrggbb' -> (r, g, b)"""
    if not isinstance(text, str) or not re.fullmatch(r"#?[0-9a-fA-F]{6}", text):
        raise ProjectError('%s must look like "#rrggbb", got %r' % (where, text))
    text = text.lstrip("#")
    return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))


def colour_text(rgb):
    return "#%02x%02x%02x" % tuple(rgb)


_COLOUR_FIELDS = {"bars_colour", "transparent", "colour0"}          # one colour (or null)
_SETTINGS_CLASSES = {"screen": ScreenSettings, "sprites": SpriteSettings}


def settings_from_dict(kind, data):
    """JSON settings (a dict) -> ScreenSettings / SpriteSettings. Unknown keys are an error (they are usually typos)."""
    cls = _SETTINGS_CLASSES[kind]
    if not isinstance(data, dict):
        raise ProjectError("settings must be an object")
    known = {f.name for f in fields(cls)}
    unknown = sorted(set(data) - known)
    if unknown:
        raise ProjectError("unknown setting(s) for %s: %s (known: %s)" % (kind, ", ".join(unknown), ", ".join(sorted(known))))
    values = {}
    for key, value in data.items():
        where = "setting '%s'" % key
        if key in _COLOUR_FIELDS:
            values[key] = None if value is None else parse_colour(value, where)
        elif key == "include":
            if not isinstance(value, list):
                raise ProjectError("%s must be a list of colours" % where)
            values[key] = [parse_colour(v, where) for v in value]
        elif key == "cell":
            if isinstance(value, str) and re.fullmatch(r"\d+x\d+", value.lower()):
                value = [int(v) for v in value.lower().split("x")]
            if not (isinstance(value, list) and len(value) == 2 and all(isinstance(v, int) and v > 0 for v in value)):
                raise ProjectError('%s must be [width, height] or "32x32"' % where)
            values[key] = tuple(value)
        else:
            values[key] = value
    return cls(**values)


def settings_to_dict(settings):
    """ScreenSettings / SpriteSettings -> JSON dict with only the settings that differ from the defaults."""
    default = type(settings)()
    out = {}
    for f in fields(settings):
        value, base = getattr(settings, f.name), getattr(default, f.name)
        if value == base:
            continue
        if f.name in _COLOUR_FIELDS:
            out[f.name] = None if value is None else colour_text(value)
        elif f.name == "include":
            out[f.name] = [colour_text(c) for c in value]
        elif f.name == "cell":
            out[f.name] = list(value)
        else:
            out[f.name] = value
    return out


# ---- the manifest ----------------------------------------------------------------------------
@dataclass
class Item:
    name: str
    type: str
    sources: list                       # paths relative to the project folder
    output: str                         # path relative to the project folder
    settings: dict = field(default_factory=dict)      # as in the manifest (JSON)

    def to_json(self):
        data = {"name": self.name, "type": self.type,
                "source": self.sources[0] if len(self.sources) == 1 else list(self.sources),
                "output": self.output}
        if self.settings:
            data["settings"] = self.settings
        return data


DEFAULT_ART, DEFAULT_ASSETS = "art", "assets"


def check_folder_name(root, name, what):
    """A folder name from the manifest or the command line: relative, inside the project, written with '/'.
    Returns the cleaned name; raises ProjectError otherwise."""
    if not isinstance(name, str) or not name.strip() or os.path.isabs(name):
        raise ProjectError("%s must be a folder name relative to the project, got %r" % (what, name))
    clean = name.strip().replace("\\", "/").strip("/")
    full = os.path.abspath(os.path.join(root, clean))
    if not clean or clean in (".", "..") or os.path.commonpath([os.path.abspath(root), full]) != os.path.abspath(root) \
            or full == os.path.abspath(root):
        raise ProjectError("%s %r must be a folder inside the project" % (what, name))
    return clean


class Project:
    def __init__(self, root, items=None, art_folder=DEFAULT_ART, assets_folder=DEFAULT_ASSETS):
        self.root = os.path.abspath(root)
        self.items = list(items or [])
        self.art_folder = art_folder             # where source pictures go (new pictures are copied here)
        self.assets_folder = assets_folder       # where built files go (what STOS Studio copies on Run)

    # -- paths ---
    def resolve(self, rel, what="path"):
        """A path from the manifest -> absolute path, which must stay inside the project folder."""
        if not isinstance(rel, str) or not rel or os.path.isabs(rel):
            raise ProjectError("%s must be a path relative to the project folder, got %r" % (what, rel))
        full = os.path.abspath(os.path.join(self.root, rel))
        if os.path.commonpath([self.root, full]) != self.root:
            raise ProjectError("%s %r is outside the project folder" % (what, rel))
        return full

    def item(self, name):
        for it in self.items:
            if it.name == name:
                return it
        raise ProjectError("no item named %r (items: %s)" % (name, ", ".join(i.name for i in self.items) or "none"))

    # -- reading and writing the manifest ---
    @classmethod
    def load(cls, root):
        path = os.path.join(root, MANIFEST_NAME)
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            raise ProjectError("no %s in %s (use --init to start a project)" % (MANIFEST_NAME, root))
        except (OSError, json.JSONDecodeError) as exc:
            raise ProjectError("cannot read %s: %s" % (path, exc))
        return cls.from_dict(root, data)

    @classmethod
    def from_dict(cls, root, data):
        project = cls(root)
        if not isinstance(data, dict):
            raise ProjectError("the manifest must be a JSON object")
        unknown = sorted(set(data) - {"version", "items", "art_folder", "assets_folder"})
        if unknown:
            raise ProjectError("unknown key(s) in the manifest: %s" % ", ".join(unknown))
        if data.get("version", MANIFEST_VERSION) != MANIFEST_VERSION:
            raise ProjectError("this manifest has version %r; this toolkit reads version %d" % (data.get("version"), MANIFEST_VERSION))
        project.art_folder = check_folder_name(root, data.get("art_folder", DEFAULT_ART), '"art_folder"')
        project.assets_folder = check_folder_name(root, data.get("assets_folder", DEFAULT_ASSETS), '"assets_folder"')
        items = data.get("items", [])
        if not isinstance(items, list):
            raise ProjectError('"items" must be a list')
        for index, raw in enumerate(items, start=1):
            project.items.append(project._parse_item(raw, index))
        project.validate()
        return project

    def _parse_item(self, raw, index):
        if not isinstance(raw, dict):
            raise ProjectError("item %d must be an object" % index)
        unknown = sorted(set(raw) - {"name", "type", "source", "output", "settings"})
        name = raw.get("name", "#%d" % index)
        where = "item %r" % name
        if unknown:
            raise ProjectError("%s: unknown key(s): %s" % (where, ", ".join(unknown)))
        for key in ("name", "type", "source", "output"):
            if key not in raw:
                raise ProjectError("%s: missing %r" % (where, key))
        if not isinstance(raw["name"], str) or not raw["name"].strip():
            raise ProjectError("item %d: name must be a non-empty text" % index)
        if raw["type"] not in ITEM_TYPES:
            raise ProjectError("%s: type must be one of %s, got %r" % (where, ", ".join(ITEM_TYPES), raw["type"]))
        source = raw["source"]
        sources = [source] if isinstance(source, str) else source
        if not (isinstance(sources, list) and sources and all(isinstance(s, str) for s in sources)):
            raise ProjectError('%s: "source" must be a file name or a list of file names' % where)
        item = Item(raw["name"], raw["type"], list(sources), raw["output"], raw.get("settings", {}) or {})
        try:
            for src in item.sources:
                self.resolve(src, "source")
            self.resolve(item.output, "output")
            if item.type == "copy":
                if item.settings:
                    raise ProjectError('"copy" items have no settings')
                if len(item.sources) != 1:
                    raise ProjectError('"copy" items take exactly one source')
            else:
                settings_from_dict(item.type, item.settings)      # checks the keys and the values' shape
                if item.type == "screen" and len(item.sources) != 1:
                    raise ProjectError('"screen" items take exactly one source')
                if item.type == "sprites" and len(item.sources) > 1 and item.settings.get("grid"):
                    raise ProjectError('a sprite sheet ("grid": true) takes exactly one source')
                if item.type == "sprites" and len(item.sources) > 1 and item.settings.get("auto"):
                    raise ProjectError('a sprite sheet ("auto": true) takes exactly one source')
                if item.type == "sprites" and item.settings.get("auto") and item.settings.get("grid"):
                    raise ProjectError('use either "auto" or "grid" to cut a sheet, not both')
            self._check_output_name(item)
        except ProjectError as exc:
            raise ProjectError("%s: %s" % (where, exc))
        return item

    @staticmethod
    def _check_output_name(item):
        base = os.path.basename(item.output)
        if not ATARI_NAME.match(base):
            raise ProjectError("the output name %r is not an Atari name (up to 8 letters, a dot, up to 3 letters)" % base)
        ext = os.path.splitext(base)[1].lower()
        allowed = {"sprites": (".mbk", ".spr"), "screen": (".neo", ".pi1", ".pac", ".mbk"), "copy": None}[item.type]
        if allowed and ext not in allowed:
            raise ProjectError("an output of type %r must end with %s, not %r" % (item.type, " / ".join(allowed), ext))

    def validate(self):
        names, outputs = set(), set()
        for item in self.items:
            if item.name in names:
                raise ProjectError("two items are named %r" % item.name)
            names.add(item.name)
            key = os.path.normcase(os.path.normpath(item.output))
            if key in outputs:
                raise ProjectError("two items write the same output file %r" % item.output)
            outputs.add(key)

    def to_dict(self):
        data = {"version": MANIFEST_VERSION}
        if self.art_folder != DEFAULT_ART:               # only written when they differ from the defaults
            data["art_folder"] = self.art_folder
        if self.assets_folder != DEFAULT_ASSETS:
            data["assets_folder"] = self.assets_folder
        data["items"] = [i.to_json() for i in self.items]
        return data

    def save(self):
        write_atomic(os.path.join(self.root, MANIFEST_NAME),
                     (json.dumps(self.to_dict(), indent=2, ensure_ascii=False) + "\n").encode("utf-8"))


# ---- small file helpers ---------------------------------------------------------------------
def write_atomic(path, data):
    """Write a file so that it is either completely written or not changed (temp file + rename)."""
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=folder, prefix=".tmp-")
    try:
        with os.fdopen(handle, "wb") as f:
            f.write(data)
        os.replace(temp, path)
    except BaseException:
        if os.path.exists(temp):
            os.remove(temp)
        raise


def file_hash(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def init_project(root, assets=DEFAULT_ASSETS, art=DEFAULT_ART):
    """Start a project in a folder: a manifest and the folders for sources (art) and outputs (assets).
    The folder is created if it is missing; files that are already there are not touched."""
    os.makedirs(root, exist_ok=True)
    if os.path.exists(os.path.join(root, MANIFEST_NAME)):
        raise ProjectError("%s already exists in %s" % (MANIFEST_NAME, root))
    assets = check_folder_name(root, assets, "the assets folder")
    art = check_folder_name(root, art, "the art folder")
    if assets == art:
        raise ProjectError("the art folder and the assets folder must be different")
    for folder in (art, assets):
        os.makedirs(os.path.join(root, folder), exist_ok=True)
    project = Project(root, art_folder=art, assets_folder=assets)
    project.save()
    return project


STATE_IGNORE = STATE_DIR + "/"
_STATE_IGNORE_FORMS = {STATE_DIR, STATE_DIR + "/", "/" + STATE_DIR, "/" + STATE_DIR + "/", STATE_DIR + "/*"}


def gitignore_needs_state_folder(root):
    """True if the project has a .gitignore that does not list the Toolkit's state folder yet.
    (No .gitignore: False; we never create one.)"""
    path = os.path.join(root, ".gitignore")
    try:
        with open(path, "r", encoding="utf-8") as f:
            return not any(line.strip() in _STATE_IGNORE_FORMS for line in f)
    except OSError:
        return False


def add_state_folder_to_gitignore(root):
    """Add the Toolkit's state folder to the project's .gitignore (which must exist)."""
    path = os.path.join(root, ".gitignore")
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    if text and not text.endswith("\n"):
        text += "\n"
    write_atomic(path, (text + STATE_IGNORE + "\n").encode("utf-8"))


# ---- what was built before ---------------------------------------------------------------------------
class State:
    """Remembers, for every item, a hash of its inputs and of the output file written by the last build."""

    def __init__(self, root):
        self.path = os.path.join(root, STATE_DIR, STATE_NAME)
        self.items = {}
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and isinstance(data.get("items"), dict):
                self.items = data["items"]
        except (OSError, json.JSONDecodeError):
            pass                                     # no state yet, or unreadable: treat as "nothing built"

    def save(self):
        write_atomic(self.path, (json.dumps({"version": 1, "items": self.items}, indent=2, sort_keys=True) + "\n").encode())


def input_hash(project, item):
    """A hash of everything the output depends on: type, settings, source files, palette file, engine version."""
    digest = hashlib.sha256()
    digest.update(("engine %d\ntype %s\nsettings %s\n" % (
        ENGINE_VERSION, item.type, json.dumps(item.settings, sort_keys=True))).encode())
    files = list(item.sources)
    palette = item.settings.get("palette_file") if item.type != "copy" else None
    if palette:
        files.append(palette)
    for rel in files:
        digest.update(("file %s %s\n" % (rel, file_hash(project.resolve(rel, "file")))).encode())
    return digest.hexdigest()


def item_status(project, item, state):
    """(status, detail) of one item without building anything."""
    for rel in item.sources + ([item.settings["palette_file"]] if item.settings.get("palette_file") else []):
        if not os.path.isfile(project.resolve(rel, "source")):
            return NO_SOURCE, "%s not found" % rel
    output = project.resolve(item.output, "output")
    if not os.path.isfile(output):
        return MISSING, ""
    record = state.items.get(item.name)
    if record is None:
        return UNMANAGED, "exists, but this project did not build it"
    if file_hash(output) != record.get("output"):
        return EDITED, "changed since the last build"
    if input_hash(project, item) != record.get("inputs"):
        return OUT_OF_DATE, ""
    return UP_TO_DATE, ""


# ---- building -------------------------------------------------------------------------------------
@dataclass
class Result:
    name: str
    status: str                 # BUILT, UP_TO_DATE, EDITED, UNMANAGED, NO_SOURCE or FAILED
    message: str = ""
    output: str = ""            # the output path as written in the manifest


def render_item(project, item):
    """Make the output bytes of an item. Returns (bytes, short description). May raise ProjectError / ValueError / OSError."""
    if item.type == "copy":
        with open(project.resolve(item.sources[0], "source"), "rb") as f:
            return f.read(), "copied"
    settings = settings_from_dict(item.type, item.settings)
    images = [open_picture(project.resolve(rel, "source")) for rel in item.sources]
    palette_file = settings.palette_file
    if palette_file:
        settings.palette_file = project.resolve(palette_file, "palette_file")
    if item.type == "screen":
        screen = convert_screen(images[0], settings)
        ext = os.path.splitext(item.output)[1]
        return screen_bytes(screen, ext), "320x200 screen"
    # sprites: one sheet (cut by the settings) or one picture per sprite
    if len(images) == 1:
        bank = convert_sprites(images[0], settings)
    else:
        frames = [apply_transparent_colour(im, settings.transparent) if settings.transparent is not None else im
                  for im in images]
        palette = palette_from_file(settings.palette_file) if settings.palette_file else None
        bank = build_sprite_bank(frames, palette, settings.colours, settings.dither, settings.include,
                                 settings.trim, settings.hotspot, settings.colour0, settings.align)
    return sprite_bank_bytes(bank, item.output), "%d sprite(s)" % len(bank.sprites)


def build_item(project, item, state, force=False):
    """Build one item if it needs it. Never raises for problems with one item: they are returned as FAILED."""
    try:
        status, detail = item_status(project, item, state)
        if status == NO_SOURCE:
            return Result(item.name, NO_SOURCE, detail, item.output)
        if status == UP_TO_DATE and not force:
            return Result(item.name, UP_TO_DATE, "", item.output)
        if status in (EDITED, UNMANAGED) and not force:
            return Result(item.name, status, "%s; use --force to overwrite it" % detail, item.output)
        data, what = render_item(project, item)
        output = project.resolve(item.output, "output")
        write_atomic(output, data)
        state.items[item.name] = {"inputs": input_hash(project, item), "output": file_hash(output)}
        return Result(item.name, BUILT, "%s, %d bytes" % (what, len(data)), item.output)
    except (ProjectError, ValueError, OSError) as exc:
        return Result(item.name, FAILED, str(exc), item.output)


def build(project, only=None, force=False):
    """Build the items that are missing or out of date (all of them with force). Returns a list of Result.

    only: a list of item names to build (default: all). The state file is saved after the run."""
    names = list(only) if only else [i.name for i in project.items]
    chosen = [project.item(name) for name in names]          # unknown names: ProjectError before anything happens
    state = State(project.root)
    results = [build_item(project, item, state, force) for item in chosen]
    if any(r.status == BUILT for r in results):
        state.save()
    return results


def statuses(project):
    """[(item, status, detail)] for every item, without building."""
    state = State(project.root)
    out = []
    for item in project.items:
        try:
            status, detail = item_status(project, item, state)
        except (ProjectError, OSError) as exc:
            status, detail = FAILED, str(exc)
        out.append((item, status, detail))
    return out


# ---- changing a project (used by the workbench; no window code here) ----------------------------------------
def default_output_path(project, stem, kind):
    """'balls_sheet' -> 'assets/BALLS_SH.MBK' (the project's assets folder)."""
    return "%s/%s" % (project.assets_folder, default_output_name(stem, kind))


def default_output_name(stem, kind):
    """A picture's file name stem -> a valid Atari output name, e.g. 'my balls sheet' -> 'MYBALLSS.MBK'."""
    base = re.sub(r"[^A-Za-z0-9_]", "", stem).upper()[:8] or "OUTPUT"
    return base + ".MBK"                       # sprite banks and packed screens are both .MBK by default


def unique_item_name(project, wanted):
    """'balls' -> 'balls', or 'balls2', 'balls3' ... if the name is already used."""
    names = {i.name for i in project.items}
    name, n = wanted, 1
    while name in names:
        n += 1
        name = "%s%d" % (wanted, n)
    return name


def import_source(project, path, folder=None):
    """Make sure a picture is inside the project and return its path relative to the project folder.

    A picture that is already inside the project is used where it is. Another one is copied into `folder` (art/);
    if a different file with that name is already there, a number is added to the new name."""
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        raise ProjectError("%s not found" % path)
    if os.path.commonpath([project.root, path]) == project.root:
        return os.path.relpath(path, project.root).replace(os.sep, "/")
    stem, ext = os.path.splitext(os.path.basename(path))
    target_dir = os.path.join(project.root, folder or project.art_folder)
    candidate, n = os.path.join(target_dir, stem + ext), 1
    while os.path.exists(candidate):
        if file_hash(candidate) == file_hash(path):
            break                                         # the same picture is already there
        n += 1
        candidate = os.path.join(target_dir, "%s%d%s" % (stem, n, ext))
    else:
        with open(path, "rb") as f:
            write_atomic(candidate, f.read())
    return os.path.relpath(candidate, project.root).replace(os.sep, "/")


def settings_for_manifest(project, settings):
    """ScreenSettings / SpriteSettings -> JSON dict for the manifest. A palette file must be inside the project
    (the manifest only holds paths relative to it)."""
    data = settings_to_dict(settings)
    palette = data.get("palette_file")
    if palette:
        full = os.path.abspath(palette if os.path.isabs(palette) else os.path.join(project.root, palette))
        if os.path.commonpath([project.root, full]) != project.root:
            raise ProjectError("the palette file %s is outside the project: copy it into the project folder first" % full)
        data["palette_file"] = os.path.relpath(full, project.root).replace(os.sep, "/")
    return data


def add_item(project, name, kind, sources, output, settings=None):
    """Add an item to the manifest and save it. Raises ProjectError (and changes nothing) if it is not valid."""
    raw = {"name": name, "type": kind, "source": sources[0] if len(sources) == 1 else list(sources), "output": output}
    if settings:
        raw["settings"] = settings
    item = project._parse_item(raw, len(project.items) + 1)          # checks names, paths, settings
    project.items.append(item)
    try:
        project.validate()                                            # names and outputs must stay unique
    except ProjectError:
        project.items.pop()
        raise
    project.save()
    return item


def set_item_settings(project, name, settings):
    """Replace the settings of an item and save the manifest."""
    item = project.item(name)
    old = item.settings
    item.settings = dict(settings)
    try:
        project._parse_item(item.to_json(), 0)                        # checks the new settings
    except ProjectError:
        item.settings = old
        raise
    project.save()
    return item
