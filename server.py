#!/usr/bin/env python3
"""GlowDesk Makeup Academy Management. Start with:  python server.py"""
import argparse
import sys
from http.server import ThreadingHTTPServer

if sys.version_info < (3, 10):
    sys.exit("Python 3.10 or newer is required.")

from glowdesk import config
from glowdesk.api import Handler
from glowdesk.db import migrate
from glowdesk.seed import seed


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="delete the database and load fresh sample data")
    args = parser.parse_args()
    if args.reset and config.DB_PATH.exists():
        config.DB_PATH.unlink()
    migrate()
    seed()
    server = ThreadingHTTPServer((config.HOST, config.PORT), Handler)
    print(f"GlowDesk running at http://localhost:{config.PORT}  (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
