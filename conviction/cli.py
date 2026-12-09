"""Command line entry point.

    python -m conviction run --dataset data/stub --out outputs
    python -m conviction add-feed-item --dataset data/stub --out outputs \
        --item '{"kind":"news","title":"...","text":"...","company":"A17"}'
    python -m conviction serve --dataset data/stub --out outputs --port 8000
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from . import pipeline, report
from .inputs import check_feed_room, validate_item


def _print_summary(out: dict) -> None:
    print(f"cutoff {out['as_of']}  horizon {out['horizon_days']} trading days")
    print(
        f"documents screened: {out['dataset']['documents']}  quarantined: "
        f"{len(out['screening']['quarantined_docs'])}  findings: "
        f"{len(out['screening']['findings'])}"
    )
    print(
        f"claims verified: {out['citations']['counts']['verified']}  "
        f"blocked: {out['citations']['counts']['blocked']}"
    )
    print("forecasts:")
    for f in out["forecasts"]:
        print(
            f"  {f['company']:>4} {f['sector']:<20} {f['probability'] * 100:5.1f}%  score "
            f"{f['score']:+.2f}"
        )
    book = out["portfolio"]
    print(
        f"portfolio: {len(book['holdings'])} names, invested {book['invested_weight'] * 100:.1f}%, "
        f"cash {book['cash_weight'] * 100:.1f}%, est drawdown "
        f"{book['estimated_max_drawdown_horizon'] * 100:.1f}%"
    )
    for h in book["holdings"]:
        print(f"  {h['company']:>4} {h['weight'] * 100:5.1f}%  {h['sector']}")
    diff = out.get("diff_vs_previous", {})
    if diff.get("probability_changes"):
        print("moved since last run:")
        for d in diff["probability_changes"]:
            print(f"  {d['company']}: {d['before'] * 100:.1f}% -> {d['after'] * 100:.1f}%")
    model = out.get("model", {})
    print(f"debate: {model.get('mode', 'rules-only')} — {model.get('note', '')}")
    if model.get("blocked_model_claims"):
        print(f"model claims blocked by the verifier: {len(model['blocked_model_claims'])}")
    print(
        f"brier on visible history: calibrated {out['calibration']['brier']['calibrated']} "
        f"vs coin flip {out['calibration']['brier']['coin_flip_0_5']}"
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="conviction", description="Conviction research pipeline")
    sub = parser.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--dataset", default="data/stub")
        p.add_argument("--out", default="outputs")
        p.add_argument("--feed", default="data/feed_extra.jsonl")
        p.add_argument("--as-of", default=None)
        p.add_argument(
            "--refresh", action="store_true", help="re-pull live data instead of using the cache"
        )
        p.add_argument(
            "--no-model",
            action="store_true",
            help="argue every case with the deterministic agents, no model calls",
        )
        p.add_argument(
            "--model-focus",
            default="",
            help="comma-separated companies to argue with the model; the rest use rules",
        )

    p_run = sub.add_parser("run", help="run the whole desk once")
    common(p_run)

    p_add = sub.add_parser("add-feed-item", help="append an item to the feed and re-run")
    common(p_add)
    p_add.add_argument("--item", required=True, help="JSON object for the feed item")

    p_inspect = sub.add_parser("inspect", help="dry-run: report what a dataset bundle contains")
    p_inspect.add_argument("--dataset", default="data/stub")
    p_inspect.add_argument("--feed", default="data/feed_extra.jsonl")
    p_inspect.add_argument("--refresh", action="store_true")

    p_export = sub.add_parser("export", help="write a self-contained static HTML snapshot")
    common(p_export)
    p_export.add_argument("--site", default="site")

    p_serve = sub.add_parser("serve", help="serve the desk UI")
    common(p_serve)
    p_serve.add_argument("--port", type=int, default=8000)
    p_serve.add_argument("--host", default="127.0.0.1")

    return parser


def _inspect_line(rep: dict) -> str:
    """The one-line summary `inspect` ends with, for whatever dataset was read."""
    coverage = rep.get("filing_coverage") or "none (no filings source on this dataset)"
    return (
        f"\nOK: {rep['companies']} companies, "
        f"{rep['sessions']['min']}-{rep['sessions']['max']} sessions, "
        f"{sum(rep['documents'].values())} documents, filings cover {coverage} companies."
    )


def main(argv: list | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.cmd in ("run", "add-feed-item"):
        if args.cmd == "add-feed-item":
            try:
                payload = json.loads(args.item)
            except json.JSONDecodeError as exc:
                print(f"feed item rejected: invalid JSON: {exc}", file=sys.stderr)
                return 2
            item, problem = validate_item(payload)
            if problem:
                print(f"feed item rejected: {problem}", file=sys.stderr)
                return 2
            if os.path.exists(args.feed):
                with open(args.feed, encoding="utf-8") as fh:
                    room = check_feed_room(sum(1 for line in fh if line.strip()))
                if room:
                    print(f"feed item rejected: {room}", file=sys.stderr)
                    return 2
            os.makedirs(os.path.dirname(args.feed) or ".", exist_ok=True)
            with open(args.feed, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(item, ensure_ascii=False) + "\n")
        focus = [c.strip().upper() for c in args.model_focus.split(",") if c.strip()]
        if args.cmd == "add-feed-item" and not focus and item.get("company"):
            # a judge's live re-run is one company's debate, not the whole book: four
            # calls instead of forty-eight, which is what the free tier can take
            focus = [str(item["company"]).upper()]
        out = pipeline.run(
            args.dataset,
            args.out,
            feed_path=args.feed,
            as_of=args.as_of,
            refresh=getattr(args, "refresh", False),
            model_focus=focus or None,
            use_model=not args.no_model,
        )
        written = report.write(out, args.out)
        _print_summary(out)
        print("wrote: " + ", ".join(sorted(written)))
        return 0

    if args.cmd == "inspect":
        from .adapter import DatasetError, JsonDatasetAdapter

        try:
            adapter: JsonDatasetAdapter | LiveAdapter
            if args.dataset in ("live", "live-nse", "live5"):
                from .live import LiveAdapter

                adapter = LiveAdapter(refresh=getattr(args, "refresh", False))
            else:
                adapter = JsonDatasetAdapter(args.dataset)
            adapter.validate()
            rep = adapter.report()
        except DatasetError as exc:
            print(f"dataset NOT usable\n{exc}", file=sys.stderr)
            return 2
        feed = pipeline.load_feed(args.feed)
        rep["feed_extras"] = len(feed)
        print(json.dumps(rep, indent=2))
        print(_inspect_line(rep))
        for w in rep["warnings"]:
            print(f"warning: {w}")
        return 0

    if args.cmd == "export":
        out = pipeline.run(
            args.dataset,
            args.out,
            feed_path=args.feed,
            as_of=args.as_of,
            use_model=not args.no_model,
        )
        report.write(out, args.out)
        from .export import export as export_site

        path = export_site(out, args.out, args.site)
        _print_summary(out)
        print(f"static snapshot: {path}")
        return 0

    if args.cmd == "serve":
        from .server import serve

        serve(args.dataset, args.out, args.feed, args.host, args.port, args.as_of)
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
