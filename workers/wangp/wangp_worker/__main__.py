"""CLI entrypoint: ``python -m wangp_worker {serve,preflight}``."""

from __future__ import annotations

import argparse
from dataclasses import replace
import json
import logging
import sys

from .config import Config, ConfigError
from .http_api import create_http_server
from .profiles import ProfileError
from .service import WorkerService


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="WanGP durable local video worker")
    subparsers = parser.add_subparsers(dest="command", required=True)
    serve = subparsers.add_parser("serve", help="run the REST worker")
    serve.add_argument("--host", help="override WANGP_HOST")
    serve.add_argument("--port", type=int, help="override WANGP_PORT")
    subparsers.add_parser("preflight", help="print readiness JSON without generating")
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        config = Config.from_env()
        if arguments.command == "serve":
            if arguments.host:
                config = replace(config, host=arguments.host)
            if arguments.port is not None:
                if not 1 <= arguments.port <= 65535:
                    raise ConfigError("--port must be between 1 and 65535")
                config = replace(config, port=arguments.port)
        service = WorkerService(config)
    except (ConfigError, ProfileError, OSError) as exc:
        print(f"configuration error: {exc}", file=sys.stderr)
        return 2

    if arguments.command == "preflight":
        try:
            report = service.readiness()
            print(json.dumps(report.as_dict(), indent=2, sort_keys=True))
            return 0 if report.ready else 1
        finally:
            service.close()

    service.start()
    server = create_http_server(service, config.host, config.port)
    logging.getLogger(__name__).info(
        "WanGP worker listening on http://%s:%d", config.host, config.port
    )
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        service.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
