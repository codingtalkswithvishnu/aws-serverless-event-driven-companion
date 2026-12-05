"""Bounded inspection, saved recovery selections and explicit publication."""
from pathlib import Path
import argparse
import json
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from careflow.domain import strict_json
from careflow.recovery import create_plan, publish_plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--table")
    parser.add_argument("--bus")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--max-pages", default=10, type=int)
    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--event-id", action="append", default=[])
    parser.add_argument("--tenant")
    parser.add_argument("--save-plan", type=Path)
    parser.add_argument("--from-plan", type=Path)
    parser.add_argument("--results", type=Path)
    parser.add_argument("--events-per-second", type=float, default=1)
    parser.add_argument("--profile")
    parser.add_argument("--account")
    parser.add_argument("--region")
    args = parser.parse_args()
    if args.from_plan:
        if args.table or args.bus or args.event_id or args.tenant or args.save_plan or args.limit is not None:
            parser.error("from-plan uses the recorded target/selection, not a new scan")
        if args.publish and (not args.account or not args.region or not args.results):
            parser.error("publishing a plan requires explicit account, region and a new results file")
        plan = strict_json(args.from_plan.read_text())
    else:
        if not args.table or not args.bus or args.limit is None:
            parser.error("inspection requires table, bus and limit")
        if not 1 <= args.limit <= 100 or not 1 <= args.max_pages <= 100:
            parser.error("invalid inspection bounds")
        plan = None
    if args.save_plan and (args.save_plan.exists() or args.publish):
        parser.error("save a new inspection plan before publication")
    if args.results and args.results.exists():
        parser.error("preserve the earlier results; choose a new file")
    import boto3
    session = boto3.Session(profile_name=args.profile, region_name=args.region)
    actual = session.client("sts").get_caller_identity()["Account"]
    if args.account and actual != args.account:
        raise ValueError("unexpected active account")
    region = session.region_name
    if not region:
        parser.error("select an AWS Region")
    ddb, events = session.client("dynamodb"), session.client("events")
    if plan is None:
        plan = create_plan(ddb, events, table=args.table, bus=args.bus, account=actual, region=region,
                           limit=args.limit, max_pages=args.max_pages, event_ids=args.event_id, tenant=args.tenant)
    if args.save_plan:
        with args.save_plan.open("x") as handle:
            handle.write(json.dumps(plan, indent=2) + "\n")
    if not args.publish:
        print(json.dumps(plan, indent=2))
        return
    if not args.from_plan:
        print("Legacy immediate scan publication: use a saved plan for a separately reviewed selection.", file=sys.stderr)
    def report(result):
        if args.results:
            with args.results.open("a") as handle:
                handle.write(json.dumps(result) + "\n")
                handle.flush()
        print(json.dumps(result), flush=True)
    if args.results:
        args.results.touch(exist_ok=False)
    publish_plan(ddb, events, plan, account=actual, region=region, rate=args.events_per_second, report=report)


if __name__ == "__main__":
    main()
