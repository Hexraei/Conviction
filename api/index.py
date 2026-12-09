"""Vercel function entry point.

Vercel's Python runtime treats files under api/ as functions; this one re-exports
the single WSGI app defined in wsgi.py, so there is exactly one application
definition in the repo. The repo root goes on sys.path first because the function
root is not guaranteed to be importable, and an ImportError there is a cold-start
failure with a confusing traceback.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from wsgi import app  # noqa: E402,F401  (Vercel looks for `app`)
