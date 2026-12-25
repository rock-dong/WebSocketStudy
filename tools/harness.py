"""Used by the check.py scripts: starts processes on a private ROS domain and stops them again."""
import json
import os
import random
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / "logs"


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_until(test, timeout=20, what="condition"):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            value = test()
        except OSError:
            value = None
        if value:
            return value
        time.sleep(0.1)
    raise TimeoutError(f"timed out waiting for {what}")


def wait_port(port):
    wait_until(lambda: socket.create_connection(("127.0.0.1", port), 0.5).close() or True,
               what=f"port {port}")


def http_json(url, headers=None, context=None):
    request = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(request, timeout=3, context=context) as response:
        return json.load(response)


class Stack:
    """with Stack() as stack: stack.board(); port = stack.gateway()"""

    def __init__(self):
        # A random domain keeps a check away from anything you are running by hand.
        os.environ["ROS_DOMAIN_ID"] = str(random.randint(60, 100))
        os.environ["ROS_LOCALHOST_ONLY"] = "1"
        self.env = dict(os.environ, PYTHONUNBUFFERED="1",
                        PYTHONPATH=f"{ROOT}{os.pathsep}{os.environ.get('PYTHONPATH', '')}")
        self.procs = {}
        LOGS.mkdir(exist_ok=True)

    def __enter__(self):
        return self

    def __exit__(self, kind, value, trace):
        if kind:
            print(f"Logs are in {LOGS}/check-*.log", file=sys.stderr)
        for name in list(self.procs):
            self.stop(name)

    def start(self, name, *args, command=None):
        log = open(LOGS / f"check-{name}.log", "w")
        self.procs[name] = subprocess.Popen(
            command or [sys.executable, *args], cwd=ROOT, env=self.env,
            stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        log.close()
        return self.procs[name]

    def stop(self, name):
        proc = self.procs.pop(name, None)
        if not proc or proc.poll() is not None:
            return
        os.killpg(proc.pid, signal.SIGINT)
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()

    def log(self, name):
        return (LOGS / f"check-{name}.log").read_text(errors="replace")

    def board(self, *args):
        self.start("board", "-m", "board.node", *args)
        wait_until(lambda: "Board ready" in self.log("board"), what="board")

    def gateway(self, *args, name="gateway"):
        port = free_port()
        self.start(name, "-m", "gateway", "--port", str(port), *args)
        scheme = "https" if "--tls" in args else "http"
        context = None
        if scheme == "https":
            import ssl
            context = ssl.create_default_context(cafile=str(ROOT / "certs" / "cert.pem"))
        wait_until(lambda: http_json(f"{scheme}://localhost:{port}/api/health",
                                     context=context)["online"], what="gateway and board")
        return port


def check(condition, text):
    if not condition:
        raise AssertionError(text)
    print("PASS", text)
