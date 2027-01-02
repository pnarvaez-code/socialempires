#!/usr/bin/env python3
"""Iconos para instalar el juego (web y APK): el rey Arturo de 2011 sobre su prado, con marco dorado.

    python tools/build_app_icons.py /ruta/realesrgan-x4plus-anime.param
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

from build_html5_hd import Upscaler

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / 'assets/html5/app'
APK = ROOT / 'android/app/src/main/res'
SIDE = 1024


def meadow():
    page = Image.new('RGB', (SIDE, SIDE))
    draw = ImageDraw.Draw(page)
    for y in range(SIDE):
        share = y / SIDE
        draw.line((0, y, SIDE, y), fill=tuple(round(a + (b - a) * share) for a, b in zip((88, 184, 240), (206, 240, 255))))
    draw.ellipse((-420, 560, 900, 1700), fill=(126, 198, 52))
    draw.ellipse((300, 620, 1500, 1800), fill=(98, 176, 38))
    return page.convert('RGBA')


def main():
    strip = Image.open(ROOT / 'assets/html5/ui/2011/king.webp').convert('RGBA')
    king = Upscaler(Path(sys.argv[1]), 4)(strip.crop((0, 0, strip.width // 24, strip.height)), 4)
    king = king.crop(king.getchannel('A').point(lambda value: 255 if value > 20 else 0).getbbox())

    def portrait(width):
        small = king.convert('RGBa').resize((width, round(king.height * width / king.width)), Image.LANCZOS).convert('RGBA')
        layer = Image.new('RGBA', (SIDE, SIDE))
        layer.alpha_composite(small, ((SIDE - width) // 2, SIDE - small.height))
        return layer

    framed = Image.new('RGBA', (SIDE, SIDE))
    inside = meadow()
    inside.alpha_composite(portrait(800))
    mask = Image.new('L', (SIDE, SIDE))
    ImageDraw.Draw(mask).rounded_rectangle((20, 20, SIDE - 20, SIDE - 20), 190, fill=255)
    framed.paste(inside, (0, 0), mask)
    draw = ImageDraw.Draw(framed)
    for inset, thick, color in ((8, 64, (110, 52, 10)), (18, 44, (250, 190, 40)), (18, 16, (255, 232, 130))):
        draw.rounded_rectangle((inset, inset, SIDE - inset, SIDE - inset), 200 - inset, outline=color, width=thick)

    WEB.mkdir(parents=True, exist_ok=True)
    for side in (192, 512):
        framed.resize((side, side), Image.LANCZOS).save(WEB / f'icon-{side}.png', optimize=True)
    # Android recorta este icono en círculo o cuadrado: el rey queda dentro de la zona segura.
    safe = meadow()
    lifted = portrait(660)
    safe.alpha_composite(lifted)
    safe.convert('RGB').resize((512, 512), Image.LANCZOS).save(WEB / 'icon-maskable.png', optimize=True)
    for folder, name, image, side in (('mipmap-xxxhdpi', 'ic_launcher', framed, 192), ('mipmap-xxxhdpi', 'ic_launcher_back', meadow(), 432), ('mipmap-xxxhdpi', 'ic_launcher_front', lifted, 432)):
        (APK / folder).mkdir(parents=True, exist_ok=True)
        image.resize((side, side), Image.LANCZOS).save(APK / folder / f'{name}.webp', quality=92, method=6)


if __name__ == '__main__':
    main()
