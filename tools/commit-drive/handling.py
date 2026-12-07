"""Arcade handling in pixels/seconds. Sample at 25 fps; integrate at 100 Hz."""

import math


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def racing_line(x):
    # An opening sweeper, a late tight apex and a fast, shallow exit.
    return 108 + sum(
        a * math.exp(-0.5 * ((x - center) / width) ** 2)
        for center, a, width in ((230, -38, 83), (438, 41, 59), (717, -30, 96))
    )


def simulate(n):
    x, y = -45.0, 108.0
    body = travel = yaw_rate = accel = 0.0
    speed = 74.0
    dt = 0.01
    poses = []
    for _ in range(n):
        c, s = math.cos(body), math.sin(body)
        tires = [
            (x - 19.5 * c - offset * s, y - 19.5 * s + offset * c)
            for offset in (-13.5, 13.5)
        ]
        poses.append((x, y, body, abs(body - travel), tires))
        for _ in range(3):  # 30 ms of driving per 40 ms of GIF playback
            # Look through the bend, not at the current lateral position.
            lead = 20 + 0.24 * speed
            aim = math.atan2(racing_line(x + lead) - y, lead)
            slope = lambda u: math.atan((racing_line(u + 4) - racing_line(u - 4)) / 8)
            corner = abs(slope(x + 68) - slope(x + 18))
            cruise = 187 - 82 * min(1, corner * 1.9)
            demand = clamp((cruise - speed) * 3, -160, 94)
            accel += (demand - accel) * dt * 7
            speed += accel * dt
            # Steering rotates the shell first. Lateral grip pulls the velocity
            # vector into line later; yaw damping catches the slide on exit.
            steer = clamp(
                4.2 * (aim - travel) + 2.4 * (aim - body) - 0.34 * yaw_rate, -2.3, 2.3
            )
            yaw_rate += (steer - yaw_rate) * dt * 7
            body += yaw_rate * dt
            grip = 5.8 - 2.4 * min(1, abs(yaw_rate))
            travel += (body - travel) * grip * dt
            x += math.cos(travel) * speed * dt
            y += math.sin(travel) * speed * dt
    return poses
