"""Flags sampled frames with ink inside the 96px safe margin. Needs Pillow and the render."""

import glob
import subprocess
import tempfile

from PIL import Image, ImageChops

with tempfile.TemporaryDirectory() as tmp:
    every_fifth = r"select=not(mod(n\,5))"
    command = ["ffmpeg", "-v", "error", "-i", "out/conviction-launch.mp4"]
    subprocess.run(
        [*command, "-vf", every_fifth, "-vsync", "vfr", f"{tmp}/%04d.png"],
        check=True,
    )
    bad = []
    for i, path in enumerate(sorted(glob.glob(f"{tmp}/*.png"))):
        frame = i * 5
        if 1200 <= frame < 1410:  # the S8 document wall is full-bleed texture by design
            continue
        image = Image.open(path).convert("RGB")
        diff = ImageChops.difference(image, Image.new("RGB", image.size, (250, 249, 245)))
        box = diff.convert("L").point(lambda v: 255 if v > 14 else 0).getbbox()
        if box and (box[0] < 96 or box[1] < 96 or box[2] > 1824 or box[3] > 984):
            bad.append((frame, box))
print("frames outside the safe margin:", bad or "none")
