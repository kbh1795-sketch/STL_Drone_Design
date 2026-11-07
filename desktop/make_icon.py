"""Plain program icon: quadcopter top view, one colour. usage: python desktop/make_icon.py -> icon.png, icon.ico"""
import os
from PIL import Image, ImageDraw
HERE = os.path.dirname(os.path.abspath(__file__))
S, INK = 512, (40, 60, 90, 255)
im = Image.new("RGBA", (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
d.rounded_rectangle([16, 16, S - 16, S - 16], radius=96, fill=(255, 255, 255, 255), outline=INK, width=14)
c, a, r = S / 2, 128, 62                      # centre, arm offset, rotor radius
for sx, sy in [(-1, -1), (1, -1), (-1, 1), (1, 1)]:
    x, y = c + sx * a, c + sy * a
    d.line([c, c, x, y], fill=INK, width=22)
    d.ellipse([x - r, y - r, x + r, y + r], outline=INK, width=16)
d.rounded_rectangle([c - 40, c - 40, c + 40, c + 40], radius=14, fill=INK)
im.save(os.path.join(HERE, "icon.png"))
im.save(os.path.join(HERE, "icon.ico"), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("icon.png, icon.ico")
