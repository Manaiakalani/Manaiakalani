"""Render a README road from a public contribution calendar or a repo's commits."""

import argparse
import json
import math
import subprocess
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

from PIL import Image, ImageChops, ImageDraw

ROOT = Path(__file__).resolve().parent
W, H = 960, 216
BG = "#100d18"
IDLE = "#211b2c"
INK = ["#30243c", "#692bd7", "#b13bee", "#fe2d96", "#fd9a3e"]
PITCH = 16
X0 = 56
Y0 = 54


class Calendar(HTMLParser):
    def __init__(self):
        super().__init__()
        self.levels = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "td" and "data-level" in a:
            self.levels[date.fromisoformat(a["data-date"])] = int(a["data-level"])


def inputs(args):
    if args.profile:
        parser = Calendar()
        req = Request(
            "https://github.com/users/"
            + quote(args.profile, safe="")
            + "/contributions",
            headers={"User-Agent": "commit-drive"},
        )
        with urlopen(req, timeout=30) as r:
            parser.feed(r.read().decode())
        levels = parser.levels
        if len(levels) < 350 or not all(0 <= n <= 4 for n in levels.values()):
            raise ValueError("Incomplete GitHub calendar")
        return levels, None
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=(today.weekday() + 1) % 7 + 52 * 7)
    owner, repo = args.repo.split("/")
    query = f"repos/{quote(owner, safe='')}/{quote(repo, safe='')}/commits?since={start}T00:00:00Z&per_page=100"
    # Default branch, all authors (including merge commits); UTC committer days.
    rows = subprocess.check_output(
        ["gh", "api", "--paginate", query, "--jq", ".[] | .commit.committer.date"],
        text=True,
    ).splitlines()
    counts = Counter(
        date.fromisoformat(d[:10])
        for d in rows
        if start <= date.fromisoformat(d[:10]) <= today
    )
    levels = {
        start + timedelta(days=i): sum(
            counts[start + timedelta(days=i)] >= k for k in (1, 3, 6, 10)
        )
        for i in range((today - start).days + 1)
    }
    return levels, sum(counts.values())


def vehicle(model="coupe"):
    # The 96-unit master is centered on (48,48), nose at x=88.
    return (
        Image.open(ROOT / "assets" / f"{model}.png")
        .convert("RGBA")
        .resize((80, 80), Image.Resampling.LANCZOS)
    )


