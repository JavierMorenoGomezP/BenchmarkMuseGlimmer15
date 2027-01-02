import argparse
import json
import subprocess
from . import campaign_runner, phase08p01_campaigns as campaigns

from . import first_run, phase00p02_live_guards as guards
from . import phase02p01_reuse as reuse, paging, display_review, profile, phase00p01_inventory as preflight
from . import phase03p01_allocation as allocation, phase03p02_occupancy as occupancy
from .phase01p01_first_load import ID, plan
from . import phase03p04_matched_windows as matched
from .cold_cases import COMPARISONS
from . import phase01p01a_post_reboot as repeat, phase03p03_windows as windows


def main(args=None):
    cli = argparse.ArgumentParser(description="Muse Glimmer desktop benchmark")
    cmds = cli.add_subparsers(dest="action", required=True)
    cmds.add_parser("profile", help="print the offline model identity and editor candidate")
    inventory = cmds.add_parser("preflight", aliases=[preflight.ID], help="read local metadata and write a private snapshot")
    inventory.add_argument("--wake-gpu", action="store_true", help="read suspended GPU sensors using its verified render node")
    cmds.add_parser("record-display-review", help="acknowledge the inspected iGPU startup event for this boot")
    series = {module.ID: module for module in (occupancy, windows, matched)}
    series.update(COMPARISONS)
    live = cmds.add_parser("run", help="explicitly start one bounded queue", allow_abbrev=False)
    live.add_argument("part", choices=[ID, repeat.ID, *paging.IDS, reuse.ID, allocation.ID, *series])
    live.add_argument("--sleep", action="store_true", help="request power-off after queue cleanup")
    preview = cmds.add_parser("preview", help="print a bounded plan offline", allow_abbrev=False)
    preview.add_argument("part", choices=[guards.ID, ID, repeat.ID, *paging.IDS, reuse.ID, allocation.ID, *series])
    preview.add_argument("--sleep", action="store_true", help="preview the optional queue power-off")
    parents = {occupancy.ID: (occupancy.REVIEWED_STOP,), matched.ID: matched.RESUME_IDS}
    for command in (live, preview):
        command.add_argument("--resume", choices=[p for ids in parents.values() for p in ids], metavar="RUN_ID",
                             help="continue a reviewed stop using its phase-specific run ID")
    review = cmds.add_parser("review", help="summarize a saved benchmark queue offline")
    review.add_argument("part", choices=list(series))
    campaign = cmds.add_parser("campaign", help="bounded 64K studies with explicit checkpoint resume")
    operations = campaign.add_subparsers(dest="operation", required=True)
    for operation in ("preview", "preflight", "run", "review"):
        parser = operations.add_parser(operation, allow_abbrev=False)
        parser.add_argument("names", nargs="+", choices=[*campaigns.IDS,"I"], help="I selects all four engineering parts")
        if operation in ("preview","review"):
            parser.add_argument("--brief", action="store_true", help="omit per-request records")
        if operation!="review":
            parser.add_argument("--temporary-profiles",action="store_true",
                                help="I, G8/H8, B/C/D or standalone D128, use the owner-started profile helper during live runs")
            parser.add_argument("--resume", action="store_true", help="continue from verified campaign evidence after review")
        if operation in ("preview","run"):
            parser.add_argument("--sleep", action="store_true", help="one power-off countdown after the entire queue")
    args = cli.parse_args(args)
    if args.action=="campaign":
        try:
            return campaign_runner.command(args)
        except KeyboardInterrupt:
            print("Interrupted. Check terminal evidence and verified release before resuming.")
            return 130
        except (OSError, EOFError, RuntimeError, ValueError, TypeError, KeyError, IndexError, subprocess.SubprocessError) as exc:
            print(f"Campaign stopped: {type(exc).__name__}: {exc}")
            return 2
    if getattr(args, "resume", None) and args.resume not in parents.get(args.part, ()):
        cli.error("--resume requires the reviewed run ID for this experiment")
    if args.action == "review":
        try:
            module = series[args.part]
            return module.review(guards.ROOT.parent)
        except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
            print(f"Review incomplete: {exc}")
            return 2
    if args.action == "run":
        try:
            return first_run.run(args.sleep, args.part, resume=args.resume)
        except KeyboardInterrupt:
            print("Interrupted. Inspect the terminal evidence before another attempt.")
            return 130
        except (OSError, RuntimeError, EOFError, ValueError) as exc:
            print(f"Stopped: {type(exc).__name__}: {exc}")
            return 2
    if args.action == "preview" and args.part == guards.ID:
        print(json.dumps({"id":guards.ID, "mode":"offline fixture qualification", "inference_requests":0,
                          "shutdown":"Offline fixtures never request power-off.",
                          "command":"PYTHONPATH=src python3 -m unittest discover -s tests -v"}, indent=2))
        return 0
    if args.action == "record-display-review":
        try:
            display_review.record()
        except (ValueError, OSError) as exc:
            print(exc)
            return 2
        print("Recorded the current boot's reviewed integrated-display event.")
        return 0
    if args.action in ("preflight", preflight.ID):
        report = preflight.inventory(wake_gpu=args.wake_gpu)
        print(preflight.save(report))
        print(json.dumps(report, indent=2))
        return 2 if report["blockers"] else 0
    if args.action == "profile":
        result = profile()
    elif args.part in COMPARISONS:
        result = series[args.part].plan(args.sleep)
    elif args.part == windows.ID:
        result = occupancy.preview(windows.plan(args.sleep))
    elif args.part in parents:
        result = occupancy.preview(series[args.part].plan(args.sleep, args.resume))
    elif args.part == allocation.ID:
        result = allocation.plan(args.sleep)
    elif args.part == reuse.ID:
        result = reuse.plan(args.sleep)
    elif args.part in paging.IDS:
        result = paging.plan(args.part, args.sleep)
    else:
        result = repeat.plan(args.sleep) if args.part == repeat.ID else plan(args.sleep)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
