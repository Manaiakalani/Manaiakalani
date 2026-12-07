"""Local-space wheel and lamp artwork. No effects are drawn on the road."""

import math

from PIL import Image, ImageDraw


def inputs_for_poses(poses):
    signals = []
    steer = brake = 0.0
    prev_speed = None
    for i, (x, y, body, *_) in enumerate(poses):
        last = poses[max(0, i - 1)]
        dx = x - last[0]
        dy = y - last[1]
        speed = math.hypot(dx, dy) / 0.03
        target = max(-22, min(22, math.degrees(math.atan2(dy, dx) - body))) if i else 0
        steer += 0.45 * (target - steer)
        decel = 0 if prev_speed is None else (prev_speed - speed) / 0.03
        brake += (0.5 if decel > 10 else 0.28) * (
            min(1, max(0, (decel - 8) / 85)) - brake
        )
        signals.append((round(steer / 2) * 2, round(brake * 6)))
        prev_speed = speed
    return signals


def assemble(body, model, steer, brake):
    # Draw behind fenders: only the outside of a turned tire should protrude.
    s = 3
    wheels = Image.new("RGBA", (80 * s, 80 * s))
    d = ImageDraw.Draw(wheels)
    c = math.cos(math.radians(steer))
    sn = math.sin(math.radians(steer))
    for y in (26, 54):

        def pt(u, v, y=y):
            return (round((59 + c * u - sn * v) * s), round((y + sn * u + c * v) * s))

        d.polygon(
            [pt(-6, -2.7), pt(6, -2.7), pt(6, 2.7), pt(-6, 2.7)],
            fill="#161821",
            outline="#72727c",
            width=2,
        )
        edge = -2 if y < 40 else 2
        d.line([pt(-3, edge), pt(3, edge)], fill="#888992", width=2)
    car = wheels.resize(body.size, Image.Resampling.LANCZOS)
    car.alpha_composite(body)
    lamps = Image.new("RGBA", wheels.size)
    d = ImageDraw.Draw(lamps)
    rear = (round(122 + brake * 21), round(34 + brake * 6), round(46 + brake * 5))
    ivory = "#d7cba5"
    for sign in (-1, 1):

        def lamp_pt(x, y, sign=sign):
            return (round(x * s), round((40 + sign * y) * s))

        x = 68 if model == "rally" else 69
        if model == "rally":
            cx, cy = lamp_pt(x, 8)
            d.ellipse((cx - 5, cy - 5, cx + 5, cy + 5), fill=ivory, outline="#625e52")
        else:
            d.line([lamp_pt(x - 1, 9), lamp_pt(x + 1, 6)], fill=ivory, width=4)
        tail = 12 if model == "rally" else 10
        d.line([lamp_pt(tail, 9), lamp_pt(tail + 1, 6)], fill=rear, width=6)
    car.alpha_composite(lamps.resize(body.size, Image.Resampling.LANCZOS))
    return car
