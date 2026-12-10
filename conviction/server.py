"""The local server: the same WSGI app the hosted demo runs, behind a threading HTTP server.

It serves the run that is already in `--out`. It never runs the desk itself: a restart is
not allowed to change a number, because the page, the README and the demo video all quote
the committed bundle. A judge's re-run is the only path that computes, and it is a request
the page makes, not something a boot does.
"""

from __future__ import annotations

import os
import sys
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class _Quiet(WSGIRequestHandler):
    def log_message(self, fmt, *args):  # keep the console clean
        return


class _Threading(ThreadingMixIn, WSGIServer):
    daemon_threads = True


def committed(dataset: str, out: str, feed: str, as_of: str | None = None) -> dict:
    """The run in `out`, ready to serve. Raises SystemExit when there is nothing to serve."""
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    import wsgi

    wsgi.configure(dataset, out, feed, as_of)
    state = wsgi.committed_state()
    if state is None:
        raise SystemExit(
            f"no committed run in {out} for dataset {dataset}: serve never runs the desk.\n"
            f"run it once, then serve it:\n"
            f"  python3 -m conviction run --dataset {dataset} --out {out}"
        )
    return state


def serve(
    dataset: str, out: str, feed: str, host: str, port: int, as_of: str | None = None
) -> None:
    """Serve the committed run. Routes, limits and headers live in wsgi.py only."""
    import wsgi

    state = committed(dataset, out, feed, as_of)
    wsgi.set_state(state)
    httpd = make_server(host, port, wsgi.application, server_class=_Threading, handler_class=_Quiet)
    print(
        f"Conviction on http://{host}:{port}  "
        f"(serving the committed run in {out}, cutoff {state['as_of']})"
    )
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
