"""Lab 10: drive for a few seconds and report the symptoms.

python labs/10-debugging/probe.py                                   direct
python labs/10-debugging/probe.py --url ws://127.0.0.1:8103/ws      through the fault proxy
"""
import argparse
import statistics
import time
from collections import Counter

from tools.dogclient import URL, DogClient


def probe(url=URL, seconds=4.0, skew=0.0):
    """skew: error added to the client's idea of server time, in seconds."""
    with DogClient(url) as app:
        app.subscribe(state=10)
        app.claim()
        app.mode("WALK")
        x, y = app.state()["x"], app.state()["y"]
        app.offset += skew
        app.events.clear()

        sent, latency, codes, extra, failed = {}, {}, Counter(), 0, None
        gap, last_state, stopped = 0.0, None, False
        vx = app.toward_center(0.3)
        start = next_send = time.monotonic()
        while (now := time.monotonic()) < start + seconds + 2.0:
            if now >= next_send and now < start + seconds:
                sent[app.move(vx=vx)] = now
                next_send += 0.1
            elif now >= start + seconds and not stopped:
                app.send("robot.stop", lease=app.lease)     # release the button properly
                stopped = True
            app.keep_alive()
            message = app.read(0.01)
            if not message:
                continue
            if message["type"] == "ack" and message["ref"] in sent:
                ref = message["ref"]
                if ref in latency:
                    extra += 1
                    continue
                latency[ref] = time.monotonic() - sent[ref]
                code = "OK" if message["ok"] else message["error"]["code"]
                codes[code] += 1
                if code != "OK":
                    failed = failed or ref
            elif message["type"] == "telemetry" and now < start + seconds:
                if last_state:
                    gap = max(gap, time.monotonic() - last_state)
                last_state = time.monotonic()

        stops = sum(e["name"] == "motion_stopped" for e in app.events)
        moved = ((app.state()["x"] - x) ** 2 + (app.state()["y"] - y) ** 2) ** 0.5
        report = {
            "ping RTT ms": round(app.rtt * 1000),
            "moves sent": len(sent),
            "results": dict(codes),
            "extra acks": extra,
            "ack ms median/max": (round(statistics.median(latency.values()) * 1000),
                                  round(max(latency.values()) * 1000)) if latency else None,
            "longest state gap ms": round(gap * 1000),
            "deadman stops": stops,
            "distance m": round(moved, 2),
            "first failed id": failed,
        }
        app.stop()
        app.release()
        return report


def show(report):
    for key, value in report.items():
        print(f"  {key:22} {value}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=URL)
    parser.add_argument("--seconds", type=float, default=4.0)
    parser.add_argument("--skew", type=float, default=0.0, help="wrong client clock, seconds")
    args = parser.parse_args()
    show(probe(args.url, args.seconds, args.skew))
