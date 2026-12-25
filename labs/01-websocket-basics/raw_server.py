"""Lab 01: a WebSocket server written from scratch, to see the wire format.

Teaching only: one small text frame at a time, no fragments, no extensions.
python labs/01-websocket-basics/raw_server.py
"""
import argparse
import asyncio
import base64
import hashlib
import struct

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"   # fixed by RFC 6455
TEXT, CLOSE, PING, PONG = 0x1, 0x8, 0x9, 0xA


def accept_key(key):
    return base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()


async def read_frame(reader):
    first, second = await reader.readexactly(2)
    opcode, masked, length = first & 0x0F, second & 0x80, second & 0x7F
    if length == 126:
        length = struct.unpack(">H", await reader.readexactly(2))[0]
    elif length == 127:
        length = struct.unpack(">Q", await reader.readexactly(8))[0]
    if not masked or length > 65536:            # clients must mask; limit the size
        raise ValueError("bad frame")
    mask = await reader.readexactly(4)
    data = await reader.readexactly(length)
    print(f"    FIN={first >> 7} opcode={opcode:#x} len={length} mask={mask.hex()} masked={data[:12].hex()}")
    return opcode, bytes(byte ^ mask[i % 4] for i, byte in enumerate(data))


def frame(opcode, data):
    """Server frames are never masked."""
    if len(data) < 126:
        head = bytes([0x80 | opcode, len(data)])
    elif len(data) < 65536:
        head = bytes([0x80 | opcode, 126]) + struct.pack(">H", len(data))
    else:
        head = bytes([0x80 | opcode, 127]) + struct.pack(">Q", len(data))
    return head + data


async def handle(reader, writer):
    try:
        request = (await reader.readuntil(b"\r\n\r\n")).decode()
        print(request.strip())
        headers = dict(line.split(": ", 1) for line in request.split("\r\n")[1:] if ": " in line)
        key = {k.lower(): v for k, v in headers.items()}.get("sec-websocket-key")
        if not key:
            writer.write(b"HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\n\r\n")
            return
        writer.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                      f"Connection: Upgrade\r\nSec-WebSocket-Accept: {accept_key(key)}\r\n\r\n").encode())
        while True:
            opcode, data = await read_frame(reader)
            if opcode == TEXT:
                writer.write(frame(TEXT, b"you said: " + data))
            elif opcode == PING:
                writer.write(frame(PONG, data))
            elif opcode == CLOSE:
                writer.write(frame(CLOSE, data))     # echo the close code back
                break
            await writer.drain()
    except (asyncio.IncompleteReadError, ConnectionError, ValueError) as error:
        print("connection ended:", type(error).__name__)
    finally:
        writer.close()


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8102)
    port = parser.parse_args().port
    server = await asyncio.start_server(handle, "127.0.0.1", port)
    print(f"Raw server on ws://localhost:{port}")
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
