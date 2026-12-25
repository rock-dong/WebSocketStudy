"""A WebSocket proxy that behaves like a bad network.

python tools/fault_proxy.py --delay-ms 700                 then connect to ws://127.0.0.1:8103/ws
python tools/fault_proxy.py --stall-every 2 --stall-ms 900
python tools/fault_proxy.py --duplicate 0.3

delay, jitter and stall are what a real TCP link does: late, but complete and in order.
drop, duplicate and reorder do NOT happen inside one TCP connection. They stand for a faulty
relay, a message queue, or a client that resends after reconnecting.
"""
import argparse
import asyncio
import contextlib
import heapq
import random
import threading
import time

from websockets.asyncio.client import connect
from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed

FAULTS = {"delay": 0.0, "jitter": 0.0, "stall_every": 0.0, "stall": 0.0,
          "drop": 0.0, "duplicate": 0.0, "reorder": 0.0}


async def relay(source, sink, f, rng, started):
    queue, floor, count, finished = [], 0.0, 0, False

    async def read():
        nonlocal floor, count, finished
        try:
            async for message in source:
                if rng.random() < f["drop"]:
                    continue
                at = time.monotonic() + f["delay"] + rng.uniform(0, f["jitter"])
                if f["stall_every"]:
                    phase = (at - started) % f["stall_every"]
                    if phase < f["stall"]:
                        at += f["stall"] - phase          # held until the link wakes up
                if rng.random() < f["reorder"]:
                    at += 0.25                            # this one is overtaken by later ones
                else:
                    at = floor = max(at, floor)           # otherwise keep the order
                for _ in range(2 if rng.random() < f["duplicate"] else 1):
                    count += 1
                    heapq.heappush(queue, (at, count, message))
        finally:
            finished = True

    async def write():
        while queue or not finished:
            if queue and queue[0][0] <= time.monotonic():
                await sink.send(heapq.heappop(queue)[2])
            else:
                await asyncio.sleep(0.005)

    await asyncio.gather(read(), write())


async def run(port, target, faults, ready=None, seed=1):
    async def handle(client):
        rng, started = random.Random(seed), time.monotonic()
        async with connect(target, proxy=None, subprotocols=["dog.v1"]) as server:
            jobs = [asyncio.create_task(relay(client, server, faults, rng, started)),
                    asyncio.create_task(relay(server, client, faults, rng, started))]
            await asyncio.wait(jobs, return_when=asyncio.FIRST_COMPLETED)
            for job in jobs:
                job.cancel()
            for error in await asyncio.gather(*jobs, return_exceptions=True):
                if isinstance(error, Exception) and not isinstance(error, ConnectionClosed):
                    print("proxy:", error)

    async with serve(handle, "127.0.0.1", port, subprotocols=["dog.v1"]):
        if ready:
            ready.set()
        await asyncio.get_running_loop().create_future()


@contextlib.contextmanager
def running(port, target, **faults):
    """Run the proxy on a background thread for the length of a with-block."""
    ready, loop = threading.Event(), asyncio.new_event_loop()
    task = loop.create_task(run(port, target, {**FAULTS, **faults}, ready))

    def work():
        with contextlib.suppress(asyncio.CancelledError):
            loop.run_until_complete(task)

    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    if not ready.wait(5):
        raise RuntimeError(f"proxy could not listen on {port}")
    try:
        yield f"ws://127.0.0.1:{port}/ws"
    finally:
        loop.call_soon_threadsafe(task.cancel)
        thread.join(timeout=5)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8103)
    parser.add_argument("--target", default="ws://127.0.0.1:8100/ws")
    for name in ("delay-ms", "jitter-ms", "stall-every", "stall-ms", "drop", "duplicate", "reorder"):
        parser.add_argument("--" + name, type=float, default=0)
    args = parser.parse_args()
    faults = {"delay": args.delay_ms / 1000, "jitter": args.jitter_ms / 1000,
              "stall_every": args.stall_every, "stall": args.stall_ms / 1000,
              "drop": args.drop, "duplicate": args.duplicate, "reorder": args.reorder}
    print(f"ws://127.0.0.1:{args.port}/ws -> {args.target}  {faults}")
    try:
        asyncio.run(run(args.port, args.target, faults))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
