"""Mapas de batalla de 2011: las siete láminas del barco y el zepelín, el Infierno y la Supervivencia.

    python tools/build_html5_maps.py --ffdec /ruta/ffdec-cli.jar --model realesr-animevideov3-x4.param

El modelo de ampliación es el de build_html5_hd.py. Las láminas salen al doble de su tamaño.
"""
import argparse
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from build_html5_hd import Upscaler
from build_html5_ui import ROOT, export, find

ART = ROOT / 'assets/images_new'
OUT = ROOT / 'assets/html5/ui/quests'
PAGE = (723, 562)  # El tamaño de las láminas en PopupQuestsManager.
# nombre: (tipo, número del símbolo en el SWF, recorte)
PIECES = {'lock': ('shape', 2828, None), 'arrow': ('shape', 618, None), 'star': ('sprite', 2834, (0, 0, 130, 146)), 'star-off': ('sprite', 2834, (0, 0, 130, 146))}
RIBBON = 2824


def sheet(name):
    return Image.open(ART / f'{name}.jpg').convert('RGBA')


def fill(image, size):
    """Cubre `size` sin deformar: recorta lo que sobra por los lados."""
    ratio = max(size[0] / image.width, size[1] / image.height)
    image = image.resize((round(image.width * ratio), round(image.height * ratio)), Image.LANCZOS)
    left, top = (image.width - size[0]) // 2, (image.height - size[1]) // 2
    return image.crop((left, top, left + size[0], top + size[1]))


def survival(grow):
    """No tenía lámina propia: las dos ilustraciones originales sobre un mapa original."""
    page = fill(grow(sheet('mapa4'), 2), (PAGE[0] * 2, PAGE[1] * 2))
    for name, x, y in (('SURVIVAL_DESIERTO', 200, 255), ('SURVIVAL_MINERAL', 523, 255)):
        picture = grow(sheet(name), 2.9)
        frame = Image.new('RGBA', (picture.width + 28, picture.height + 28), (255, 255, 255, 255))
        ImageDraw.Draw(frame).rectangle((7, 7, frame.width - 8, frame.height - 8), fill=(122, 74, 30, 255))
        frame.paste(picture, (14, 14))
        corner = (x * 2 - frame.width // 2, y * 2 - frame.height // 2)
        shade = Image.new('RGBA', page.size)
        shade.paste((20, 40, 60, 130), (corner[0] + 6, corner[1] + 12, corner[0] + 6 + frame.width, corner[1] + 12 + frame.height))
        page.alpha_composite(shade.filter(ImageFilter.GaussianBlur(10)))
        page.alpha_composite(frame, corner)
    return page


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--ffdec', type=Path, required=True)
    parser.add_argument('--model', type=Path, required=True)
    options = parser.parse_args()
    grow = Upscaler(options.model, 4)
    OUT.mkdir(parents=True, exist_ok=True)
    for number in range(1, 8):
        grow(sheet(f'quests_manager_img_{number}'), 2).convert('RGB').save(OUT / f'map{number}.webp', quality=82, method=6)
    fill(grow(sheet('quests_island_manager_img_1'), 2), (PAGE[0] * 2, PAGE[1] * 2)).convert('RGB').save(OUT / 'map8.webp', quality=82, method=6)
    survival(grow).convert('RGB').save(OUT / 'map9.webp', quality=82, method=6)
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        for kind, number, zoom in (('shape', [2828, 618], 2), ('sprite', [2834], 2), ('image', [RIBBON], 1)):
            export(options.ffdec, kind, number, work / kind, zoom)
        for name, (kind, number, box) in PIECES.items():
            path = find(work / kind, number)
            image = Image.open(path.with_name('2.png') if name == 'star' else path).convert('RGBA')
            image = image.crop(box) if box else image
            image.crop(image.getchannel('A').getbbox()).save(OUT / f'{name}.webp', quality=88, method=6, alpha_quality=95)
        ribbon = Image.open(find(work / 'image', RIBBON)).convert('RGBA')
        grow(ribbon, 3).save(OUT / 'ribbon.webp', quality=88, method=6, alpha_quality=95)


if __name__ == '__main__':
    main()
