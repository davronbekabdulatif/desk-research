"""Общие функции скриптов desk-research: источники, ссылки, нормализация.

Формат ссылок и пометок описан в `шаблоны/Соглашения о файлах.md`.
"""
import glob
import json
import os
import re
import unicodedata

REF_RE = re.compile(r"\b([PS]\d{2,4})\b(?:\s*стр\.?\s*(\d+))?")
# Рынок: код страны (целевой рынок или страна примера: [UZ], [TR], [ID]), "глобально" или перенос ориентира
MARKET = r"\[(?:[A-Z]{2}(?:,\s*[A-Z]{2})*|глобально|перенос:[^\]]*)\]"
MARK_RE = re.compile(r"\[(?:Д|К|Г|Р|не сверено)\b[^\]]*\]|" + MARKET)
VERIFY_RE = re.compile(r"\[(Д|К|Г|Р|не сверено)\b[^\]]*\]")
MARKET_RE = re.compile(MARKET)
PAGE_RE = re.compile(r"^=== (?:Страница|Слайд) (\d+) ===$", re.M)
NUM_RE = re.compile(r"(?<![\w.,])\d{1,3}(?:[   ]\d{3})+(?:[.,]\d+)?(?![\w])|(?<![\w.,])\d+(?:[.,]\d+)?(?![\w])")


def head_name(line):
    """Название раздела без решеток, нумерации и двоеточия в конце, строчными, ё как е."""
    h = line.strip().lstrip("#").strip()
    h = re.sub(r"^\d+(?:\.\d+)*[.)]?\s*", "", h)
    return h.lower().replace("ё", "е").rstrip(":").strip()


def head_is(name, keys):
    """Раздел называется одним из keys целиком; допустимо уточнение после двоеточия или в скобках.

    Сравнение по началу названия отключало проверку у "Источники роста", "Заказы и доставка",
    "Пробелы рынка" (аудит 15.12.2026, находка 4).
    """
    if isinstance(keys, str):
        keys = (keys,)
    name = head_name(name)
    for k in keys:
        k = k.lower().replace("ё", "е")
        if name == k or name.startswith((k + ":", k + " (", k + ", ")):
            return True
    return False


def norm_text(t):
    t = t.lower().replace("ё", "е").replace("­", "")
    t = re.sub(r"[«»“”„\"'’‘`]", " ", t)
    return t


def words(t):
    return re.sub(r"[^\w\s]", " ", norm_text(t)).split()


def canon_number(tok):
    """Число к единому виду: без пробелов разрядов, точка как десятичный знак, без хвостовых нулей."""
    t = re.sub(r"[   ]", "", tok).replace(",", ".")
    if "." in t:
        t = t.rstrip("0").rstrip(".")
    return t.lstrip("0") or "0"


WORD_NUMS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
             "ten": 10, "eleven": 11, "twelve": 12, "twice": 2, "double": 2, "doubled": 2, "triple": 3, "tripled": 3,
             "half": 50}
MULT = {"k": 1000, "тыс": 1000, "thousand": 1000, "m": 10 ** 6, "mn": 10 ** 6, "mln": 10 ** 6, "млн": 10 ** 6,
        "million": 10 ** 6, "bn": 10 ** 9, "b": 10 ** 9, "billion": 10 ** 9, "млрд": 10 ** 9}
MULT_RE = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s?(k|тыс|thousand|mn|mln|млн|million|bn|billion|млрд|m|b)(?![^\W\d_])", re.I)


UNIT_SPLIT_RE = re.compile(r"(?<=\d)(?=(?:l|ml|мл|л|g|г|kg|кг|mg|мг|k|m|b|bn|mn|mln|млн|млрд|тыс|x|х|pcs|шт|cm|см|km|км|"
                           r"tl|usd|eur|sum|сум)(?![^\W\d_]))", re.I)


def ascii_digits(text):
    """Цифры других письменностей (арабские, персидские, деванагари) в ASCII."""
    if text.isascii():
        return text
    out = []
    for ch in text:
        if not ch.isascii() and ch.isdigit():
            try:
                out.append(str(unicodedata.digit(ch)))
                continue
            except (TypeError, ValueError):
                pass
        out.append(ch)
    return "".join(out)


