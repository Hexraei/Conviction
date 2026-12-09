"""The local server: the same WSGI app the hosted demo runs, behind a threading HTTP server."""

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


def serve(
    dataset: str, out: str, feed: str, host: str, port: int, as_of: str | None = None
) -> None:
    """Run the desk once, then serve it. Routes, limits and headers live in wsgi.py only."""
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    import wsgi

    from . import pipeline, report

    wsgi.configure(dataset, out, feed, as_of)
    first = pipeline.run(dataset, out, feed_path=feed, as_of=as_of)
    report.write(first, out)
    wsgi._STATE.update(first)
    httpd = make_server(host, port, wsgi.application, server_class=_Threading, handler_class=_Quiet)
    print(f"Conviction on http://{host}:{port}  (dataset {dataset}, cutoff {first['as_of']})")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
