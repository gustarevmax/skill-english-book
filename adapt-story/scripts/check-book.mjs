// Собрано из src/format/book.ts командой npm run build:skill. Руками не править.

// scripts/check-book.ts
import { readFileSync } from "node:fs";

// src/format/book.ts
var FORMAT = "read-english/1";
var LEVELS = ["A1", "A1.5", "A2", "B1", "B1.5", "B2", "C1"];
var FIELDS = ["format", "id", "title", "level", "author", "about"];
var REQUIRED = ["format", "id", "title", "level"];
var PACE = { A1: 90, "A1.5": 100, A2: 110, B1: 130, "B1.5": 145, B2: 160, C1: 190 };
var WORD = /[\p{L}\p{N}]+(?:['’\-][\p{L}\p{N}]+)*/gu;
var ARTICLES = /* @__PURE__ */ new Set(["a", "an", "the"]);
var PICTURE = /^!\[([^[\]]*)\]\[([^[\]]*)\]$/;
var PICTURE_DATA = /^\[([^[\]=]+)\]:\s*(.*)$/;
var FIXED = /\s*\((идиома|крылатое)(?:\s*:\s*([^()]*))?\)/;
var PICTURE_NAME = /^[a-z0-9]+(-[a-z0-9]+)*$/;
var COVER = "cover";
var MAX_PICTURE = 15e5;
var CYRILLIC = /\p{Script=Cyrillic}/u;
var wordsOf = (text) => text.match(WORD) ?? [];
function splitWords(text) {
  const result = [];
  let cursor = 0;
  for (const match of text.matchAll(WORD)) {
    result.push(text.slice(cursor, match.index), match[0]);
    cursor = match.index + match[0].length;
  }
  return [...result, text.slice(cursor)];
}
function chunkKey(chunk) {
  return (chunk.lemma ?? chunk.text).toLowerCase().replaceAll("’", "'");
}
var partText = (chapter, part) => typeof part === "string" ? part : typeof part === "number" ? chapter.chunks[part].text : part.article;
function sentenceText(chapter, index) {
  return (chapter.sentences[index]?.parts ?? []).map((part) => partText(chapter, part)).join("");
}
function pictureSize(base64) {
  const text = atob(base64.slice(0, 4e5));
  const byte = (at2) => text.charCodeAt(at2);
  const pair = (at2) => byte(at2) * 256 + byte(at2 + 1);
  if (text.startsWith("PNG\r\n\n")) return { width: pair(16) * 65536 + pair(18), height: pair(20) * 65536 + pair(22) };
  if (!text.startsWith("ÿØ")) return void 0;
  for (let at2 = 2; at2 + 9 < text.length && byte(at2) === 255; at2 += 2 + pair(at2 + 2)) {
    const kind = byte(at2 + 1);
    if (kind >= 192 && kind <= 207 && ![196, 200, 204].includes(kind)) return { width: pair(at2 + 7), height: pair(at2 + 5) };
  }
  return void 0;
}
function readPicture(value) {
  const [, kind, base64] = /^data:image\/(jpeg|png);base64,([A-Za-z0-9+/]+={0,2})$/.exec(value) ?? [];
  if (!kind || !base64 || base64.length % 4) return "нужны данные вида «data:image/jpeg;base64,…», JPEG или PNG";
  if (base64.length * 0.75 > MAX_PICTURE) return "картинка больше 1,5 МБ, уменьшите её";
  const size = pictureSize(base64);
  return size?.width && size.height ? { src: value, ...size } : "файл картинки повреждён";
}
function parseBook(source2) {
  const errors = [];
  const warnings = [];
  const lines = source2.replace(/^\uFEFF/, "").split(/\r\n|\r|\n/);
  const fields = /* @__PURE__ */ new Map();
  const chapters = [];
  const chapterLines = [];
  const pictures = /* @__PURE__ */ new Map();
  const placed = [];
  let chapter;
  let words = 0;
  let newParagraph = true;
  let pendingRu;
  const error = (line, message) => errors.push({ line, message });
  const warn = (line, message) => warnings.push({ line, message });
  const titlePair = (value, line, what) => {
    const parts = value.split("|").map((part) => part.trim());
    if (parts.length !== 2 || !parts[0] || !parts[1]) {
      error(line, `${what}: нужно «English title | Русское название»`);
    }
    return [parts[0] ?? "", parts[1] ?? ""];
  };
  const flushRu = () => {
    if (pendingRu) error(pendingRu.line, "После строки «RU:» должна сразу идти строка с английским предложением");
    pendingRu = void 0;
  };
  lines.forEach((raw, index) => {
    const line = index + 1;
    const text = raw.trim();
    if (!text) {
      flushRu();
      newParagraph = true;
      return;
    }
    if (text.startsWith("#")) {
      flushRu();
      const heading = /^#\s+(.+)$/.exec(text);
      if (!heading) return error(line, "Заголовок главы: «# English title | Русское название»");
      const [title2, titleRu2] = titlePair(heading[1], line, "Заголовок главы");
      chapter = { title: title2, titleRu: titleRu2, blocks: [], sentences: [], chunks: [], start: words, words: 0 };
      chapters.push(chapter);
      chapterLines.push(line);
      newParagraph = true;
      return;
    }
    const data = PICTURE_DATA.exec(text);
    if (data) {
      flushRu();
      const [, name, value] = data;
      if (!PICTURE_NAME.test(name)) return error(line, `Имя картинки «${name.slice(0, 40)}»: только строчные латинские буквы, цифры и дефис`);
      if (pictures.has(name)) return error(line, `Картинка «${name}» добавлена дважды`);
      const picture = readPicture(value);
      if (typeof picture === "string") error(line, `Картинка «${name}»: ${picture}`);
      pictures.set(name, { line, ...typeof picture === "string" ? {} : { picture } });
      return;
    }
    if (!chapter) {
      const field = /^([a-z]+)\s*:\s*(.*)$/.exec(text);
      if (!field) return error(line, "До первой главы допустимы только поля вида «id: my-book»");
      const [, name, value] = field;
      if (!FIELDS.includes(name)) return error(line, `Неизвестное поле «${name}». Есть только: ${FIELDS.join(", ")}`);
      if (fields.has(name)) return error(line, `Поле «${name}» указано дважды`);
      if (!value.trim()) return error(line, `Поле «${name}» пустое`);
      fields.set(name, { value: value.trim(), line });
      return;
    }
    if (text === "***") {
      flushRu();
      chapter.blocks.push({ type: "break" });
      newParagraph = true;
      return;
    }
    if (text.startsWith("![")) {
      flushRu();
      const [, alt, name] = PICTURE.exec(text) ?? [];
      if (!name) return error(line, "Картинка в тексте: отдельная строка вида «![Описание по-русски][img-01]»");
      const block2 = { type: "picture", name, alt: alt.trim(), picture: { src: "", width: 0, height: 0 } };
      if (!block2.alt) warn(line, `У картинки «${name}» нет описания`);
      chapter.blocks.push(block2);
      placed.push({ block: block2, line });
      newParagraph = true;
      return;
    }
    if (/^RU:/.test(text)) {
      flushRu();
      const ru2 = text.slice(3).trim();
      if (!CYRILLIC.test(ru2)) error(line, "В строке «RU:» нет русского текста");
      pendingRu = { text: ru2, line };
      return;
    }
    if (!pendingRu) {
      return error(line, "Перед английским предложением нужна строка «RU:» с его переводом");
    }
    const ru = pendingRu.text;
    pendingRu = void 0;
    if (newParagraph) {
      chapter.blocks.push({ type: "paragraph", sentences: [] });
      newParagraph = false;
    }
    const block = chapter.blocks.length - 1;
    const sentence = chapter.sentences.length;
    const first = chapter.chunks.length;
    const parts = [];
    let cursor = 0;
    const plain = (value) => {
      if (!value) return;
      if (/[[\]{}=|]/.test(value)) {
        error(line, `Незакрытая скобка или лишний знак рядом с «${value.trim().slice(0, 40)}»`);
        return;
      }
      for (const word of wordsOf(value)) {
        if (!ARTICLES.has(word.toLowerCase()) && /\p{L}/u.test(word)) {
          error(line, `Слово «${word}» стоит вне скобок и осталось без перевода`);
        }
        words++;
      }
      let text2 = "";
      splitWords(value.replace(/\s+/g, " ")).forEach((piece, i) => {
        if (i % 2 === 0 || !ARTICLES.has(piece.toLowerCase())) return text2 += piece;
        if (text2) parts.push(text2);
        text2 = "";
        parts.push({ article: piece, chunk: chapter.chunks.length });
      });
      if (text2) parts.push(text2);
    };
    for (const match of text.matchAll(/\[([^[\]]*)\]/g)) {
      plain(text.slice(cursor, match.index));
      cursor = match.index + match[0].length;
      const chunk = /^([^{}=|]+?)\s*(?:\{([^{}=|]+)\})?\s*=\s*([^{}=]+)$/.exec(match[1].trim());
      const [full = "", ...wordGlosses] = (chunk?.[3] ?? "").split("|").map((part) => part.trim());
      const fixed = FIXED.exec(full);
      const translation = full.replace(FIXED, "").trim();
      if (!chunk || !translation || wordGlosses.includes("")) {
        error(line, `Не разобрать «${match[0]}». Нужно [слово = перевод] или [слово {начальная форма} = перевод]`);
        continue;
      }
      const value = chunk[1].trim().replace(/\s+/g, " ");
      const lemma = chunk[2]?.trim();
      const count = wordsOf(value).length;
      if (!count) error(line, `В «${match[0]}» нет английского слова`);
      if (CYRILLIC.test(value) || lemma && CYRILLIC.test(lemma)) {
        error(line, `Русские буквы в английской части «${match[0]}»`);
      }
      if (/\p{L}/u.test(value) && !CYRILLIC.test(translation)) warn(line, `Перевод без русских букв: «${match[0]}»`);
      if (wordGlosses.length && wordGlosses.length !== count) {
        error(line, `В «${match[0]}» слов: ${count}, а переводов по словам: ${wordGlosses.length}`);
      }
      if (count > 1 && !wordGlosses.length) {
        warn(line, `Нет перевода по словам: «${match[0]}». Добавьте его после «|»`);
      }
      if (count > 5) warn(line, `Слишком длинный кусок (${count} слов): «${value}». Лучше разбить`);
      chapter.chunks.push({
        text: value,
        ru: translation,
        ...lemma && lemma !== value ? { lemma } : {},
        ...wordGlosses.length ? { parts: wordGlosses } : {},
        ...fixed ? { fixed: { winged: fixed[1] === "крылатое", ...fixed[2]?.trim() ? { origin: fixed[2].trim() } : {} } } : {},
        words: count,
        start: words,
        sentence,
        block
      });
      words += count;
      parts.push(chapter.chunks.length - 1);
    }
    plain(text.slice(cursor));
    if (chapter.chunks.length === first) {
      error(line, "В предложении нет ни одного слова в скобках");
      return;
    }
    for (const part of parts) {
      if (typeof part === "object") part.chunk = Math.min(part.chunk, chapter.chunks.length - 1);
    }
    const groups = /* @__PURE__ */ new Map();
    for (let i = first; i < chapter.chunks.length; i++) {
      const { lemma, words: count } = chapter.chunks[i];
      if (!lemma || count >= wordsOf(lemma).length) continue;
      groups.set(lemma, [...groups.get(lemma) ?? [], i]);
    }
    for (const group of groups.values()) {
      if (group.length < 2) continue;
      for (const i of group) {
        const chunk = chapter.chunks[i];
        chunk.linked = group.filter((other) => other !== i);
        if (!chunk.parts) {
          warn(line, `Часть выражения «${chunk.lemma}» без собственного перевода: «${chunk.text}». Добавьте его после «|»`);
        }
      }
    }
    chapter.sentences.push({ ru, parts });
    chapter.blocks[block].sentences.push(sentence);
  });
  flushRu();
  for (const name of REQUIRED) {
    if (!fields.has(name)) error(1, `В начале файла нет обязательного поля «${name}»`);
  }
  const format = fields.get("format");
  if (format && format.value !== FORMAT) error(format.line, `format должен быть «${FORMAT}»`);
  const id = fields.get("id");
  if (id && !/^[a-z0-9]+(-[a-z0-9]+)*$/.test(id.value)) {
    error(id.line, "id: только строчные латинские буквы, цифры и дефис, например last-train");
  }
  const level = fields.get("level");
  if (level && !LEVELS.includes(level.value)) error(level.line, `level: один из ${LEVELS.join(", ")}`);
  const title = fields.get("title");
  const [titleEn, titleRu] = title ? titlePair(title.value, title.line, "title") : ["", ""];
  for (const { block, line } of placed) {
    const found = pictures.get(block.name);
    if (!found) error(line, `В конце файла нет картинки «${block.name}»`);
    else if (found.picture) block.picture = found.picture;
  }
  for (const [name, { line }] of pictures) {
    if (name !== COVER && !placed.some(({ block }) => block.name === name)) warn(line, `Картинка «${name}» нигде в тексте не стоит`);
  }
  if (!chapters.length) error(lines.length, "В файле нет ни одной главы");
  chapters.forEach((item, i) => {
    item.words = (chapters[i + 1]?.start ?? words) - item.start;
    if (!item.chunks.length && !errors.length) error(chapterLines[i], `Глава «${item.title}» пустая`);
  });
  errors.sort((a, b) => a.line - b.line);
  if (errors.length) return { errors, warnings };
  const author = fields.get("author")?.value;
  const about = fields.get("about")?.value;
  const cover = pictures.get(COVER)?.picture;
  return {
    errors,
    warnings,
    book: {
      id: id.value,
      title: titleEn,
      titleRu,
      level: level.value,
      ...author ? { author } : {},
      ...about ? { about } : {},
      ...cover ? { cover } : {},
      chapters,
      words,
      minutes: Math.max(1, Math.round(words / PACE[level.value]))
    }
  };
}
function compareWithSource(book, source2) {
  const normal = (text) => wordsOf(text.replaceAll("’", "'")).map((word) => word.toLowerCase());
  const titles = new Set([book.title, ...book.chapters.map((c) => c.title)].map((t) => normal(t).join(" ")));
  const lines = source2.split(/\r\n|\r|\n/);
  const wanted = lines.flatMap((line) => PICTURE.exec(line.trim())?.[2] ?? []).join(", ");
  const got = book.chapters.flatMap((c) => c.blocks.flatMap((block) => block.type === "picture" ? block.name : [])).join(", ");
  if (wanted !== got) return `Картинки расставлены иначе.
  В исходнике: ${wanted || "нет"}
  В книге:     ${got || "нет"}`;
  const expected = lines.filter((line) => {
    const words = normal(line);
    const rest = words[0] === "chapter" || words[0] === "part" ? words.slice(2) : words;
    const isHeading = words !== rest && (!rest.length || titles.has(rest.join(" ")));
    return !/^\s*(#|!\[)/.test(line) && !isHeading && !titles.has(words.join(" "));
  }).flatMap(normal);
  const actual = book.chapters.flatMap((c) => c.sentences.flatMap((_, i) => normal(sentenceText(c, i))));
  const length = Math.max(expected.length, actual.length);
  for (let i = 0; i < length; i++) {
    if (expected[i] === actual[i]) continue;
    const around = (list) => list.slice(Math.max(0, i - 6), i + 6).join(" ") || "(конец текста)";
    return `Расхождение на слове ${i + 1}.
  В исходнике: … ${around(expected)} …
  В книге:     … ${around(actual)} …`;
  }
  return void 0;
}

// scripts/check-book.ts
var args = process.argv.slice(2);
var at = args.indexOf("--source");
var source = at >= 0 ? args.splice(at, 2)[1] : void 0;
if (!args.length || at >= 0 && (!source || args.length !== 1)) {
  console.error("Использование: node check-book.mjs книга.book.md [--source исходник.txt]");
  process.exit(2);
}
var failed = false;
for (const file of args) {
  const { book, errors, warnings } = parseBook(readFileSync(file, "utf8"));
  console.log(`
${file}`);
  for (const { line, message } of errors.slice(0, 50)) console.log(`  ОШИБКА, строка ${line}: ${message}`);
  if (errors.length > 50) console.log(`  … и ещё ошибок: ${errors.length - 50}`);
  for (const { line, message } of warnings.slice(0, 30)) console.log(`  Внимание, строка ${line}: ${message}`);
  if (warnings.length > 30) console.log(`  … и ещё замечаний: ${warnings.length - 30}`);
  if (!book) {
    failed = true;
    continue;
  }
  const difference = source && compareWithSource(book, readFileSync(source, "utf8"));
  if (difference) {
    console.log(`  ОШИБКА, текст не совпадает с исходником. ${difference}`);
    failed = true;
    continue;
  }
  const unique = new Set(book.chapters.flatMap((c) => c.chunks.map(chunkKey))).size;
  const pictures = book.chapters.flatMap((c) => c.blocks).filter((block) => block.type === "picture").length;
  console.log(
    `  Готово: «${book.title}», ${book.level}, глав: ${book.chapters.length}, слов: ${book.words}, разных слов и фраз: ${unique}, чтения примерно ${book.minutes} мин, обложка: ${book.cover ? "есть" : "нет"}, картинок в тексте: ${pictures}${source ? ", с исходником совпадает" : ""}`
  );
}
process.exit(failed ? 1 : 0);