def number_groups(text, words=False):
    """Числа текста группами равнозначных записей: [{"45.6", "45600"}, {"1.5", "1500"}, {"2024"}].

    Число подтверждено, если в источнике найдена любая запись его группы. Единица, прилипшая к числу
    ("2.5L", "45.6K", "330ml"), отделяется; "1.500" (точка и ровно три цифры) это и 1.5, и 1500;
    "45.6K" и "45,6 тыс." это и 45.6, и 45600; английские разряды 1,234 дают и 1234. С words=True
    (текст источника) английские числительные one…twelve, "doubled", "twice" дают цифры:
    "nine months" в источнике подтверждает "9 месяцев".
    """
    text = ascii_digits(text)
    # даты (15.12.2026, 2026-12-15) не цифры факта: дата цены или поста проверяется по шапке, а не как число
    text = re.sub(r"\b\d{1,2}\.\d{1,2}\.\d{4}\b|\b\d{4}-\d{2}-\d{2}\b", " ", text)
    pairs = []  # (запись числа, запись с множителем) в порядке текста
    for m in MULT_RE.finditer(text):
        try:
            v = float(m.group(1).replace(",", ".")) * MULT[m.group(2).lower()]
            pairs.append((canon_number(m.group(1)), canon_number(f"{v:.6f}")))
        except ValueError:
            pass
    text = UNIT_SPLIT_RE.sub(" ", text)  # 2.5L -> 2.5 L; "4G", "5W30" остаются названиями
    groups = []
    for m in NUM_RE.finditer(text):
        tok = m.group(0)
        g = {canon_number(tok)}
        if re.fullmatch(r"\d{1,3}(?:,\d{3})+", tok):
            g.add(canon_number(tok.replace(",", "")))
        if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", tok):  # 1.500 TL: точка как разделитель тысяч
            g.add(canon_number(tok.replace(".", "")))
        groups.append(g)
    used = set()
    for base, val in pairs:  # множитель добавляется в группу своего числа
        k = next((i for i, g in enumerate(groups) if i not in used and base in g), None)
        if k is None:
            groups.append({val})
        else:
            groups[k].add(val)
            used.add(k)
    if words:
        for w in re.findall(r"[a-z]+", text.lower()):
            if w in WORD_NUMS:
                groups.append({str(WORD_NUMS[w])})
    return groups


def numbers_in(text, words=False):
    """Все записи всех чисел текста одним множеством (для текста источника)."""
    out = set()
    for g in number_groups(text, words):
        out |= g
    return out


class Sources:
    """Тексты источников исследования: P из Первоисточники/Конвертировано, S из Источники/."""

    def __init__(self, research_dir):
        self.dir = research_dir
        self.text = {}
        self.pics = {}  # номер P -> страницы, отрисованные картинкой (их чтец смотрел глазами)
        self.missing_counter = False
        conv = os.path.join(research_dir, "Первоисточники", "Конвертировано")
        counter = os.path.join(conv, "_счётчик.json")
        if os.path.exists(counter):
            data = json.load(open(counter, encoding="utf8"))
            for name, r in data.get("файлы", {}).items():
                pid, txt = r.get("id"), r.get("текст")
                if pid:
                    self.pics[pid] = {int(m.group(1)) for m in
                                      (re.search(r"(?:с\.|слайд) (\d+)", x) for x in r.get("картинки", [])) if m}
                if pid and txt:
                    p = os.path.join(conv, os.path.basename(txt))
                    if os.path.exists(p):
                        self.text[pid] = open(p, encoding="utf8", errors="replace").read()
        else:
            self.missing_counter = True
        for p in glob.glob(os.path.join(research_dir, "Источники", "S*.md")):
            m = re.match(r"(S\d{2,4})\b", os.path.basename(p))
            if m:
                self.text[m.group(1)] = open(p, encoding="utf8", errors="replace").read()

    def has(self, sid):
        return sid in self.text

    def is_picture(self, sid, page):
        """Страница первоисточника отрисована картинкой: цифра могла быть только на изображении."""
        return page is not None and int(page) in self.pics.get(sid, set())

    def page(self, sid, page):
        """Текст одной страницы первоисточника; если разметки страниц нет, весь текст."""
        t = self.text.get(sid, "")
        if page is None:
            return t
        marks = list(PAGE_RE.finditer(t))
        if not marks:
            return t
        for i, m in enumerate(marks):
            if int(m.group(1)) == int(page):
                end = marks[i + 1].start() if i + 1 < len(marks) else len(t)
                return t[m.end():end]
        return ""


CODE_SPAN_RE = re.compile(r"`[^`\n]*`")
BRACKET_RE = re.compile(r"\[[^\]\n]*\]")


def is_known(sid, known):
    return known.has(sid) if hasattr(known, "has") else sid in known


def refs(line, known=None):
    """Ссылки строки: список (id, страница или None).

    Надежная ссылка: номер внутри пометки [...], вид S123:45 или "S123 стр. 4". Номер вне пометки
    ("Samsung Galaxy S24", "BMW S1000") считается ссылкой, только если такой источник есть в known
    (Sources или множество номеров); без known берутся все номера. Текст в `обратных кавычках`
    (названия моделей, файлов, разделов) не читается (аудит 15.12.2026, находка 5).
    """
    text = CODE_SPAN_RE.sub(lambda m: " " * len(m.group(0)), line)
    marks = [m.span() for m in BRACKET_RE.finditer(text)]
    out = []
    for m in REF_RE.finditer(text):
        sid = m.group(1)
        strong = m.group(2) or text[m.end():m.end() + 1] == ":" or any(a <= m.start() < b for a, b in marks)
        if strong or known is None or is_known(sid, known):
            out.append((sid, m.group(2)))
    return out


