"""Считает то, что трудно заметить глазом: длину текста и глав, длинные предложения, обрывки, однострочные абзацы.

python3 check-text.py story.txt [--level B1] [--words 5000] [--show 12]

Скрипт ничего не исправляет и не понимает смысла: он показывает места, на которые стоит посмотреть.
"""
import argparse
import re
import sys
from pathlib import Path

LIMIT = {'A1': 10, 'A1.5': 12, 'A2': 14, 'B1': 20, 'B1.5': 25, 'B2': 30}
PACE = {'A1': 90, 'A1.5': 100, 'A2': 110, 'B1': 130, 'B1.5': 145, 'B2': 160}
LEVELS = ['A1', 'A1.5', 'A2', 'B1', 'B1.5', 'B2', 'C1', 'C2', 'native']
WORD = re.compile(r"[^\W_]+(?:['’\-][^\W_]+)*")
# В китайском, японском и тайском слова не разделены пробелами, считать их так нельзя.
NO_SPACES = re.compile(r'[\u0e00-\u0e7f\u3040-\u30ff\u3400-\u9fff]')
QUOTES = '"“”„«»‘’\''
ENDING = re.compile(r'(?<=[.!?…])([' + QUOTES + r')]*)\s+(?=[' + QUOTES + r'(¿¡—–-]*\s*[^\W\d_a-zа-яё]|[' + QUOTES + r'(¿¡—–-]*\s*\d)')
TITLES = re.compile(r'\b(?:Mr|Mrs|Ms|Dr|St|Prof|Sr|Sra|Herr|Fr|M|г|ул|им)\.$')
PICTURE = re.compile(r'^!\[\]\[([a-z0-9-]+)\]$')
FORBIDDEN = re.compile(r'[\[\]{}=|]')


def words(text):
    return WORD.findall(text)


def sentences(paragraph):
    parts, start = [], 0
    for match in ENDING.finditer(paragraph):
        piece = paragraph[start:match.end(1)]
        # «Where?” I asked.» — это одно предложение, хотя I с большой буквы.
        tag = match.group(1) and piece.rstrip(QUOTES)[-1] in '?!' and paragraph[match.end():].startswith('I ')
        if TITLES.search(piece) or tag:
            continue
        parts.append(piece.strip())
        start = match.end()
    parts.append(paragraph[start:].strip())
    return [part for part in parts if words(part)]


def line_numbers(block, parts):
    """Номер строки файла, где начинается каждое предложение абзаца."""
    paragraph = ' '.join(line for _, line in block)
    numbers, at = [], 0
    for part in parts:
        at = paragraph.find(part, at)
        end, number = 0, block[0][0]
        for number, line in block:
            end += len(line) + 1
            if at < end:
                break
        numbers.append(number)
        at += len(part)
    return numbers


def mark_speech(paragraph, parts):
    """Для каждого предложения: есть ли в нём прямая речь. Реплика может начаться в середине абзаца и длиться несколько предложений."""
    if paragraph[0] in '‘—–-':
        return [True] * len(parts)
    inside, marks = False, []
    for part in parts:
        speech = inside
        for sign in part:
            if sign == '"':
                inside = not inside
            elif sign in '„«' or (sign == '“' and not inside):
                inside = True
            elif sign in '”»' or (sign == '“' and inside):
                inside = False
            speech = speech or inside
        marks.append(speech)
    return marks


