"""Lab 01: a TCP forwarder that can go silent, like a robot that walks out of Wi-Fi range.

The sockets stay open, but no more bytes pass. Nobody sends a close frame.
python labs/01-websocket-basics/blackhole.py --after 5
"""
import argparse
import asyncio


async def pipe(reader, writer, dead):
    try:
        while data := await reader.read(4096):
            if not dead.is_set():
                writer.write(data)
                await writer.drain()
    except ConnectionError:
        pass
    finally:
        writer.close()


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8103)
    parser.add_argument("--target", type=int, default=8101)
    parser.add_argument("--after", type=float, default=5.0, help="go silent this long after a client connects")
    args = parser.parse_args()

    async def handle(reader, writer):
        up_reader, up_writer = await asyncio.open_connection("127.0.0.1", args.target)
        dead = asyncio.Event()

        async def cut():
            await asyncio.sleep(args.after)
            dead.set()
            print("*** link is now silent (still 'connected')")

        job = asyncio.create_task(cut())
        await asyncio.gather(pipe(reader, up_writer, dead), pipe(up_reader, writer, dead))
        job.cancel()

    server = await asyncio.start_server(handle, "127.0.0.1", args.port)
    print(f"Forwarding ws://localhost:{args.port} -> {args.target}")
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
