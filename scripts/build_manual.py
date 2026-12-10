"""Build the user's manual as a PDF from docs/manual.md (in the same style as the STOS Studio manual).

    python scripts/build_manual.py [output.pdf]      (default: ~/Desktop/STOS-Toolkit Manual.pdf)
    python scripts/build_manual.py --html            write src/stos_toolkit/help/manual.html (opened by Help > User's manual;
                                                     no Chrome needed). Run it whenever docs/manual.md changes: a test checks it.

Steps: the Markdown is turned into HTML (with the `markdown` package), a cover page with an icon and a contents page
are added, shortcuts get key caps, notes and tips get coloured boxes, and Google Chrome prints the page to PDF.

Needs: the `markdown` package (pip install markdown), Pillow (for the cover icon; a Toolkit dependency already) and
Google Chrome (set CHROME=/path/to/chrome if it is somewhere else). This script is not part of the Toolkit program:
it only makes the PDF.
"""
import base64
import html
import io
import os
import re
import subprocess
import sys
import tempfile
import time

try:
    import markdown
except ImportError:
    sys.exit("This script needs the 'markdown' package: pip install markdown")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
from stos_toolkit import app_icon

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(ROOT, "docs", "manual.md")
OUTPUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] != "--html" else
                         os.path.expanduser("~/Desktop/STOS-Toolkit Manual.pdf"))
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
GITHUB_DOCS = "https://github.com/dimfilhub/STOS-Toolkit/blob/main/docs/"
TAGLINE = ("Graphic tools for making games in STOS BASIC on the Atari ST: sprites, screens and the graphics of "
           "a whole project, from the command line or in one window.")

# The same look as the STOS Studio manual (STOS-Studio/docs/manual/manual.html).
CSS = """
@page { size: A4; margin: 18mm 18mm 20mm 18mm; }
:root { --ink: #1b2340; --accent: #e8483b; --muted: #5a6075; --rule: #d9dce6; --code-bg: #1e1e1e; }
* { box-sizing: border-box; }
body { font-family: -apple-system, "Helvetica Neue", Helvetica, Arial, sans-serif; color: #222; font-size: 10.5pt;
       line-height: 1.5; margin: 0; }
h1, h2, h3 { color: var(--ink); line-height: 1.25; }
h2 { font-size: 17pt; margin: 0 0 8pt; padding-bottom: 4pt; border-bottom: 2px solid var(--accent); break-after: avoid; }
h3 { font-size: 12pt; margin: 14pt 0 4pt; break-after: avoid; }
p { margin: 0 0 7pt; }
ul, ol { margin: 0 0 8pt; padding-left: 18pt; }
li { margin-bottom: 3pt; }
li > p { margin: 0 0 3pt; }
code { font-family: Menlo, Monaco, monospace; font-size: 9pt; background: #f0f1f5; padding: 0.5pt 3pt; border-radius: 3px; }
kbd { font-family: -apple-system, sans-serif; font-size: 8.5pt; border: 1px solid #b8bccb; border-bottom-width: 2px;
      border-radius: 3px; padding: 0 4pt; background: #fafbfc; white-space: nowrap; }
pre { font-family: Menlo, Monaco, monospace; font-size: 8.8pt; line-height: 1.45; background: var(--code-bg);
      color: #d4d4d4; padding: 8pt 10pt; border-radius: 6px; margin: 4pt 0 10pt; white-space: pre-wrap; break-inside: avoid; }
pre code { background: none; padding: 0; font-size: inherit; color: inherit; }
table { border-collapse: collapse; width: 100%; margin: 4pt 0 10pt; font-size: 9.5pt; break-inside: auto; }
th, td { text-align: left; vertical-align: top; padding: 4pt 6pt; border-bottom: 1px solid var(--rule); }
th { background: #eef0f6; color: var(--ink); }
tr { break-inside: avoid; }
a { color: inherit; text-decoration: none; border-bottom: 1px dotted #9aa0b5; }
.note { border-left: 4px solid #f5a623; background: #fff8ea; padding: 6pt 10pt; margin: 6pt 0 10pt;
        border-radius: 0 4px 4px 0; break-inside: avoid; }
.tip { border-left: 4px solid #3b8de8; background: #eef5fd; padding: 6pt 10pt; margin: 6pt 0 10pt;
       border-radius: 0 4px 4px 0; break-inside: avoid; }
section { break-before: page; }
section.first { break-before: auto; }
.cover { height: 250mm; display: flex; flex-direction: column; justify-content: center; align-items: center; text-align: center; }
.cover img { width: 46mm; height: 46mm; image-rendering: pixelated; margin-bottom: 14mm; }
.cover h1 { font-size: 34pt; margin: 0 0 4mm; }
.cover .sub { font-size: 14pt; color: var(--muted); margin-bottom: 18mm; }
.cover .small { font-size: 9.5pt; color: var(--muted); max-width: 130mm; }
.toc .intro { margin-bottom: 12pt; }
.toc ol { list-style: none; padding: 0; font-size: 11pt; }
.toc li { display: flex; border-bottom: 1px dotted #c5c9d6; padding: 3pt 0; margin: 0; }
.toc li a { flex: 1; border: none; }
"""


def make_icon():
    """The Toolkit's icon (src/stos_toolkit/app_icon.py) as a PNG data URI."""
    return "data:image/png;base64," + base64.b64encode(app_icon.png_bytes(256)).decode("ascii")


