"""Lab 11 check. Needs bin/ttyd (bash scripts/get_ttyd.sh)."""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from http.cookies import SimpleCookie

from websockets.exceptions import ConnectionClosed, InvalidStatus
from websockets.sync.client import connect

from tools.harness import LOGS, ROOT, Stack, check, free_port, wait_port, wait_until

OPERATOR = {"Authorization": "Bearer check-op"}


def call(url, method="GET", headers=None):
    """Returns (status, body, cookie value)."""
    request = urllib.request.Request(url, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=5) as reply:
            cookie = SimpleCookie(reply.headers.get("Set-Cookie", "")).get("dog_term")
            return reply.status, reply.read(), cookie and cookie.value
    except urllib.error.HTTPError as error:
        return error.code, error.read(), None


class Terminal:
    """Speaks ttyd's small protocol: first a JSON hello, then '0' + data."""

    def __init__(self, port, device, cookie, origin=None):
        headers = {"Cookie": f"dog_term={cookie}"} if cookie else {}
        self.ws = connect(f"ws://localhost:{port}/term/{device}/ws", proxy=None, subprotocols=["tty"],
                          origin=origin or f"http://localhost:{port}", additional_headers=headers)
        self.ws.send(json.dumps({"AuthToken": "", "columns": 100, "rows": 30}).encode())
        self.text = ""

    def until(self, wanted, timeout=12):
        end = time.monotonic() + timeout
        while wanted not in self.text:
            data = self.ws.recv(timeout=max(0.01, end - time.monotonic()))
            if data[:1] == b"0":
                self.text += data[1:].decode(errors="replace")
        return True

    def type(self, line):
        self.text = ""
        self.ws.send(b"0" + line.encode() + b"\r")


def refused(action):
    try:
        action()
    except (InvalidStatus, ConnectionClosed):
        return True
    return False


def main():
    if not (ROOT / "bin" / "ttyd").exists():
        sys.exit("SKIP: ttyd is missing. Run: bash scripts/get_ttyd.sh")
    os.environ["DOG_OPERATOR_TOKEN"], os.environ["DOG_VIEWER_TOKEN"] = "check-op", "check-view"
    with Stack() as stack:
        domain = int(stack.env["ROS_DOMAIN_ID"])
        ports = {"robot-a": free_port(), "robot-b": free_port()}
        config = LOGS / "check-devices.json"
        config.write_text(json.dumps({name: {"title": name, "url": f"http://127.0.0.1:{port}",
                                             "domain": domain + (name == "robot-b")}
                                      for name, port in ports.items()}))
        stack.board()
        stack.start("devices", "labs/11-terminal/devices.py", "--devices", str(config))
        for port in ports.values():
            wait_port(port)
        port = stack.gateway("--auth", "--terminals", str(config))
        base = f"http://localhost:{port}"

        direct = f"http://127.0.0.1:{ports['robot-a']}/term/robot-a/"
        check(call(direct)[0] == 407, "ttyd refuses a browser that goes around the gateway")
        check(call(f"{base}/api/terminal/robot-a", "POST")[0] == 401, "no login: 401")
        viewer = {"Authorization": "Bearer check-view"}
        check(call(f"{base}/api/terminal/robot-a", "POST", viewer)[0] == 403, "viewer: 403")
        check(call(f"{base}/api/terminal/robot-x", "POST", OPERATOR)[0] == 404, "unknown device: 404")
        check(call(f"{base}/term/robot-a/")[0] == 401, "terminal page without a ticket: 401")

        a = call(f"{base}/api/terminal/robot-a", "POST", OPERATOR)[2]
        status, page, _ = call(f"{base}/term/robot-a/", headers={"Cookie": f"dog_term={a}"})
        check(status == 200 and b"<html" in page, "operator gets the ttyd page")
        check(refused(lambda: Terminal(port, "robot-b", a)), "a ticket for robot-a does not open robot-b")
        check(refused(lambda: Terminal(port, "robot-a", a, origin="http://evil.example")),
              "a page from another origin is refused")

        first = Terminal(port, "robot-a", a)
        check(first.until("Connected to robot-a as operator"), "terminal opens and knows the user")
        first.type("status")
        check(first.until('"mode"'), "robot-a answers with its board status")
        first.type("rm -rf /tmp/x")
        check(first.until("not allowed"), "only listed commands run")

        b = call(f"{base}/api/terminal/robot-b", "POST", OPERATOR)[2]
        second = Terminal(port, "robot-b", b)
        second.until("Connected to robot-b")
        second.type("status")
        check(second.until("no answer"), "robot-b is another device: no board runs there")

        call(f"{base}/api/terminal", "DELETE", OPERATOR)
        for terminal in (first, second):
            try:
                terminal.until("never printed", timeout=3)
            except (ConnectionClosed, TimeoutError):
                pass
        check(first.ws.close_code == second.ws.close_code == 4401, "logout closes open terminals (4401)")
        wait_until(lambda: "terminal close user=operator device=robot-a" in stack.log("gateway"), what="audit log")
        check(True, "the gateway log shows who opened which device")


if __name__ == "__main__":
    main()
