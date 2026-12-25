"""python -m gateway [--port 8100] [--auth] [--tls] [--break deadman,...]"""
import argparse
import os
import sys
from pathlib import Path

import uvicorn

from .app import build
from .ros import RosRobot

ROOT = Path(__file__).resolve().parents[1]
LAYERS = {"deadman", "disconnect", "lease", "expiry"}
LOOPBACK = {"127.0.0.1", "localhost"}


def main():
    parser = argparse.ArgumentParser(prog="python -m gateway", description="Dog gateway (simulation)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8100)
    parser.add_argument("--auth", action="store_true", help="require a login token")
    parser.add_argument("--tls", action="store_true", help="https/wss with certs/ (scripts/make_cert.sh)")
    parser.add_argument("--break", dest="broken", default="",
                        help="UNSAFE, for labs: comma list of " + ", ".join(sorted(LAYERS)))
    parser.add_argument("--trace", default=str(ROOT / "logs" / "trace.jsonl"))
    parser.add_argument("--terminals", metavar="FILE", help="web terminal for the devices in FILE (Lab 11)")
    args = parser.parse_args()

    broken = set(filter(None, args.broken.split(",")))
    if broken - LAYERS:
        sys.exit(f"Unknown --break layer: {', '.join(sorted(broken - LAYERS))}")
    tokens = {}
    if args.auth:
        operator = os.environ.get("DOG_OPERATOR_TOKEN", "operator-demo")
        viewer = os.environ.get("DOG_VIEWER_TOKEN", "viewer-demo")
        tokens = {operator: "operator", viewer: "viewer"}
    if args.host not in LOOPBACK and not args.auth:
        sys.exit("Refusing to listen beyond localhost without --auth")
    terminals = None
    if args.terminals:
        if not args.auth:
            sys.exit("Refusing to offer a terminal without --auth")
        from .terminal import Terminals
        terminals = Terminals(args.terminals, tokens)
    tls = {}
    if args.tls:
        cert, key = ROOT / "certs" / "cert.pem", ROOT / "certs" / "key.pem"
        if not cert.exists():
            sys.exit("No certificate. Run: bash scripts/make_cert.sh")
        tls = {"ssl_certfile": str(cert), "ssl_keyfile": str(key)}
    if broken:
        print(f"WARNING: safety layers switched off: {', '.join(sorted(broken))}")

    hosts = ["localhost", "127.0.0.1"] if args.host in LOOPBACK else ["*"]
    app = build(RosRobot, tokens, broken, args.trace, hosts, terminals)
    uvicorn.run(app, host=args.host, port=args.port, ws_max_size=4096, ws_max_queue=16,
                ws_ping_interval=5, ws_ping_timeout=5, **tls)


if __name__ == "__main__":
    main()