def github_style(text):
    """GitHub lets a list start right after a paragraph and nests lists by 2 spaces; python-markdown needs a blank
    line and 4 spaces. Change the text so it reads the same way GitHub does."""
    out, in_code = [], False
    item = re.compile(r"^(\s*)([-*]|\d+\.) ")
    for line in text.split("\n"):
        if line.lstrip().startswith("```"):
            in_code = not in_code
        if not in_code:
            m = item.match(line)
            if m:
                if m.group(1):
                    line = "    " + line.lstrip()            # a nested item: 4 spaces
                prev = out[-1] if out else ""
                after_table = any(o.startswith("|") for o in out[-6:])
                if prev.strip() and not item.match(prev) and (not prev.startswith(" ") or after_table):
                    out.append("")
            elif line.startswith("  |"):                   # a table inside a list item: show it after the item
                if out and not out[-1].lstrip().startswith("|"):
                    out.append("")
                line = line.lstrip()
            elif out and out[-1].startswith("|") and line.startswith("  ") and line.strip():
                out.append("")                             # the text after such a table
                line = "    " + line.lstrip()
        out.append(line)
    return "\n".join(out)


def key_caps(body):
    """'Cmd+Shift+N' -> <kbd>Cmd</kbd><kbd>Shift</kbd><kbd>N</kbd>, outside <code> and <pre> only."""
    combo = re.compile(r"(?<![\w-])((?:Cmd|Ctrl|Shift)(?:\+(?:Cmd|Ctrl|Shift|Left|Right|Up|Down|F\d+|[A-Z0-9,/]))+)(?![\w])")
    single = re.compile(r"<td>(Esc|F5|Backspace|Cmd|Ctrl|[A-Z])</td>")

    def caps(m):
        return "".join("<kbd>%s</kbd>" % k for k in m.group(1).split("+"))
    parts = re.split(r"(<pre>.*?</pre>|<code>.*?</code>)", body, flags=re.S)
    for i in range(0, len(parts), 2):
        parts[i] = single.sub(lambda m: "<td><kbd>%s</kbd></td>" % m.group(1), combo.sub(caps, parts[i]))
    return "".join(parts)


def boxes(body):
    """Paragraphs that start with a bold 'Note:', 'Status:', ... become coloured boxes, like in STOS Studio."""
    body = re.sub(r"<p>(<strong>(?:Note|Status|Planned, not available yet|Keep this manual up to date):</strong>.*?)</p>",
                  r'<div class="note">\1</div>', body, flags=re.S)
    body = re.sub(r"<p>(Tip:.*?|Shortcuts (?:in this manual )?are written as on the Mac.*?)</p>",
                  r'<div class="tip">\1</div>', body, flags=re.S)
    return body


def build_html(version, dated=True):
    text = open(SOURCE, encoding="utf-8").read()
    # links to the other docs/*.md files go to GitHub, so they also work from the PDF
    text = re.sub(r"\]\((?!https?:|#)([^)]+\.md)\)", lambda m: "](%s%s)" % (GITHUB_DOCS, m.group(1)), text)
    title, rest = text.split("\n", 1)                       # "# STOS-Toolkit user's manual"
    intro, rest = rest.split("## Contents", 1)
    rest = rest.split("\n---\n", 1)[1]                      # drop the Markdown contents list: the PDF makes its own
    md = markdown.Markdown(extensions=["tables", "fenced_code", "toc", "sane_lists"])
    body = md.convert(github_style(rest))
    intro_html = markdown.markdown(github_style(intro))

    # one <section> per chapter, so every chapter starts on a new page
    chapters = re.split(r"(?=<h2 )", body)
    body = "".join("<section>%s</section>" % c for c in chapters if c.strip())
    body = boxes(key_caps(body))
    intro_html = boxes(intro_html)
    # the contents page: one line per chapter (the ## headings), each a link to its chapter
    toc = "".join('<li><a href="#%s">%s</a></li>' % (t["id"], html.escape(t["name"])) for t in md.toc_tokens)
    date = time.strftime("%B %Y") if dated else ""      # the shipped copy has no date, so it only changes with the text
    return """<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>STOS-Toolkit - User Manual</title><style>%s</style></head><body>
<div class="cover"><img src="%s" alt=""><h1>STOS-Toolkit</h1><div class="sub">User manual</div>
<div class="small">%s<br><br>Version %s%s</div></div>
<section class="first toc"><h2>Contents</h2><div class="intro">%s</div><ol>%s</ol></section>
%s</body></html>""" % (CSS, make_icon(), TAGLINE, version, " &middot; " + date if date else "", intro_html, toc, body)


def read_version():
    with open(os.path.join(ROOT, "pyproject.toml"), encoding="utf-8") as f:
        return re.search(r'^version\s*=\s*"([^"]+)"', f.read(), re.M).group(1)


HELP_HTML = os.path.join(ROOT, "src", "stos_toolkit", "help", "manual.html")


def main():
    if sys.argv[1:] == ["--html"]:
        os.makedirs(os.path.dirname(HELP_HTML), exist_ok=True)
        with open(HELP_HTML, "w", encoding="utf-8") as f:
            f.write(build_html(read_version(), dated=False))
        print("wrote", HELP_HTML)
        return
    if not os.path.exists(CHROME):
        sys.exit("Google Chrome not found at %s (set CHROME=/path/to/chrome)" % CHROME)
    page = build_html(read_version())
    with tempfile.TemporaryDirectory(prefix="toolkit-manual-") as folder:
        html_path = os.path.join(folder, "manual.html")
        with open(html_path, "w", encoding="utf-8") as f:
            f.write(page)
        os.makedirs(os.path.dirname(OUTPUT), exist_ok=True)
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                        "--user-data-dir=" + os.path.join(folder, "chrome"),       # a fresh profile, removed afterwards
                        "--print-to-pdf=" + OUTPUT, "file://" + html_path],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print("wrote", OUTPUT)


if __name__ == "__main__":
    main()