FILE_EXT = r"(?:png|jpe?g|webp|gif|pdf|md|mp4)"
# имя файла с расширением: "01 ключевой визуал.png", `S112 страница.md`, снимок.jpg
FILE_RE = re.compile(r"`[^`\n]*\." + FILE_EXT + r"`|\"[^\"\n]*\." + FILE_EXT + r"\"|<[^<>\n]*\." + FILE_EXT + r">"
                     r"|(?<![\w/])\d{1,3}\s[^|\n,;()\"«»]*?\." + FILE_EXT + r"\b|[^\s|,;()\"«»<>]+\." + FILE_EXT + r"\b", re.I)
URL_RE = re.compile(r"(?:https?://|www\.)[^\s|)>\]]+", re.I)


def strip_addresses(text):
    """Текст без адресов (http, https, www), имен файлов с расширением и номеров строк страниц S123:45."""
    t = URL_RE.sub(" ", text)
    t = FILE_RE.sub(" ", t)
    return re.sub(r"\b[PS]\d{2,4}:\d+(?:[–-]\d+)?\b", " ", t)


def strip_marks(line):
    """Строка без пометок, ссылок, адресов, имен файлов и маркера списка: в остатке ищутся цифры факта."""
    t = strip_addresses(line)
    t = MARK_RE.sub(" ", t)
    t = REF_RE.sub(" ", t)
    t = re.sub(r"^\s*(?:[-*>]|\d+[.)])\s+", "", t)
    return t


# типы файлов без фактов итога (короткий список примеров с 15.12.2026 проверяется: цифры в ячейках со ссылкой на S); в сверке смысла цитируются и ошибочные утверждения, поэтому она тоже не проверяется
NO_FACTS = ("кандидаты", "сбор", "план", "реестр", "сверка смысла", "заказ")  # карточка заказа: слова стратега и брифа, а не источников


def file_kind(path):
    """Тип файла агента из первой строки `<!-- тип: … -->` или None."""
    with open(path, encoding="utf8") as fh:
        m = re.match(r"\s*<!--\s*тип:\s*([^>]+?)\s*-->", fh.read(300))
    return m.group(1).strip().lower() if m else None


def md_files(paths):
    out = []
    for p in paths:
        if os.path.isdir(p):
            out += sorted(glob.glob(os.path.join(p, "**", "*.md"), recursive=True))
        else:
            out.append(p)
    return out


def code_blocks_removed(text):
    return re.sub(r"```.*?```", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)


HEADER_RE = re.compile(r"\A---\n(.*?)\n---\n?", re.S)
EXCERPT_RE = re.compile(r"выдерж|выдач|agent_run|^web_search_exa|^websearch", re.I)


def read_header(text):
    """Шапка сохраненной страницы: словарь "поле: значение" и текст страницы без шапки."""
    m = HEADER_RE.match(text)
    if not m:
        return {}, text
    head = {}
    for line in m.group(1).splitlines():
        k, sep, v = line.partition(":")
        if sep:
            head[k.strip().lower()] = v.strip()
    return head, text[m.end():]


def is_excerpt(head):
    """Страницу не открывали: сохранена только выдержка поиска или ответ agent_run."""
    way = head.get("способ", "")
    return "страница открыта" not in way.lower() and bool(EXCERPT_RE.search(way))


def url_key(url):
    """Адрес к виду для сравнения: без протокола, www, якоря, меток рекламы и косой черты в конце."""
    from urllib.parse import parse_qsl, unquote, urlencode, urlsplit
    p = urlsplit(url.strip())
    host = re.sub(r"^www\.", "", (p.hostname or "").lower())
    query = sorted((k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
                   if not re.match(r"(utm_|fbclid|gclid|yclid|_openstat)", k.lower()))
    return host + unquote(p.path).rstrip("/") + ("?" + urlencode(query) if query else "")


def saved_pages(research_dir):
    """Номер S -> (путь, шапка, текст) всех сохраненных страниц."""
    out = {}
    for p in sorted(glob.glob(os.path.join(research_dir, "Источники", "S*.md"))):
        m = re.match(r"(S\d{2,4})\b", os.path.basename(p))
        if m:
            head, body = read_header(open(p, encoding="utf8", errors="replace").read())
            out[m.group(1)] = (p, head, body)
    return out
