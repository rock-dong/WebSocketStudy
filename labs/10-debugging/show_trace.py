"""Lab 10: read the gateway's trace (logs/trace.jsonl).

python labs/10-debugging/show_trace.py --id 1a2b3c4d     one request and what happened around it
python labs/10-debugging/show_trace.py --errors          the last refused requests
"""
import argparse
import json
import time
from pathlib import Path

DEFAULT = Path(__file__).resolve().parents[2] / "logs" / "trace.jsonl"


def load(path):
    with open(path) as file:
        return [json.loads(line) for line in file if line.strip()]


def around(records, ref, window=1.0):
    """The request with this id, plus records of that session (and robot events) near it."""
    hit = next((r for r in reversed(records) if r.get("id") == ref), None)
    if not hit:
        return []
    return [r for r in records
            if abs(r["t"] - hit["t"]) <= window
            and (r.get("session") in (None, hit["session"]) or r.get("by") == hit["session"])]


def line(record):
    stamp = time.strftime("%H:%M:%S", time.localtime(record["t"])) + f".{int(record['t'] * 1000) % 1000:03}"
    rest = " ".join(f"{k}={v}" for k, v in record.items() if k != "t" and v is not None)
    return f"{stamp}  {rest}"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", default=DEFAULT)
    parser.add_argument("--id")
    parser.add_argument("--errors", action="store_true")
    args = parser.parse_args()
    records = load(args.file)
    if args.id:
        found = around(records, args.id)
        if not found:
            print("That id is not in the trace: the gateway never received it.")
    elif args.errors:
        found = [r for r in records if r.get("ok") is False][-15:]
    else:
        found = records[-20:]
    for record in found:
        print(line(record))


if __name__ == "__main__":
    main()
