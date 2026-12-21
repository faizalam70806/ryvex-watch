"""Start the single-operator edition on loopback."""

import argparse

import uvicorn

from .web.server import create_app


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8180)
    parser.add_argument("--web-only", action="store_true", help="Use with a separate worker")
    parser.add_argument(
        "--members", action="store_true", help="Require a local pilot code for private pages"
    )
    args = parser.parse_args()
    uvicorn.run(
        create_app(initialize=True, background=not args.web_only, port=args.port, members=args.members),
        host="127.0.0.1",
        port=args.port,
        proxy_headers=False,
        access_log=False,
        timeout_graceful_shutdown=4,
    )


if __name__ == "__main__":
    main()
