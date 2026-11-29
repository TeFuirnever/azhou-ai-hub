#!/usr/bin/env python3

import io
import plistlib
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
ROLES = [
    ('Arrow', 'com.apple.coregraphics.Arrow', 0),
    ('Link', 'com.apple.cursor.13', 0),
    ('Text', 'com.apple.coregraphics.IBeam', 0),
    ('Resize', 'com.apple.cursor.19', 0),
    ('Wait', 'com.apple.coregraphics.Wait', 0),
    ('Copy', 'com.apple.cursor.5', 0),
    ('Help', 'com.apple.cursor.40', 0),
    ('Grab', 'com.apple.cursor.11', 1),
]


def main():
    data = plistlib.loads((ROOT / 'Azhou-Double-Hug-3.6.2.cape').read_bytes())
    canvas = Image.new('RGB', (960, 480), '#211817')
    draw = ImageDraw.Draw(canvas)
    heading = ImageFont.load_default(size=30)
    font = ImageFont.load_default(size=14)
    draw.text((32, 22), 'Azhou Double Hug', font=heading, fill='#fff5ec')
    draw.text((32, 68), '3.6.2  /  Mousecape', font=font, fill='#d2c2b9')
    for row, label in enumerate(('Dark  /  3x', 'Light  /  3x', 'Light  /  1x')):
        draw.text((32, 175 + 110*row), label, font=font, fill='#fff5ec')
    for column, (name, key, frame_index) in enumerate(ROLES):
        x = 115 + column*103
        draw.text((x+24, 107), name, font=font, fill='#fff5ec')
        with Image.open(io.BytesIO(data['Cursors'][key]['Representations'][0])) as strip:
            frame = strip.crop((0, frame_index*32, 32, (frame_index+1)*32)).convert('RGBA')
        for row in range(3):
            y = 133 + row*110
            draw.rounded_rectangle((x, y, x+96, y+97), radius=14,
                                   fill='#342824' if row == 0 else '#f0e9e1')
            size = 96 if row < 2 else 32
            image = frame.resize((size, size), Image.Resampling.NEAREST)
            canvas.paste(image, (x+(96-size)//2, y+(97-size)//2), image)
    canvas.save(ROOT / 'preview.png', optimize=True)


if __name__ == '__main__':
    main()
