"""Vercel function entry point.

Vercel's Python runtime treats files under api/ as functions; this one re-exports
the single WSGI app defined in wsgi.py, so there is exactly one application
definition in the repo.
"""
from wsgi import app  # noqa: F401  (Vercel looks for `app`)
