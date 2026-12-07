"""Encode both README sizes from a single forward pass over the GIF."""

from pathlib import Path

from PIL import Image, ImageSequence


def export(prefix):
    prefix = Path(prefix)
    desktop, mobile, durations = [], [], []
    with Image.open(prefix.with_suffix(".gif")) as gif:
        for frame in ImageSequence.Iterator(gif):
            desktop.append(frame.convert("RGB"))
            durations.append(frame.info["duration"])
    # Retain the existing shared palette, including colors from the finished grid.
    sample = desktop[len(desktop) // 2].copy()
    with Image.open(prefix.with_suffix(".png")) as poster:
        sample.paste(poster.crop((720, 0, 960, 216)), (720, 0))
    palette = sample.quantize(colors=128)
    for rgb in desktop:
        small = rgb.resize((480, 108), Image.Resampling.BOX)
        mobile.append(small.quantize(palette=palette, dither=Image.Dither.NONE))
    for suffix, frames in [("", desktop), ("-mobile", mobile)]:
        target = prefix.with_name(prefix.name + suffix + ".webp")
        temp = target.with_suffix(".pending.webp")
        frames[0].save(
            temp,
            save_all=True,
            append_images=frames[1:],
            duration=durations,
            loop=0,
            lossless=True,
            method=3,
        )
        temp.replace(target)


if __name__ == "__main__":
    import sys

    for arg in sys.argv[1:]:
        export(arg)
