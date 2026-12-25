"""Fast tests of the pure logic. No ROS, no network:  python -m unittest discover -s tests"""
import asyncio
import json
import unittest

from board.model import Dog
from gateway import protocol
from gateway.app import Gateway, Session
from gateway.control import DEADMAN, LEASE_TTL, Control
from gateway.protocol import Refused
from gateway.tasks import Tasks
from gateway.telemetry import RELIABLE_LIMIT, Alerts, Channels, Outbox


def message(**changes):
    base = {"v": 1, "type": "robot.move", "id": "a",
            "data": {"lease": "x", "vx": 0.3, "vy": 0, "wz": 0, "expires": 10.0}}
    base.update(changes)
    return json.dumps(base)


class ProtocolTest(unittest.TestCase):
    def code(self, text):
        with self.assertRaises(Refused) as caught:
            protocol.parse(text)
        return caught.exception.code

    def test_accepts_integers_where_numbers_are_expected(self):
        self.assertEqual(protocol.parse(message())[2].vx, 0.3)

    def test_rejections(self):
        good = json.loads(message())["data"]
        self.assertEqual(self.code("{"), "BAD_JSON")
        self.assertEqual(self.code("[" * 4000), "BAD_JSON")
        self.assertEqual(self.code(message(v=2)), "UNSUPPORTED_VERSION")
        self.assertEqual(self.code(message(v=True)), "UNSUPPORTED_VERSION")
        self.assertEqual(self.code(message(type="robot.fly")), "UNKNOWN_TYPE")
        for bad in ({"vx": "0.3"}, {"vx": 5}, {"vx": float("nan")}, {"extra": 1}):
            self.assertEqual(self.code(message(data={**good, **bad})), "BAD_MESSAGE", bad)


class ControlTest(unittest.TestCase):
    def setUp(self):
        self.stops = 0
        self.control = Control(self.count_stop)

    def count_stop(self):
        self.stops += 1

    def test_only_one_owner(self):
        lease = self.control.claim("a", 0)
        with self.assertRaises(Refused):
            self.control.claim("b", 0)
        with self.assertRaises(Refused):
            self.control.require("b", lease)
        self.assertFalse(self.control.release("b"))

    def test_deadman_stops_motion_but_keeps_control(self):
        self.control.claim("a", 0)
        self.control.moved(True, 0)
        self.assertEqual(self.control.tick(DEADMAN - 0.01), [])
        self.assertEqual(self.control.tick(DEADMAN), ["deadman"])
        self.assertEqual((self.control.owner, self.stops), ("a", 1))

    def test_lease_expires(self):
        self.control.claim("a", 0)
        self.assertEqual(self.control.tick(LEASE_TTL), ["lease_expired"])
        self.assertIsNone(self.control.owner)

    def test_expiry(self):
        self.control.check_expiry(10.5, 10.0)
        for expires in (9.9, 12.0):
            with self.assertRaises(Refused):
                self.control.check_expiry(expires, 10.0)

    def test_broken_layers(self):
        control = Control(self.count_stop, {"deadman", "disconnect", "lease"})
        control.claim("a", 0)
        control.moved(True, 0)
        self.assertEqual(control.tick(100), [])
        self.assertFalse(control.disconnect("a"))


class TelemetryTest(unittest.TestCase):
    def test_latest_value_replaces_old_ones(self):
        channels, outbox = Channels(), Outbox()
        outbox.subscribe("state", 10, False, 0)
        for value in (1, 2, 3):
            channels.set("state", value, 0)
        self.assertEqual([m["data"] for m in outbox.collect(0, channels)], [3])
        self.assertEqual(outbox.collect(0.01, channels), [])   # rate limit

    def test_flow_control_waits_for_the_ack(self):
        channels, outbox = Channels(), Outbox()
        channels.set("state", 1, 0)
        outbox.subscribe("state", 10, True, 0)
        first = outbox.collect(0, channels)[0]
        self.assertEqual(outbox.collect(0.5, channels), [])
        outbox.acked("state", first["seq"])
        self.assertEqual(len(outbox.collect(0.6, channels)), 1)

    def test_map_only_when_changed(self):
        channels, outbox = Channels(), Outbox()
        outbox.subscribe("map", 10, False, 0)
        channels.set("map", "a", 0)
        self.assertEqual(len(outbox.collect(0, channels)), 1)
        channels.set("map", "a", 1)
        self.assertEqual(outbox.collect(1, channels), [])

    def test_slow_client_is_detected(self):
        outbox = Outbox()
        self.assertTrue(all(outbox.push(i) for i in range(RELIABLE_LIMIT)))
        self.assertFalse(outbox.push("one too many"))

    def test_alert_hysteresis(self):
        alerts = Alerts()
        changes = [len(alerts.update({"battery": level})) for level in (19, 18, 22, 19, 25)]
        self.assertEqual(changes, [1, 0, 0, 0, 1])


class TaskTest(unittest.TestCase):
    def test_resend_and_single_active_task(self):
        tasks = Tasks()
        task = tasks.create("r1", {"x": 1})
        self.assertIs(tasks.find("r1", {"x": 1}), task)
        with self.assertRaises(Refused):
            tasks.find("r1", {"x": 2})
        with self.assertRaises(Refused):
            tasks.create("r2", {"x": 1})
        tasks.update(task["task_id"], state="succeeded")
        self.assertIsNone(tasks.update(task["task_id"], state="running"))
        tasks.create("r2", {"x": 1})


class DisconnectTest(unittest.IsolatedAsyncioTestCase):
    async def test_disconnect_while_the_board_is_still_answering(self):
        class SlowRobot:
            def velocity(self, *speed):
                pass

            async def navigate(self, x, y, yaw, on_feedback, on_done):
                await asyncio.sleep(0.05)
                return "goal handle"

        gateway = Gateway(SlowRobot())
        gateway.online, gateway.state = True, {"mode": "WALK", "localized": True}
        session = Session("operator")
        gateway.sessions[session.id] = session
        lease = gateway.control.claim(session.id, 0)
        await gateway.receive(session, message(type="nav.go", data={
            "lease": lease, "request_id": "r", "x": 1, "y": 0, "yaw": 0}))
        await asyncio.sleep(0.01)
        gateway.disconnect(session)
        await asyncio.sleep(0.1)
        self.assertEqual(gateway.tasks.active()["state"], "running")


class BoardTest(unittest.TestCase):
    def test_watchdog_and_estop(self):
        dog = Dog(0)
        dog.command(0.3, 0, 0, 0)
        self.assertEqual(dog.vel, (0, 0, 0))      # STAND ignores motion
        dog.set_mode(True)
        dog.command(0.3, 0, 0, 0)
        dog.step(0.49)
        self.assertNotEqual(dog.vel, (0, 0, 0))
        dog.step(0.5)
        self.assertEqual(dog.reason, "watchdog")
        dog.set_estop(True)
        self.assertFalse(dog.set_mode(True))

    def test_navigation_needs_a_map(self):
        dog = Dog(0)
        dog.set_mode(True)
        self.assertEqual(dog.start_goal(1, 0, 0), "not localized")
        self.assertFalse(dog.localize(0, 0, 0))
        dog.start_mapping()
        dog.step(0.1)
        self.assertTrue(dog.save_map() and dog.localize(0, 0, 0))
        self.assertIsNone(dog.start_goal(1, 0, 0))
        for i in range(2, 40):
            dog.step(i / 10)
        self.assertEqual((round(dog.x, 2), dog.reason), (1, "arrived"))


if __name__ == "__main__":
    unittest.main()
