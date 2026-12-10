"""Run from the plugin root: python -m audit_kit.cli --help."""
import argparse
import json
from pathlib import Path

from . import methods, optimizer, validator


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("rank", "lean-queue"):
        q = sub.add_parser(name)
        q.add_argument("data", type=Path, help="Directory of official JSON snapshots")
        q.add_argument("--user", required=True)
        q.add_argument("--limit", type=int, default=10)
        if name == "rank":
            q.add_argument("--topic")
    q = sub.add_parser("prompt")
    q.add_argument("task")
    q.add_argument("claims_entry")
    q = sub.add_parser("seed")
    q.add_argument("runs")
    q.add_argument("state")
    q = sub.add_parser("validate")
    q.add_argument("result")
    q = sub.add_parser("writeback")
    q.add_argument("task")
    q.add_argument("result")
    q.add_argument("feedback", help="Text of the trusted robot response")
    a = p.parse_args(argv)
    read = methods.read
    if a.cmd in ("rank", "lean-queue"):
        get = lambda n: read(a.data / (n+".json"))
        tasks, lean = get("tasks"), get("lean_queue")
        rows = (optimizer.rank_lean_queue(lean, tasks, a.user) if a.cmd == "lean-queue" else
                optimizer.rank_optimal_candidates(tasks, get("claims"), get("submissions"), lean, a.user, a.topic))
        out = rows[:max(a.limit, 0)]
    elif a.cmd == "seed":
        out = {"changed_cards": methods.seed_from_runs(a.runs, a.state)}
    elif a.cmd == "writeback":
        t = read(a.task)
        out = {"changed_cards": methods.writeback_verified_submission(t["id"], t, read(a.result),
                                                Path(a.feedback).read_text(encoding="utf-8-sig").strip())}
    elif a.cmd == "prompt":
        print(methods.format_method_hints(methods.retrieve_audit_methods(read(a.task), read(a.claims_entry))))
        return 0
    else:
        claims = read(a.result)["claims"]
        errors = [c.get("label") for c in claims if c["status"] in ("pass","fail") and
                  (c.get("script") or c["status"] == "fail") and not validator.check_non_trivial_script(c.get("script"))]
        print(json.dumps({"invalid_scripts": errors}, ensure_ascii=False))
        return int(bool(errors))
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
