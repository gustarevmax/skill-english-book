"""Встраивает обложку и картинки в книгу: на выходе один файл.

python3 add-images.py текст.md images книга.book.md

Обложка — images/cover.jpg (или .png). Остальные берутся по именам из строк ![Описание][имя].
Большие картинки уменьшаются. Повторный запуск заменяет картинки, добавленные раньше.
"""
import base64
import io
import re
import sys
from pathlib import Path

DATA = re.compile(r'^\s*\[[^\[\]=]+\]:\s*data:')
PLACE = re.compile(r'^!\[[^\[\]]*\]\[([^\[\]]+)\]$')
NAME = re.compile(r'^[a-z0-9]+(-[a-z0-9]+)*$')
SUFFIXES = ('.jpg', '.jpeg', '.png', '.webp', '.gif', '.bmp', '.tif', '.tiff')
# Обложка, картинка в тексте, качество. Следующая строка — если книга вышла слишком большой.
SIZES = [((600, 900), 1200, 82), ((600, 900), 1000, 74), ((480, 720), 800, 66), ((480, 720), 600, 58)]
LIMIT = 11_000_000

try:
    from PIL import Image, ImageOps
except ImportError:
    Image = None


def encode(path, box, quality):
    """Картинка в виде data:… Сведения камеры (EXIF) отбрасываются."""
    if not Image:
        data = path.read_bytes()
        kind = {b'\xff\xd8': 'jpeg', b'\x89P': 'png'}.get(data[:2])
        if not kind or len(data) > 1_500_000:
            sys.exit(f'{path.name}: без библиотеки Pillow подходят только JPEG и PNG до 1,5 МБ (pip install pillow)')
    else:
        with Image.open(path) as image:
            image = ImageOps.exif_transpose(image)
            if image.mode in ('RGBA', 'LA', 'P', 'PA'):
                image = image.convert('RGBA')
                image = Image.alpha_composite(Image.new('RGBA', image.size, 'white'), image)
            image = image.convert('RGB')
            image.thumbnail(box, Image.LANCZOS)
            out = io.BytesIO()
            image.save(out, 'JPEG', quality=quality, optimize=True, progressive=True)
        data, kind = out.getvalue(), 'jpeg'
    return f'data:image/{kind};base64,{base64.b64encode(data).decode()}'


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    text, folder, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    lines = [line for line in text.read_text(encoding='utf-8-sig').splitlines() if not DATA.match(line)]
    names = ['cover']
    for line in lines:
        place = PLACE.match(line.strip())
        if place and place[1] not in names:
            names.append(place[1])
    files = {path.stem: path for path in sorted(folder.iterdir()) if path.suffix.lower() in SUFFIXES} if folder.is_dir() else {}
    wrong = [name for name in names if not NAME.match(name)]
    missing = [name for name in names[1:] if name not in files]
    if wrong or missing:
        sys.exit('\n'.join([f'Имя «{name}» не подходит: нужны строчная латиница, цифры и дефис' for name in wrong] + [f'Нет файла для картинки «{name}»' for name in missing]))
    if 'cover' not in files:
        names = names[1:]
        print('Обложки нет: сайт нарисует её сам')
    for cover, side, quality in SIZES:
        data = [f'[{name}]: {encode(files[name], cover if name == "cover" else (side, side), quality)}' for name in names]
        if not Image or sum(map(len, data)) <= LIMIT:
            break
    if sum(map(len, data)) > LIMIT:
        sys.exit('Картинок слишком много: уберите часть из текста')
    body = '\n'.join(lines).rstrip() + '\n'
    out.write_text(body + ('\n' + '\n'.join(data) + '\n' if data else ''), encoding='utf-8')
    unused = [name for name in files if name not in names]
    if unused:
        print('Не использованы:', ', '.join(unused))
    print(f'Готово: {out}, картинок: {len(data)}, размер {out.stat().st_size / 1e6:.1f} МБ')


main()
