"""The single command line entry point:  stos-toolkit <tool> [arguments]

    stos-toolkit build [project]                     build a project's graphics from its manifest
    stos-toolkit workbench [file ...]               all tools in one window, one tab per file
    stos-toolkit sprite-editor [file.MBK]            open the sprite editor (optionally with a bank)
    stos-toolkit converter [picture.png]             the converters in a window, with live preview
    stos-toolkit png-to-screen in.png out.neo ...    convert a picture to an ST screen (.neo, .pi1, packed .pac)
    stos-toolkit screen-to-png in.pi1 out.png        look at an ST screen or packed picture as a PNG
    stos-toolkit png-to-sprites sheet.png out.MBK ...  convert pictures to a sprite bank
    stos-toolkit bank-info bank.MBK [--preview dir]  describe a sprite bank as JSON (sizes, hot spots, palette)
    stos-toolkit list [--json]                       show the tools (--json is meant for other programs,
                                                     for example STOS Studio)

Without installing the command it also works as `python -m stos_toolkit <tool> ...`, and each tool still has
its own module (`python -m stos_toolkit.sprite_editor`, ...).  To add a tool: add one line to TOOLS.

Tools are imported only when used, so the converters work (and start fast) without loading the GUI library.
"""
import importlib
import json
import sys

from . import __version__

# name -> (module, description, file types it opens, needs a window)
TOOLS = {
    "build": ("stos_toolkit.build_tool", "Build the graphics of a project from its manifest (stos-toolkit.json)", [], False),
    "workbench": ("stos_toolkit.workbench", "All tools in one window, one tab per file",
                  [".mbk", ".spr", ".png", ".jpg", ".jpeg", ".bmp", ".gif", ".neo", ".pi1", ".pac"], True),
    "sprite-editor": ("stos_toolkit.sprite_editor", "Sprite editor for STOS sprite banks", [".mbk", ".spr"], True),
    "converter": ("stos_toolkit.converter_window", "Picture converter window: picture to ST screen or sprite bank, with preview",
                  [".png", ".jpg", ".jpeg", ".bmp", ".gif"], True),
    "screen-to-png": ("stos_toolkit.screen_to_png", "Convert an ST screen (.neo / .pi1 / .pac / packed .mbk) to a PNG", [], False),
    "png-to-screen": ("stos_toolkit.png_converter", "Convert a picture to an ST screen (.neo / .pi1)", [], False),
    "bank-info": ("stos_toolkit.bank_info", "Describe a sprite bank as JSON: sprite sizes, hot spots, palette, preview PNGs", [], False),
    "png-to-sprites": ("stos_toolkit.png_to_sprites", "Convert pictures to a STOS sprite bank (.mbk)", [], False),
}


def tool_list():
    """The tools as a list of dictionaries (what `list --json` prints)."""
    return [{"name": name, "description": description, "opens": opens, "gui": gui}
            for name, (_module, description, opens, gui) in TOOLS.items()]


def print_usage(file=None):
    file = file or sys.stdout          # looked up now (not at import time), so redirected output works
    print("usage: stos-toolkit <tool> [arguments]\n", file=file)
    print("tools:", file=file)
    for t in tool_list():
        print("  %-16s %s" % (t["name"], t["description"]), file=file)
    print("\nstos-toolkit <tool> --help   shows the options of a tool", file=file)
    print("stos-toolkit list [--json]   list the tools", file=file)


def run_tool(name, args):
    """Run one tool and return its exit code."""
    module = importlib.import_module(TOOLS[name][0])
    if TOOLS[name][3]:
        # GUI tools take a full argv (program name first), as Qt wants it
        return module.main(["stos-toolkit " + name] + args)
    return module.main(args)


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    if not args or args[0] in ("-h", "--help", "help"):
        print_usage()
        return 0 if args else 2
    command, rest = args[0], args[1:]
    if command in ("-V", "--version", "version"):
        print("stos-toolkit " + __version__)
        return 0
    if command == "list":
        if rest == ["--json"]:
            print(json.dumps(tool_list(), indent=2))
        elif rest == []:
            for t in tool_list():
                print("%-16s %s" % (t["name"], t["description"]))
        else:
            print("usage: stos-toolkit list [--json]", file=sys.stderr)
            return 2
        return 0
    if command not in TOOLS:
        print("stos-toolkit: unknown tool '%s'\n" % command, file=sys.stderr)
        print_usage(sys.stderr)
        return 2
    return run_tool(command, rest) or 0


if __name__ == "__main__":
    sys.exit(main())
