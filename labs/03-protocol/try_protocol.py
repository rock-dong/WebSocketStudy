"""Lab 03: send good and bad messages and read the answers.

python labs/03-protocol/try_protocol.py
"""
import json

from tools.dogclient import URL, DogClient

CASES = [
    ("not JSON", "hello"),
    ("old version", {"v": 0, "type": "ping", "id": "a", "data": {"t": 1}}),
    ("no id", {"v": 1, "type": "ping", "data": {"t": 1}}),
    ("unknown type", {"v": 1, "type": "robot.fly", "id": "b"}),
    ("number sent as text", {"v": 1, "type": "ping", "id": "c", "data": {"t": "1"}}),
    ("extra field", {"v": 1, "type": "ping", "id": "d", "data": {"t": 1, "speed": 9}}),
    ("move without control", {"v": 1, "type": "robot.move", "id": "e",
                              "data": {"lease": "guess", "vx": 0.3, "vy": 0, "wz": 0, "expires": 1}}),
    ("too fast", {"v": 1, "type": "robot.move", "id": "f",
                  "data": {"lease": "guess", "vx": 9, "vy": 0, "wz": 0, "expires": 1}}),
    ("good ping", {"v": 1, "type": "ping", "id": "g", "data": {"t": 1}}),
    ("same id again", {"v": 1, "type": "ping", "id": "g", "data": {"t": 1}}),
]


def answer(client):
    """The next ack, skipping events."""
    while True:
        message = client.read(3)
        if message is None or message["type"] == "ack":
            return message


def run(url=URL, show=print):
    results = {}
    with DogClient(url) as client:
        for title, case in CASES:
            text = case if isinstance(case, str) else json.dumps(case)
            client.ws.send(text)
            reply = results[title] = answer(client)
            show(f"\n# {title}\n -> {text}\n <- {json.dumps(reply)}")
    return results


if __name__ == "__main__":
    run()
