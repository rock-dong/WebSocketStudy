"""Lab 09: the Foxglove WebSocket protocol: JSON for control, binary for data.

python labs/09-bridges/foxglove_client.py
"""
import argparse
import json
import struct

from nav_msgs.msg import Odometry
from rclpy.serialization import deserialize_message
from websockets.sync.client import connect


def demo(url="ws://127.0.0.1:8765", show=print):
    with connect(url, proxy=None, subprotocols=["foxglove.sdk.v1"], max_size=None) as ws:
        channel = None
        while channel is None:
            message = json.loads(ws.recv(timeout=5))
            if message["op"] == "serverInfo":
                show(f"server: {message['metadata'].get('fg-library')}")
                show(f"capabilities: {message['capabilities']}")
            elif message["op"] == "advertise":
                channel = next((c for c in message["channels"] if c["topic"] == "/dog/odom"), None)
        show(f"channel: {channel['topic']} {channel['schemaName']} encoding={channel['encoding']}")
        ws.send(json.dumps({"op": "subscribe", "subscriptions": [{"id": 1, "channelId": channel["id"]}]}))
        while not isinstance(data := ws.recv(timeout=5), bytes):
            pass
        opcode, subscription, stamp = struct.unpack_from("<BIQ", data)   # 1 + 4 + 8 = 13 bytes
        odom = deserialize_message(data[13:], Odometry)
        show(f"binary: opcode={opcode} subscription={subscription} time={stamp} ns")
        show(f"{len(data)} bytes, CDR payload decoded: x={odom.pose.pose.position.x:.2f}")
        return opcode, len(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="ws://127.0.0.1:8765")
    demo(parser.parse_args().url)