def render(levels, prefix, model="coupe"):
    start = min(levels)
    start -= timedelta(days=(start.weekday() + 1) % 7)
    weeks = (max(levels) - start).days // 7 + 1
    pitch = min(PITCH, (W - 96) // weeks)
    x0 = (W - weeks * pitch) // 2
    dark = Image.new("RGB", (W, H), BG)
    full = dark.copy()
    a, b = ImageDraw.Draw(dark), ImageDraw.Draw(full)
    for day, level in sorted(levels.items()):
        week, row = divmod((day - start).days, 7)
        x = x0 + week * pitch
        y = Y0 + row * PITCH
        box = (x, y, x + pitch - 4, y + PITCH - 4)
        a.rounded_rectangle(box, 2, fill=IDLE)
        b.rounded_rectangle(box, 2, fill=INK[level])
    from handling import simulate

    n = 293
    car = vehicle(model)
    poses = simulate(n)
    from functools import lru_cache

    from chassis import assemble, inputs_for_poses

    signals = inputs_for_poses(poses)

    @lru_cache(maxsize=256)
    def chassis(steer, brake):
        return assemble(car, model, steer, brake)

    # For each row, reveal at the nose if alongside it; off-path rows
    # follow in a shallow wake. No cell ahead of the bumper lights early.
    from bisect import bisect_left

    # Mask so burnout/rubber never draws outside the grid area.
    grid_mask = Image.new("L", (W, H), 0)
    mdraw = ImageDraw.Draw(grid_mask)
    for day in levels:
        week, row = divmod((day - start).days, 7)
        left = x0 + week * pitch
        top = Y0 + row * PITCH
        mdraw.rounded_rectangle(
            (left, top, left + pitch - 4, top + PITCH - 4), 2, fill=255
        )
    rubber = Image.new("L", (W, H))
    ink = ImageDraw.Draw(rubber)
    fronts = []
    for row in range(7):
        cy = Y0 + row * PITCH + (PITCH - 4) / 2
        edge = -W
        sweep = []
        for x, y, h, _, __ in poses:
            nose_x = x + 33 * math.cos(h)
            nose_y = y + 33 * math.sin(h)
            edge = max(edge, nose_x - 0.70 * max(0, abs(cy - nose_y) - 10))
            sweep.append(edge)
        fronts.append(sweep)
    events = [[] for _ in poses]
    done = dark.copy()
    for day, level in sorted(levels.items()):
        week, row = divmod((day - start).days, 7)
        left = x0 + week * pitch
        top = Y0 + row * PITCH
        hit = bisect_left(fronts[row], left)
        box = (left, top, left + pitch - 4, top + PITCH - 4)
        assert hit + 2 < n
        for phase in range(1, 4):
            color = tuple(
                round(
                    int(IDLE[k : k + 2], 16) * (1 - phase / 3)
                    + int(INK[level][k : k + 2], 16) * phase / 3
                )
                for k in (1, 3, 5)
            )
            events[hit + phase - 1].append((box, color))
    # Each wisp keeps some tire velocity, then loses it to the air. Stagger
    # the wheels; identical simultaneous round stamps read as two jet trails.
    wisps = [[] for _ in poses]
    for born in range(1, n):
        x, y, h, slip, wheels = poses[born]
        for side, (wx, wy) in enumerate(wheels):
            if (born + 3 * side) % 6 or slip < 0.16:
                continue
            seed = born * 1.73 + side * 2.31
            vx, vy = (u - v for u, v in zip(wheels[side], poses[born - 1][4][side]))
            for age in range(min(17, n - born)):
                t = age / 17
                carry = 2.8 * (1 - math.exp(-age / 5))
                swirl = math.sin(seed + t * 2.8) * (2 + 4 * t) * t
                px = wx + carry * vx - math.sin(h) * swirl
                py = wy + carry * vy + math.cos(h) * swirl - 3 * t
                opacity = (
                    min(1, (slip - 0.11) / 0.22)
                    * min(1, (age + 1) / 3)
                    * (1 - t) ** 1.25
                )
                wisps[born + age].append((px, py, t, seed, opacity))

    def frame(i):
        d = ImageDraw.Draw(done)
        for box, color in events[i]:
            d.rounded_rectangle(box, 2, fill=color)
        x, y, heading, slip, tires = poses[i]
        pressure = min(1, max(0, (slip - 0.07) / 0.25))
        if i and pressure:
            for last, now in zip(poses[i - 1][4], tires):
                ink.line([last, now], fill=round(162 * pressure), width=3)
        im = done.copy()
        im.paste((12, 8, 16), (0, 0, W, H), ImageChops.multiply(rubber, grid_mask))
        smoke = ImageDraw.Draw(im, "RGBA")
        for px, py, t, seed, opacity in wisps[i]:
            # Broken, wind-stretched clusters. Leave gaps for the rubber to
            # show through and let the lobes separate as the cloud disperses.
            for k in range(3):
                phase = seed + 2.2 * k
                rad = (2.8 + 4 * t) * (1 + 0.23 * math.cos(phase))
                cx = px + math.cos(phase + t) * rad * (0.5 + 1.2 * t)
                cy = py + math.sin(phase + t) * rad * (0.5 + t)
                pts = []
                for j in range(9):
                    angle = j * math.tau / 9
                    r = rad * (1 + 0.16 * math.cos(3 * angle + phase + t))
                    pts.append(
                        (
                            round(cx + r * math.cos(angle) * 1.22),
                            round(cy + r * math.sin(angle) * 0.78),
                        )
                    )
                smoke.polygon(
                    pts,
                    fill=(
                        191 + k * 9,
                        188 + k * 9,
                        201 + k * 8,
                        round(opacity * (70 + 18 * k)),
                    ),
                )
        sprite = chassis(*signals[i]).rotate(
            -math.degrees(heading), resample=Image.Resampling.BICUBIC
        )
        im.paste(sprite, (round(x) - 40, round(y) - 40), sprite)
        return Image.blend(im, dark, (i - (n - 16)) / 15) if i >= n - 16 else im

    # A shared palette includes every data color even in a sparse repo.
    sample = Image.new("RGB", (W, H + 80), BG)
    sample.paste(full, (0, 0))
    sample.paste(car, (0, H), car)
    for j, brake in enumerate((0, 2, 4, 6)):
        demo = chassis(15, brake)
        sample.paste(demo, (500 + 80 * j, H), demo)
    brush = ImageDraw.Draw(sample)
    for j, color in enumerate([IDLE] + INK):
        brush.rectangle((70 + 16 * j, H, 85 + 16 * j, H + 15), fill=color)
    for j in range(96):
        brush.line(
            (180 + j, H, 180 + j, H + 24), fill=(12 + j, 9 + int(0.8 * j), 18 + j)
        )
    for j in range(48):
        v = 48 + j * 4
        brush.rectangle(
            (310 + 3 * j, H, 312 + 3 * j, H + 36), fill=(v, v, min(255, v + 6))
        )
    palette = sample.quantize(colors=192)
    frames = []
    durations = []
    for i in range(n):
        if i > 0 and poses[i][0] > W + 48 and i < n - 16:
            durations[-1] += 40
            continue
        im = frame(i).quantize(palette=palette, dither=Image.Dither.NONE)
        frames.append(im)
        durations.append(40)
    prefix.parent.mkdir(parents=True, exist_ok=True)
    full.save(prefix.with_suffix(".png"))
    tmp = prefix.with_suffix(".pending.gif")
    frames[0].save(
        tmp,
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        loop=0,
        disposal=1,
        optimize=True,
    )
    tmp.replace(prefix.with_suffix(".gif"))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--repo")
    mode.add_argument("--profile")
    p.add_argument("--out", type=Path, default=ROOT / "assets" / "commit-drive")
    p.add_argument("--model", choices=("coupe", "rally", "roadster"), default="coupe")
    args = p.parse_args()
    args.out = (
        args.out
        if args.model == "coupe"
        else args.out.with_name(args.out.name + "-" + args.model)
    )
    levels, total = inputs(args)
    render(levels, args.out, args.model)
    from responsive import export

    export(args.out)
    summary = {
        "source": args.repo or args.profile,
        "first": str(min(levels)),
        "last": str(max(levels)),
        "days": len(levels),
        "active_days": sum(v > 0 for v in levels.values()),
        "commits": total,
    }
    args.out.with_suffix(".json").write_text(json.dumps(summary))
    print(json.dumps(summary))
