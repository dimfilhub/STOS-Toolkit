"""Command line: build the graphics of a project from its manifest (stos-toolkit.json).

    stos-toolkit build                  build what is missing or out of date, in the current folder
    stos-toolkit build MyGame           the same for the project in the folder MyGame
    stos-toolkit build --status         show every item and whether it is up to date (builds nothing)
    stos-toolkit build --only balls     build just that item
    stos-toolkit build --force          rebuild everything, also files that were changed by hand
    stos-toolkit build --init NewGame   start a project: an empty manifest and the folders art/ and assets/
    stos-toolkit build --init NewGame --assets-folder resources    ...with another name for the assets folder

Exit codes: 0 = fine (or nothing to do), 1 = an item failed or was refused, 2 = wrong usage / manifest problem.
The manifest format is in docs/project-manifest.md.
"""
import argparse
import sys

from . import project as pj

MARKS = {pj.BUILT: "built   ", pj.UP_TO_DATE: "ok      ", pj.FAILED: "FAILED  ", pj.EDITED: "EDITED  ",
         pj.UNMANAGED: "EXISTS  ", pj.NO_SOURCE: "NOSOURCE"}


def make_parser():
    p = argparse.ArgumentParser(prog="stos-toolkit build", description="Build the graphics of a project from stos-toolkit.json.")
    p.add_argument("project", nargs="?", default=".", help="the project folder (default: the current folder)")
    p.add_argument("--status", action="store_true", help="show the status of every item and build nothing")
    p.add_argument("--only", nargs="+", metavar="NAME", help="build only these items")
    p.add_argument("--force", action="store_true",
                   help="rebuild everything, and overwrite files that were changed by hand or not built by this project")
    p.add_argument("--init", action="store_true", help="start a project in the folder (manifest, art/, assets/)")
    p.add_argument("--assets-folder", default=pj.DEFAULT_ASSETS, metavar="NAME",
                   help="with --init: the name of the folder for the built files (default: assets)")
    return p


def main(argv=None):
    args = make_parser().parse_args(argv)
    try:
        if args.init:
            started = pj.init_project(args.project, assets=args.assets_folder)
            print("started a project in %s: %s, %s/ (put your pictures here), %s/ (the built files go here)"
                  % (args.project, pj.MANIFEST_NAME, started.art_folder, started.assets_folder))
            return 0
        project = pj.Project.load(args.project)
        if args.status:
            return show_status(project)
        results = pj.build(project, args.only, args.force)
    except pj.ProjectError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    except OSError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    failed = 0
    for r in results:
        line = "%s %-28s %s" % (MARKS.get(r.status, r.status), r.output, r.message)
        print(line.rstrip())
        failed += r.status in (pj.FAILED, pj.EDITED, pj.UNMANAGED, pj.NO_SOURCE)
    built = sum(1 for r in results if r.status == pj.BUILT)
    print("%d built, %d up to date, %d problem(s)" % (built, sum(1 for r in results if r.status == pj.UP_TO_DATE), failed))
    return 1 if failed else 0


def show_status(project):
    rows = pj.statuses(project)
    if not rows:
        print("no items in %s yet" % pj.MANIFEST_NAME)
        return 0
    for item, status, detail in rows:
        print("%-12s %-28s %-24s %s" % (item.name, item.output, status, detail))
    return 0


if __name__ == "__main__":
    sys.exit(main())
