"""Simulated quadruped "lower controller". Pure Python, no ROS.

All times are monotonic seconds, passed in by the caller so tests are exact.
"""
import math

ZERO = (0.0, 0.0, 0.0)
LIMITS = (0.6, 0.4, 1.0)      # max |vx| m/s, |vy| m/s, |wz| rad/s
WATCHDOG = 0.5                # stop if no velocity command for this long
NAV_SPEED = 0.5
MAP_SIZE, MAP_RES = 100, 0.1  # 100 x 100 cells of 0.1 m = 10 m x 10 m
MAP_ORIGIN = -5.0             # x and y of cell (0, 0)
JOINTS = [f"{leg}_{part}" for leg in ("FL", "FR", "RL", "RR") for part in ("hip", "thigh", "calf")]


class Dog:
    def __init__(self, now, watchdog=True):
        self.watchdog = watchdog
        self.mode = "STAND"
        self.vel = ZERO
        self.x = self.y = self.yaw = 0.0
        self.battery = 86.0
        self.hot = False
        self.estop = False
        self.mapping = False
        self.map_saved = False
        self.localized = False
        self.grid = [-1] * (MAP_SIZE * MAP_SIZE)   # -1 unknown, 0 free, 100 wall
        self.map_version = 0
        self.goal = None                           # (x, y, yaw) while navigating
        self.reason = "boot"
        self.start = self.last_cmd = self.last_step = now

    def _halt(self, reason):
        self.vel, self.reason = ZERO, reason

    def set_mode(self, walk):
        if walk and self.estop:
            return False
        self.goal = None
        self.mode = "WALK" if walk else "STAND"
        self._halt("mode")
        return True

    def set_estop(self, on):
        self.estop = on
        if on:
            self.goal = None
            self._halt("estop")

    def command(self, vx, vy, wz, now):
        """Manual velocity. Ignored while navigating, and motion needs WALK."""
        vel = tuple(max(-lim, min(lim, v)) for v, lim in zip((vx, vy, wz), LIMITS))
        if self.goal or (vel != ZERO and (self.estop or self.mode != "WALK")):
            return
        self.vel, self.last_cmd = vel, now
        self.reason = "manual" if vel != ZERO else "zero"

    def save_map(self):
        self.mapping = False
        self.map_saved = any(cell != -1 for cell in self.grid)
        return self.map_saved

    def start_mapping(self):
        self.mapping, self.map_saved, self.localized = True, False, False
        self.grid = [-1] * len(self.grid)
        self.map_version += 1

    def localize(self, x, y, yaw):
        if not self.map_saved:
            return False
        self.x, self.y, self.yaw, self.localized = x, y, yaw, True
        return True

    def start_goal(self, x, y, yaw):
        """Returns None if accepted, otherwise the reason for rejection."""
        if self.estop:
            return "estop"
        if self.mode != "WALK":
            return "not in WALK"
        if not self.localized:
            return "not localized"
        if self.goal:
            return "already navigating"
        if max(abs(x), abs(y)) > 4.5:
            return "goal outside map"
        self.goal = (x, y, yaw)
        self.reason = "navigating"
        return None

    def cancel_goal(self):
        self.goal = None
        self._halt("canceled")

    def distance_to_goal(self):
        return math.hypot(self.goal[0] - self.x, self.goal[1] - self.y) if self.goal else 0.0

    def step(self, now):
        dt = max(0.0, min(now - self.last_step, 0.2))
        self.last_step = now
        if self.goal:
            # Straight line only. A real robot would run Nav2 here.
            dist = self.distance_to_goal()
            if dist <= NAV_SPEED * dt + 0.02:
                self.x, self.y, self.yaw = self.goal
                self.goal = None
                self._halt("arrived")
            else:
                self.yaw = math.atan2(self.goal[1] - self.y, self.goal[0] - self.x)
                self.vel, self.reason = (NAV_SPEED, 0.0, 0.0), "navigating"
        elif self.watchdog and self.vel != ZERO and now - self.last_cmd >= WATCHDOG:
            self._halt("watchdog")

        vx, vy, wz = self.vel
        self.x += (vx * math.cos(self.yaw) - vy * math.sin(self.yaw)) * dt
        self.y += (vx * math.sin(self.yaw) + vy * math.cos(self.yaw)) * dt
        self.yaw = math.atan2(math.sin(self.yaw + wz * dt), math.cos(self.yaw + wz * dt))
        self.x, self.y = (max(-4.9, min(4.9, v)) for v in (self.x, self.y))
        self.battery = max(0.0, self.battery - dt * (0.05 if self.vel != ZERO else 0.01))
        if self.mapping:
            self._scan(radius=2.5)

    def _scan(self, radius):
        """Reveal the cells near the robot: a square room with one pillar."""
        changed = False
        reach = int(radius / MAP_RES)
        cx, cy = (int((v - MAP_ORIGIN) / MAP_RES) for v in (self.x, self.y))
        for row in range(max(0, cy - reach), min(MAP_SIZE, cy + reach + 1)):
            for col in range(max(0, cx - reach), min(MAP_SIZE, cx + reach + 1)):
                index = row * MAP_SIZE + col
                if self.grid[index] != -1 or math.hypot(col - cx, row - cy) > reach:
                    continue
                wall = row in (0, 1, MAP_SIZE - 2, MAP_SIZE - 1) or col in (0, 1, MAP_SIZE - 2, MAP_SIZE - 1)
                pillar = 70 <= col < 76 and 70 <= row < 76
                self.grid[index] = 100 if wall or pillar else 0
                changed = True
        self.map_version += changed

    def joints(self, now):
        t = now - self.start
        moving = 1 if self.vel != ZERO else 0
        result = []
        for i, name in enumerate(JOINTS):
            result.append({
                "name": name,
                "position": round(0.1 * moving * math.sin(8 * t + i), 3),
                "torque": round(moving * (2.0 + math.sin(2 * t + i)), 2),
                "temp": 86.0 if self.hot and i == 0 else round(37 + i * 0.8 + 4 * moving + math.sin(t + i), 1),
                "current": round(0.3 + moving * (1.0 + 0.3 * math.sin(t + i)), 2),
            })
        return result