def main():
    parser = argparse.ArgumentParser(description='Проверка текста истории')
    parser.add_argument('file')
    parser.add_argument('--level', choices=LEVELS, default='native')
    parser.add_argument('--words', type=int, help='заказанный объём')
    parser.add_argument('--show', type=int, default=12, help='сколько примеров показывать')
    args = parser.parse_args()

    try:
        text = Path(args.file).read_text(encoding='utf-8-sig')
    except (OSError, UnicodeDecodeError) as error:
        sys.exit(f'Не удалось прочитать файл: {error}')

    lines = text.splitlines()
    chapters, current, block, pictures = [], None, [], []
    first = next((i for i, line in enumerate(lines) if line.strip()), None)
    if first is None:
        sys.exit('Файл пустой')

    def close():
        nonlocal block
        if block:
            current['paragraphs'].append((block, ' '.join(line for _, line in block)))
            block = []

    # Название — первая строка, если после неё пустая и в ней нет точки в конце.
    title = lines[first].strip()
    alone = first + 1 >= len(lines) or not lines[first + 1].strip()
    has_title = alone and not title.startswith('#') and title[-1] not in '.!?…"”»。！？'
    current = {'title': '(без главы)', 'paragraphs': []}
    chapters.append(current)
    for number, line in enumerate(lines[first + 1 if has_title else first:], (first + 2 if has_title else first + 1)):
        line = line.strip()
        if line.startswith('#'):
            close()
            current = {'title': line.lstrip('# '), 'paragraphs': []}
            chapters.append(current)
        elif not line or line == '***':
            close()
        elif PICTURE.match(line):
            close()
            pictures.append((number, PICTURE.match(line)[1]))
        else:
            block.append((number, line))
    close()
    chapters = [chapter for chapter in chapters if chapter['paragraphs'] or chapter['title'] != '(без главы)']

    everything = [(n, p) for chapter in chapters for n, p in chapter['paragraphs']]
    if not everything:
        sys.exit('В файле нет текста, только заголовки')
    total = sum(len(words(p)) for _, p in everything)

    check_pictures(Path(args.file).parent / 'images', pictures)

    if NO_SPACES.search(' '.join(p for _, p in everything)):
        signs = sum(len(re.findall(r'\w', p)) for _, p in everything)
        print(f'Язык без пробелов между словами: знаков {signs}. Длину предложений проверь сам.')
        return

    pace = PACE.get(args.level, 190)
    print(f'Слов: {total}, чтения примерно {max(1, round(total / pace))} мин')
    if args.words:
        off = round((total - args.words) / args.words * 100)
        print(f'Заказано: {args.words}, отклонение {off:+d}%' + (' — заметно, проверь' if abs(off) > 15 else ''))
    if len(chapters) > 1:
        for chapter in chapters:
            print(f"  {sum(len(words(p)) for _, p in chapter['paragraphs']):>6}  {chapter['title']}")

    split = []
    for block, p in everything:
        parts = sentences(p)
        split.append((line_numbers(block, parts), parts, mark_speech(p, parts)))
    flat = [(n, s, speech) for numbers, parts, marks in split for n, s, speech in zip(numbers, parts, marks)]
    narration = [len(words(s)) for _, s, speech in flat if not speech]
    if narration:
        print(f'\nСредняя длина предложения вне реплик: {sum(narration) / len(narration):.1f} слова')

    limit = LIMIT.get(args.level)
    if limit:
        long = [(n, s) for n, s, _ in flat if len(words(s)) > limit]
        report(f'Длиннее {limit} слов (предел для {args.level})', long, args.show)

    short = [(n, s) for n, s, speech in flat if not speech and len(words(s)) <= 3]
    share = round(len(short) / len(narration) * 100) if narration else 0
    report(f'Не больше трёх слов вне реплик, {share}% — нет ли обрывков', short, args.show)

    prose = [parts for _, parts, marks in split if not any(marks)]
    single = [parts for parts in prose if len(parts) == 1]
    if prose:
        share = round(len(single) / len(prose) * 100)
        print(f'\nАбзацев из одного предложения вне реплик: {len(single)} из {len(prose)} ({share}%)' + (' — многовато, похоже на манеру' if share > 40 and len(prose) > 10 else ''))

    bad = [(n, line.strip()) for n, line in enumerate(lines, 1) if FORBIDDEN.search(line) and not PICTURE.match(line.strip())]
    if bad:
        report('Знаки [ ] { } = |, их не примет adapt-story', bad, args.show)


def check_pictures(folder, pictures):
    """У каждой метки в тексте есть файл, у каждого файла — метка."""
    files = {path.stem for path in folder.iterdir() if path.suffix.lower() in ('.jpg', '.jpeg', '.png')} if folder.is_dir() else set()
    if not pictures and not files:
        return
    names = [name for _, name in pictures]
    print(f"Картинок в тексте: {len(names)}, обложка: {'есть' if 'cover' in files else 'нет'}")
    for number, name in pictures:
        if name == 'cover':
            print(f'  строка {number}: обложку в тексте не ставят')
        elif name not in files:
            print(f'  строка {number}: нет файла images/{name}.jpg')
        elif names.count(name) > 1:
            print(f'  строка {number}: {name} стоит в тексте несколько раз')
    for name in sorted(files - set(names) - {'cover'}):
        print(f'  файл {name} нигде в тексте не стоит')
    print()


def report(name, items, show):
    print(f'\n{name}: {len(items)}')
    for number, text in items[:show]:
        print(f'  строка {number}: {text if len(text) < 160 else text[:157] + "…"}')
    if len(items) > show:
        print(f'  … и ещё {len(items) - show}, весь список: --show {len(items)}')


if __name__ == '__main__':
    main()
