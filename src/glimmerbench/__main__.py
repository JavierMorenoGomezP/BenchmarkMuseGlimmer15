import argparse
import json

from . import profile, phase00p01_inventory as preflight
from .phase01p01_first_load import ID, plan


def main(args=None):
    cli = argparse.ArgumentParser(description="Muse Glimmer desktop benchmark")
    cmds = cli.add_subparsers(dest="action", required=True)
    cmds.add_parser("profile", help="print the offline model identity and editor candidate")
    cmds.add_parser("preflight", aliases=[preflight.ID], help="read local metadata and write a private snapshot")
    preview = cmds.add_parser("preview", help="print a bounded plan offline")
    preview.add_argument("part", choices=[ID])
    preview.add_argument("--sleep", action="store_true", help="preview the optional queue power-off")
    args = cli.parse_args(args)
    if args.action in ("preflight", preflight.ID):
        report = preflight.inventory()
        print(preflight.save(report))
        print(json.dumps(report, indent=2))
        return 2 if report["blockers"] else 0
    print(json.dumps(profile() if args.action == "profile" else plan(args.sleep), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
