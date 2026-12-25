"""Lab 08 check."""
import os
import ssl
import subprocess
import sys
import urllib.error
from pathlib import Path

from tools.dogclient import CommandError, ConnectionClosed, DogClient
from tools.harness import ROOT, Stack, check, http_json

sys.path.insert(0, str(Path(__file__).parent))
from phone_sim import life  # noqa: E402


def close_code(client):
    try:
        client.pump(8)
    except ConnectionClosed:
        pass
    return client.ws.close_code


def main():
    # The check uses its own tokens, whatever is set in your shell.
    os.environ["DOG_OPERATOR_TOKEN"], os.environ["DOG_VIEWER_TOKEN"] = "check-op", "check-view"
    if not (ROOT / "certs" / "cert.pem").exists():
        subprocess.run(["bash", str(ROOT / "scripts" / "make_cert.sh")], check=True)
    with Stack() as stack:
        stack.board()
        port = stack.gateway("--auth")
        url = f"ws://127.0.0.1:{port}/ws"

        client = DogClient(url)
        check(client.code("state.get") == "UNAUTHORIZED", "nothing works before login")
        check(close_code(client) == 4401, "no login within 5 s: closed with 4401")
        try:
            client = DogClient(url, token="wrong")
            check(False, "wrong token refused")
        except CommandError as error:
            check(error.code == "UNAUTHORIZED", "a wrong token is refused")
        with DogClient(url, token="check-view") as viewer:
            viewer.subscribe(state=5)
            check(viewer.code("control.claim") == "FORBIDDEN", "a viewer cannot take control")
            check(viewer.code("estop.engage") == "OK", "a viewer can still press e-stop")
        with DogClient(url, token="check-op") as operator:
            operator.subscribe(state=10)
            operator.claim()
            operator.request("estop.reset", lease=operator.lease)
            # The ack means "sent". Wait until the board confirms it.
            operator.wait(lambda: operator.state().get("estop") is False, what="e-stop reset")
        base = f"http://127.0.0.1:{port}/api/state"
        try:
            http_json(base)
            check(False, "HTTP without token refused")
        except urllib.error.HTTPError as error:
            check(error.code == 401, "HTTP state needs the token too")
        check("state" in http_json(base, {"Authorization": "Bearer check-view"}), "HTTP with token works")

        lines = []
        life(url, "check-op", show=lines.append)
        check("vx=0.3" in lines[0] and "vx=0.0 owner=None" in lines[1], "background: stop and release")
        check("vx=0.0 owner=None" in lines[2], "network switch: robot stopped, control free")
        check("NOT_OWNER" in lines[3] and "True" in lines[4], "the app must claim again")
        stack.stop("gateway")

        port = stack.gateway("--auth", "--tls")
        context = ssl.create_default_context(cafile=str(ROOT / "certs" / "cert.pem"))
        with DogClient(f"wss://localhost:{port}/ws", token="check-op", ssl=context) as app:
            check(app.code("state.get") == "OK", "wss works with the certificate")
        stack.stop("gateway")

        refused = subprocess.run([sys.executable, "-m", "gateway", "--host", "0.0.0.0"],
                                 cwd=ROOT, env=stack.env, capture_output=True, text=True, timeout=20)
        check(refused.returncode != 0 and "without --auth" in refused.stderr,
              "the gateway refuses to open the network without login")


if __name__ == "__main__":
    main()
