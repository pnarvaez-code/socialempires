"""Extrae del SWF original las piezas de la interfaz de 2011 para el cliente HTML5.

El SWF solo se lee aquí, en el equipo de desarrollo: el navegador recibe imágenes
WebP y las dos tipografías del juego. Hace falta Java y FFDec
(https://github.com/jindrapetrik/jpexs-decompiler). Las piezas que en 2011 eran imágenes
pequeñas se amplían con Real-ESRGAN (pip install ncnn; el modelo realesrgan-x4plus-anime
viene en el paquete realesrgan-ncnn-py).

    python tools/build_html5_ui.py --ffdec /ruta/ffdec-cli.jar --model /ruta/realesrgan-x4plus-anime.param
"""
import argparse
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SWF = ROOT / 'assets/flash/SocialEmpires1.0.14sec-fast.swf'
OUT = ROOT / 'assets/html5/ui/2011'
FONTS = {'ErasBold': 'eras-bold', 'ArialRoundedBold': 'arial-rounded'}
ZOOM = 3

# nombre del archivo: número del símbolo dentro del SWF
SHAPES = {
    'loading': 6, 'scroll-bar': 88, 'resources': 226, 'xp-bar': 286, 'xp-star': 292, 'add-cash': 296, 'cash-pill': 298,
    'ribbon': 271, 'plaque': 276, 'people': 278, 'bubble': 708,
    'window': 1366, 'title': 1367, 'title-scroll': 2131, 'info': 215, 'cell': 3039,
    'button-blue': 437, 'button-green': 432, 'button-grey': 1870, 'button-brown': 378,
    'ally': 2785, 'ally-star': 2798, 'assist': 2788, 'hanger-tool': 158,
    'square': 139, 'zoom-track': 565, 'zoom-out': 568, 'zoom-in': 571,
    'stat-attack': 1605, 'stat-interval': 1634, 'stat-range': 1638, 'stat-speed': 2985, 'stat-people': 3442, 'sell': 3343, 'bills': 23,
    'portrait': 3350, 'train': 3456, 'slot': 3448,
}
BUTTONS = {
    'close': 76, 'build': 105, 'pointer': 98, 'gift': 111, 'world': 118, 'remove': 92, 'collect': 123, 'collections': 173, 'news': 179,
    'units': 185, 'gears': 243, 'music-on': 246, 'sound-on': 249,
    'music-off': 258, 'sound-off': 261, 'move': 3399, 'store': 3403, 'flip': 3406,
}
# En el cliente eran imágenes pequeñas, no dibujos vectoriales: se amplían rehaciendo el contorno.
ENLARGED = 4
BITMAPS = set(BUTTONS) | {'add-ally', 'portrait', 'train', 'slot', 'square', 'zoom-track', 'zoom-out', 'zoom-in', 'ally-star', 'assist', 'people', 'add-cash', 'sell',
                          'stat-attack', 'stat-interval', 'stat-range', 'stat-speed', 'stat-people'}
SPLIT = {'button-brown', 'title-scroll'}
SPRITES = {'daily': 981}
IMAGES = {'add-ally': 3281}
DRAWN = ('axe', 'pick', 'sword')  # Ya sueltas en la carpeta de arriba: para los botones grandes de la ficha.
KING = 2310  # GameShowHostMC: el rey Arturo que presenta los objetivos.
KING_FRAMES = [round(1 + step * 267 / 24) for step in range(24)]  # Su bucle de espera, a 24 fotogramas por segundo.


def export(jar, kind, ids, folder, zoom=ZOOM):
    subprocess.run(['java', '-jar', str(jar), '-zoom', str(zoom), '-selectid', ','.join(map(str, ids)), '-format', f'{kind}:png', '-export', kind,
                    str(folder), str(SWF)], check=True, capture_output=True)


def find(folder, number):
    """Un archivo por símbolo («88.png», «3281_Nombre.png») o una carpeta con sus fotogramas."""
    for path in folder.rglob('*.png'):
        inside = path.relative_to(folder).parts
        if len(inside) > 1 and path.stem == '1' and inside[0].split('_')[1] == str(number):
            return path
        if len(inside) == 1 and path.stem.split('_')[0] == str(number):
            return path
    raise SystemExit(f'FFDec no ha exportado el símbolo {number}')


def seamless(image):
    """Flash estira el centro de estas piezas; FFDec deja huecos entre los cortes. Se unen los extremos."""
    alpha = image.getchannel('A').crop((0, image.height // 2, image.width, image.height // 2 + 1)).tobytes()
    right = max(x for x in range(image.width * 2 // 3, image.width - 20) if alpha[x] < 250) + 3
    left = image.width // 4
    joined = Image.new('RGBA', (left + 60 + image.width - right, image.height))
    joined.paste(image.crop((0, 0, left, image.height)), (0, 0))
    joined.paste(image.crop((left - 1, 0, left, image.height)).resize((60, image.height)), (left, 0))
    joined.paste(image.crop((right, 0, image.width, image.height)), (left + 60, 0))
    return joined


def save(path, name, upscaler):
    with Image.open(path) as image:
        image = image.convert('RGBA')
        image = image.crop(image.getchannel('A').getbbox())
        if name in BITMAPS:
            image = upscaler(image, ENLARGED)
        if name in SPLIT:
            image = seamless(image)
        image.save(OUT / f'{name}.webp', quality=88, method=6, alpha_quality=95)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--ffdec', type=Path, required=True)
    parser.add_argument('--model', type=Path, required=True)
    options = parser.parse_args()
    from build_html5_hd import Upscaler
    jar, upscaler = options.ffdec, Upscaler(options.model, 4)
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        for kind, table in (('shape', SHAPES), ('button', BUTTONS), ('sprite', SPRITES), ('image', IMAGES)):
            for folder, zoom, names in ((work / kind, ZOOM, table.keys() - BITMAPS), (work / f'{kind}-1', 1, table.keys() & BITMAPS)):
                if names:
                    export(jar, kind, [table[name] for name in names], folder, zoom)
                for name in names:
                    save(find(folder, table[name]), name, upscaler)
        for name in DRAWN:
            with Image.open(OUT.parent / f'{name}.webp') as image:
                upscaler(image.convert('RGBA'), ENLARGED).save(OUT / f'{name}.webp', quality=88, method=6, alpha_quality=95)
        king(jar, work / 'king')
        fonts(jar, work / 'fonts')


def king(jar, work):
    """Tira horizontal con el busto del rey, reflejado como lo colocaba el juego."""
    export(jar, 'sprite', [KING], work, zoom=1)
    folder = next(work.iterdir())
    frames = [Image.open(folder / f'{number}.png').convert('RGBA') for number in KING_FRAMES]
    width, height = frames[0].width, round(frames[0].height * 0.62)
    strip = Image.new('RGBA', (width * len(frames), height))
    for index, frame in enumerate(frames):
        strip.paste(frame.transpose(Image.Transpose.FLIP_LEFT_RIGHT).crop((0, 0, width, height)), (index * width, 0))
    strip.save(OUT / 'king.webp', quality=86, method=6, alpha_quality=90)


def fonts(jar, work):
    from fontTools.ttLib import TTFont
    for name, slug in FONTS.items():
        folder = work / name
        subprocess.run(['java', '-jar', str(jar), '-format', 'font:ttf', '-export', 'font', str(folder), str(ROOT / f'assets/fonts/en_{name}.swf')], check=True, capture_output=True)
        font = TTFont(next(folder.rglob('*.ttf')))
        font.flavor = 'woff2'
        font.save(ROOT / f'assets/html5/fonts/{slug}.woff2')


if __name__ == '__main__':
    main()
