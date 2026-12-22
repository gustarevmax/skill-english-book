"""Достаёт из EPUB текст рассказа, обложку и иллюстрации.

python3 read-epub.py книга.epub папка

В папке появятся source.txt и images/. Картинка в тексте отмечена строкой ![][img-01],
её файл images/img-01.jpg, обложка — images/cover.jpg.
"""
import posixpath
import re
import sys
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree

MAX_FILE = 60_000_000
BLOCKS = {'p', 'div', 'li', 'blockquote', 'section', 'article', 'figure', 'figcaption', 'tr', 'ul', 'ol', 'dt', 'dd', 'body', 'header', 'footer', 'aside', 'table', 'pre'}
HEADINGS = {'h1', 'h2', 'h3', 'h4', 'h5', 'h6'}
SKIP = {'script', 'style', 'head', 'rt', 'nav'}
KINDS = {b'\xff\xd8': '.jpg', b'\x89P': '.png', b'GI': '.gif', b'RI': '.webp'}


def local(tag):
    return tag.rsplit('}', 1)[-1]


class Page(HTMLParser):
    """Собирает абзацы, заголовки и картинки одного файла книги."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items = []
        self.text = ''
        self.heading = False
        self.skip = 0

    def flush(self):
        text = re.sub(r'\s+', ' ', self.text.replace('\u00ad', '')).strip()
        if text:
            self.items.append(('heading' if self.heading else 'text', text))
        self.text = ''

    def handle_starttag(self, tag, attrs):
        tag = tag.split(':')[-1]
        if tag in SKIP:
            self.skip += 1
        if self.skip:
            return
        attrs = dict(attrs)
        if tag in ('img', 'image'):
            src = attrs.get('src') or attrs.get('xlink:href') or attrs.get('href')
            if src:
                self.flush()
                self.items.append(('image', src))
        elif tag == 'br':
            self.text += ' '
        elif tag == 'hr':
            self.flush()
            self.items.append(('break', '***'))
        elif tag in BLOCKS or tag in HEADINGS:
            self.flush()
            if tag in HEADINGS:
                self.heading = True

    def handle_startendtag(self, tag, attrs):
        # <title/> и <script/> сами себя закрывают.
        if tag not in SKIP:
            self.handle_starttag(tag, attrs)
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        tag = tag.split(':')[-1]
        if tag in SKIP:
            self.skip = max(0, self.skip - 1)
        elif not self.skip and (tag in BLOCKS or tag in HEADINGS):
            self.flush()
            if tag in HEADINGS:
                self.heading = False

    def handle_data(self, data):
        if not self.skip:
            self.text += data


class Epub:
    def __init__(self, path):
        self.zip = zipfile.ZipFile(path)
        self.names = set(self.zip.namelist())
        if 'META-INF/encryption.xml' in self.names:
            text = self.read('META-INF/encryption.xml').decode('utf-8', 'replace')
            # Шифрование одних шрифтов чтению не мешает.
            files = re.findall(r'CipherReference[^>]*URI="([^"]+)"', text)
            if any(not re.search(r'\.(otf|ttf|woff2?)$', name, re.I) for name in files):
                sys.exit('Книга защищена DRM, прочитать её нельзя. Нужен файл без защиты.')
        container = ElementTree.fromstring(self.read('META-INF/container.xml'))
        opf = next(e.get('full-path') for e in container.iter() if local(e.tag) == 'rootfile')
        self.base = posixpath.dirname(opf)
        self.package = ElementTree.fromstring(self.read(opf))
        self.manifest = {
            e.get('id'): {'path': self.resolve(self.base, e.get('href', '')), 'type': e.get('media-type', ''), 'props': (e.get('properties') or '').split()}
            for e in self.package.iter() if local(e.tag) == 'item'
        }

    def read(self, name):
        if name not in self.names:
            return b''
        if self.zip.getinfo(name).file_size > MAX_FILE:
            sys.exit(f'Файл {name} внутри книги слишком большой')
        return self.zip.read(name)

    @staticmethod
    def resolve(base, href):
        return posixpath.normpath(posixpath.join(base, unquote(href.split('#')[0])))

    def meta(self, name):
        return next((' '.join((e.text or '').split()) for e in self.package.iter() if local(e.tag) == name and e.text), '')

    def pages(self):
        """Файлы с текстом в порядке чтения."""
        for ref in self.package.iter():
            item = self.manifest.get(ref.get('idref')) if local(ref.tag) == 'itemref' else None
            if item and 'nav' not in item['props'] and 'html' in item['type']:
                page = Page()
                page.feed(self.read(item['path']).decode('utf-8', 'replace'))
                page.close()
                page.flush()
                yield item['path'], page.items

    def cover(self, pages):
        """Обложка: по пометке EPUB 3, по пометке EPUB 2, по названию, наконец первая картинка первой страницы."""
        items = self.manifest
        images = {key: item for key, item in items.items() if item['type'].startswith('image/')}
        marked = next((e.get('content') for e in self.package.iter() if local(e.tag) == 'meta' and e.get('name') == 'cover'), None)
        found = (
            next((item for item in images.values() if 'cover-image' in item['props']), None)
            or images.get(marked)
            or next((item for key, item in images.items() if re.search(r'(?<![a-z])cover', f"{key} {posixpath.basename(item['path'])}".lower()) and 'back' not in key.lower()), None)
        )
        if found:
            return found['path']
        path, first = pages[0] if pages else ('', [])
        only = [value for kind, value in first if kind == 'image']
        return self.resolve(posixpath.dirname(path), only[0]) if only and len(first) <= 2 else None


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    book, out = Epub(sys.argv[1]), Path(sys.argv[2])
    images = out / 'images'
    images.mkdir(parents=True, exist_ok=True)
    pages = list(book.pages())
    cover = book.cover(pages)
    saved, lost = {}, []

    def save(path, name):
        data = book.read(path)
        suffix = KINDS.get(data[:2])
        if not suffix:
            lost.append(path)
            return None
        (images / f'{name}{suffix}').write_bytes(data)
        return name

    if cover:
        save(cover, 'cover')
    lines, words, chapters = [], 0, []
    for path, items in pages:
        for kind, value in items:
            if kind == 'image':
                image = book.resolve(posixpath.dirname(path), value)
                if image == cover:
                    continue
                if image not in saved:
                    number = sum(1 for name in saved.values() if name) + 1
                    saved[image] = save(image, f'img-{number:02}')
                if saved[image]:
                    lines.append(f'![][{saved[image]}]')
            elif kind == 'heading':
                lines.append(f'# {value}')
                chapters.append([value, 0])
            else:
                lines.append(value)
                count = len(re.findall(r"[^\W_]+(?:['’-][^\W_]+)*", value))
                words += count
                if chapters:
                    chapters[-1][1] += count
    (out / 'source.txt').write_text('\n\n'.join(lines) + '\n', encoding='utf-8')

    print(f"Название: {book.meta('title') or 'не указано'}\nАвтор: {book.meta('creator') or 'не указан'}")
    print(f"Слов: {words}\nОбложка: {'есть' if any(images.glob('cover.*')) else 'нет'}")
    print(f"Картинок в тексте: {sum(1 for name in saved.values() if name)}")
    print('Заголовки:')
    for title, count in chapters:
        print(f'  {title} — слов: {count}')
    for path in lost:
        print(f'Внимание: картинку {path} взять не получилось (SVG или неизвестный вид)')


main()
