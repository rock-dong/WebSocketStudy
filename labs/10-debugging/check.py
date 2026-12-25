"""Lab 10 check."""
import sys
from pathlib import Path

from tools.harness import LOGS, Stack, check

sys.path.insert(0, str(Path(__file__).parent))
from mystery import run  # noqa: E402
from probe import probe  # noqa: E402
from show_trace import around, load  # noqa: E402


def main():
    trace = LOGS / "check-trace.jsonl"
    trace.unlink(missing_ok=True)
    with Stack() as stack:
        stack.board()
        url = f"ws://127.0.0.1:{stack.gateway('--trace', str(trace))}/ws"
        clean = probe(url)
        check(set(clean["results"]) == {"OK"} and clean["distance m"] > 0.8, "direct link: all moves OK")
        check(clean["deadman stops"] == 0, "direct link: no deadman stops")
        stall = run(1, url)
        check(stall["deadman stops"] >= 1 and stall["longest state gap ms"] > 500, "case 1: stalls seen")
        skew = run(2, url)
        check(list(skew["results"]) == ["STALE"] and skew["ping RTT ms"] < 100, "case 2: clock error")
        duplicate = run(3, url)
        check(duplicate["extra acks"] > 5 and duplicate["distance m"] > 0.8, "case 3: duplicates are harmless")
        slow = run(4, url)
        check(slow["ping RTT ms"] > 1300 and slow["distance m"] == 0, "case 4: delay makes commands stale")
        found = around(load(trace), skew["first failed id"])
        check(any(r.get("code") == "STALE" for r in found), "a failed command can be traced by its id")


if __name__ == "__main__":
    main()
