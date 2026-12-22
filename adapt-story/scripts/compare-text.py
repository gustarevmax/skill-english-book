"""Считает то, что видно только в числах: насколько длинные предложения в тексте и не пропало ли что-то при адаптации.

python3 compare-text.py source.txt [adapted.txt] [--level B1] [--show 12]

С одним файлом помогает оценить уровень книги. С двумя сверяет адаптацию с оригиналом: главы, сцены, картинки, объём.
Смысла скрипт не понимает: слова, грамматику и сюжет проверяешь ты.
"""
import argparse
import re
import sys
from pathlib import Path

# Самое длинное предложение, которое ещё годится для уровня. Те же числа — в references/levels.md.
LIMIT = {'A1': 10, 'A1.5': 12, 'A2': 14, 'B1': 20, 'B1.5': 25, 'B2': 30}
LEVELS = [*LIMIT, 'C1']
WORD = re.compile(r"[^\W_]+(?:['’\-][^\W_]+)*")
QUOTES = '"“”‘’\''
ENDING = re.compile(r'(?<=[.!?…])[' + QUOTES + r')]*\s+(?=[' + QUOTES + r'(—–-]*\s*[A-Z\d])')
TITLES = re.compile(r'\b(?:Mr|Mrs|Ms|Dr|St|Prof|Jr|Sr|No)\.$')
PICTURE = re.compile(r'^!\[[^\]]*\]\[([^\]]+)\]$')
SCENE = re.compile(r'^(?:\*\s*){3}$')


def count(text):
    return len(WORD.findall(text))


def sentences(paragraph):
    start = 0
    for match in ENDING.finditer(paragraph):
        if TITLES.search(paragraph[start:match.start()]):
            continue
        yield paragraph[start:match.end()].strip()
        start = match.end()
    if paragraph[start:].strip():
        yield paragraph[start:].strip()


def read(path):
    """Главы: название, предложения с номером строки, сколько сцен, имена картинок."""
    try:
        lines = Path(path).read_text(encoding='utf-8-sig').splitlines()
    except (OSError, UnicodeDecodeError) as error:
        sys.exit(f'Не удалось прочитать файл: {error}')
    chapters = [{'title': '(до первой главы)', 'sentences': [], 'scenes': 1, 'pictures': []}]
    block, start = [], 0

    def close():
        if block:
            chapters[-1]['sentences'] += [(start, item) for item in sentences(' '.join(block))]
            block.clear()

    for number, line in enumerate(lines, 1):
        line = line.strip()
        picture = PICTURE.match(line)
        if not line or line.startswith('#') or picture or SCENE.match(line):
            close()
            if line.startswith('#'):
                chapters.append({'title': line.lstrip('# '), 'sentences': [], 'scenes': 1, 'pictures': []})
            elif picture:
                chapters[-1]['pictures'].append(picture[1])
            elif line:
                chapters[-1]['scenes'] += 1
            continue
        if not block:
            start = number
        block.append(line)
    close()
    # До первой главы обычно только название книги: оно не глава.
    if len(chapters) > 1 and sum(count(item) for _, item in chapters[0]['sentences']) < 30:
        chapters[1]['pictures'] = chapters[0]['pictures'] + chapters[1]['pictures']
        chapters.pop(0)
    if not any(chapter['sentences'] for chapter in chapters):
        sys.exit(f'В файле нет текста: {path}')
    return chapters


def lengths(chapters):
    return sorted(count(item) for chapter in chapters for _, item in chapter['sentences'])


def describe(name, chapters):
    sizes = lengths(chapters)
    tenth = sizes[min(len(sizes) - 1, int(len(sizes) * 0.9))]
    print(f'{name}: слов {sum(sizes)}, глав {len(chapters)}, предложений {len(sizes)}')
    print(f'  в предложении в среднем {sum(sizes) / len(sizes):.1f} слова, каждое десятое длиннее {tenth - 1 if tenth else 0}, самое длинное {sizes[-1]}')


def main():
    parser = argparse.ArgumentParser(description='Длина предложений и сверка адаптации с оригиналом')
    parser.add_argument('source')
    parser.add_argument('adapted', nargs='?')
    parser.add_argument('--level', choices=LEVELS, help='уровень, под который адаптирован текст')
    parser.add_argument('--show', type=int, default=12, help='сколько примеров показывать')
    args = parser.parse_args()

    source = read(args.source)
    describe('Оригинал', source)
    text, problems = source, []

    if args.adapted:
        text = read(args.adapted)
        describe('Адаптация', text)
        if len(source) != len(text):
            problems.append(f'Глав было {len(source)}, стало {len(text)}')
        else:
            print('\nСлов по главам: было, стало')
            for i, (old, new) in enumerate(zip(source, text), 1):
                before, after = (sum(count(item) for _, item in chapter['sentences']) for chapter in (old, new))
                share = round(after / before * 100) if before else 100
                print(f'  {i:>3}. {before:>6} → {after:<6} {share}%')
                if share < 75:
                    problems.append(f'Глава {i}: осталось {share}% слов. Похоже на пересказ, проверь, что все сцены на месте')
                if share > 140:
                    problems.append(f'Глава {i}: стало {share}% слов. Нет ли лишних пояснений')
                if old['scenes'] != new['scenes']:
                    problems.append(f"Глава {i}: частей между *** было {old['scenes']}, стало {new['scenes']}")
        pictures = [[name for chapter in chapters for name in chapter['pictures']] for chapters in (source, text)]
        if pictures[0] != pictures[1]:
            problems.append(f"Картинки не совпали: было {', '.join(pictures[0]) or 'нет'}; стало {', '.join(pictures[1]) or 'нет'}")

    limit = LIMIT.get(args.level)
    if limit:
        long = [(line, item) for chapter in text for line, item in chapter['sentences'] if count(item) > limit]
        print(f'\nДлиннее {limit} слов (предел для {args.level}): {len(long)}')
        for line, item in long[:args.show]:
            print(f"  абзац со строки {line}, {count(item)} слов: {item if len(item) < 160 else item[:157] + '…'}")
        if len(long) > args.show:
            print(f'  … и ещё {len(long) - args.show}, весь список: --show {len(long)}')

    if args.adapted:
        print('\nСтроение совпало' if not problems else '\nПроверь:')
        for item in problems:
            print(f'  {item}')
    sys.exit(1 if problems else 0)


main()
