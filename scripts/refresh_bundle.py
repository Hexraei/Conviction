"""Rebuild one bundle's outputs and everything that reads them, in one command.

    python3 scripts/refresh_bundle.py --dataset data/live --out outputs/live --site site

The order is the point. A run writes the forecast; the certificate has to be recomputed from
that run, not carried over from the previous bundle; the three handbook shocks read the new
certificate for their bounds; the static export writes `shocks.json` and `site/index.html`; the
case list and its page read the run that was just written. Doing these by hand is how
`outputs/live/certificate.json` came to describe a bundle the page no longer served: the
forecast said HINDUNILVR 0.658 and the certificate said 0.6197.

Nothing here is optional and nothing is skipped when a step fails: a failed step stops the
chain, because a half-refreshed bundle is worse than a stale one that says so.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def step(name: str, args: list[str]) -> None:
    print(f"== {name}", flush=True)
    done = subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True)
    tail = (done.stdout or done.stderr).strip().splitlines()[-1:] or [""]
    print(f"   {tail[0][:160]}", flush=True)
    if done.returncode != 0:
        sys.stderr.write(done.stdout + done.stderr)
        raise SystemExit(f"{name} failed with exit {done.returncode}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Rebuild a bundle's outputs and everything that reads them.")
    ap.add_argument("--dataset", default="data/live")
    ap.add_argument("--out", default="outputs/live")
    ap.add_argument("--site", default="site")
    ap.add_argument("--skip-site", action="store_true", help="leave site/index.html alone")
    args = ap.parse_args(argv)

    step("run the desk", ["-m", "conviction", "run", "--dataset", args.dataset, "--out", args.out])
    step("certify the run", ["-m", "conviction.certify", "--dataset", args.dataset, "--out", args.out])
    step("walk the paper book forward", ["scripts/build_book_walk.py", "--dataset", args.dataset,
                                          "--out", args.out])
    step("run the attack suites side by side", ["scripts/build_screen_suites.py", "--out", args.out])
    step("write the calibration dots", ["scripts/build_calibration_points.py", "--dataset", args.dataset,
                                         "--out", args.out])
    if not args.skip_site:
        # export re-runs the desk with whatever dataset it is given and writes into --out, so
        # the dataset has to be passed here too: the default is the stub, and leaving it off is
        # how a stub run lands on top of a live bundle's outputs
        step("export the static page and the shocks", ["-m", "conviction", "export",
                                                       "--dataset", args.dataset,
                                                       "--out", args.out, "--site", args.site])
    step("run the case list", ["-m", "conviction.drills", "--dataset", args.dataset,
                               "--out", args.out, "--write", os.path.join(args.out, "drills.json")])
    step("write the drill page", ["scripts/drill_evidence.py"])
    step("write the manipulation contract", ["-m", "conviction.drills", "--dataset", args.dataset,
                                              "--out", args.out, "--write-manipulation",
                                              os.path.join(args.out, "manipulation.json")])
    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
