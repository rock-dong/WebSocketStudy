"""Lab 11: start one ttyd per simulated device. Ctrl+C stops them all.

python labs/11-terminal/devices.py
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

LAB = Path(__file__).resolve().parent
TTYD = LAB.parents[1] / "bin" / "ttyd"


def command(name, device):
    return [str(TTYD),
            "-i", "127.0.0.1", "-p", str(urlsplit(device["url"]).port),
            "-b", f"/term/{name}",      # the path the gateway uses
            "-O",                       # refuse pages from another origin
            "-H", "X-Dog-User",         # refuse requests that did not come through the gateway
            "-m", "4",                  # at most 4 terminals per device
            "-W",                       # allow typing
            "bash", str(LAB / "device_shell.sh"), name, str(device["domain"])]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--devices", default=LAB / "devices.json")
    devices = json.loads(Path(parser.parse_args().devices).read_text())
    if not TTYD.exists():
        sys.exit("ttyd is missing. Run: bash scripts/get_ttyd.sh")
    procs = [subprocess.Popen(command(name, device)) for name, device in devices.items()]
    print("Running:", ", ".join(devices), flush=True)
    try:
        while all(proc.poll() is None for proc in procs):
            time.sleep(0.5)
        sys.exit("A ttyd process ended. Is its port already in use?")
    except KeyboardInterrupt:
        pass
    finally:
        for proc in procs:
            proc.terminate()
        for proc in procs:
            proc.wait()


if __name__ == "__main__":
    main()
