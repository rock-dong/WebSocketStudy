"""Lab 01: an echo server that shows what happens on the connection.

python labs/01-websocket-basics/echo_server.py [--tick]
"""
import argparse
import asyncio
import json

from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed


async def handle(ws, tick):
    headers = ws.request.headers
    print(f"--- open  path={ws.request.path}")
    for name in ("Upgrade", "Connection", "Sec-WebSocket-Version", "Sec-WebSocket-Key", "Origin"):
        print(f"    {name}: {headers.get(name)}")

    async def ticker():
        n = 0
        while True:
            n += 1
            await ws.send(json.dumps({"tick": n}))
            await asyncio.sleep(0.5)

    job = asyncio.create_task(ticker()) if tick else None
    try:
        async for message in ws:
            kind = "text" if isinstance(message, str) else "binary"
            print(f"    {kind} frame, {len(message)} {'chars' if kind == 'text' else 'bytes'}")
            await ws.send(message)
    except ConnectionClosed:
        pass
    finally:
        if job:
            job.cancel()
        print(f"--- close code={ws.close_code} reason={ws.close_reason!r}")


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8101)
    parser.add_argument("--tick", action="store_true", help="also send a message every 0.5 s")
    args = parser.parse_args()
    async with serve(lambda ws: handle(ws, args.tick), "127.0.0.1", args.port):
        print(f"Echo server on ws://localhost:{args.port}")
        await asyncio.get_running_loop().create_future()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
