"""Дашборд примеров одним HTML-файлом: только перенос из сверенных md-файлов.

Правило: в дашборде нет ни одного слова, которого нет в сверенных файлах. Скрипт ничего
не пишет сам, он переносит:
- из `<I>/Ответ стратегу.md`: заголовок H1 (без "Ответ стратегу: "), разделы "## Ответ"
  и "## Что взять" с подразделами `###`; если раздела нет, он пропускается;
- из разборов, на которые ссылается первая таблица раздела "## Примеры" ответа (ссылка
  `[Название](<Примеры/<имя>.md>)`; без ссылки имя файла разбора ищется только в первой ячейке, с предупреждением),
  в порядке таблицы; строка без разбора это проблема; разборы из запаса, не вошедшие в ответ, не берутся.
  Без раздела "Примеры" дашборд не собирается: у карточки конкурента раздела "Для дашборда" нет. Из каждого разбора берется "## Для дашборда" из трех таблиц (договор с шаблоном разбора):
  "| Поле | Текст |" (поля карточки в порядке файла), "| Что | Адрес | Превью | Проверено | Показ |"
  (ролики и ссылки, адресов через " , " может быть несколько, превью это имя файла из папки
  визуалов или "нет") и "| Файл | Подпись | Показ |" (файлы в `<I>/Визуалы/<имя разбора без .md>/`).
  "Показ": "для показа", "с оговоркой: <текст>" (идет с текстом оговорки), "не показывать"
  и "не проверено" (в дашборд не идут).

Пометки источников ([Д, S112], [TR], номера S и S112:12) убираются, пометка [Г] становится видимой
меткой "гипотеза", [К] меткой "высказывание" (отзыв, слова компании, наблюдение, а не замер); пометка
[не сверено] в разделе "Для дашборда" это проблема. Кроме "Ответ" и "Что взять" переносится раздел
"## Что может это изменить". Легенда берет из карточки заказа первое предложение "Что считать результатом"
и строку "KPI клиента", если они не пустые ("нет…", "не нужно"); видимый текст дашборда проверяется
по `Рабочие файлы/Запретные слова.md`. Картинки встраиваются base64: локальные сжимаются
`sips -s format jpeg -s formatOptions 70 -Z 1000` во временную папку (нет sips, встраиваются
как есть); превью YouTube скачивается по id ролика с i.ytimg.com (таймаут 15 с), с --no-network
или при ошибке пропускается с предупреждением. Других сетевых запросов нет. Внешних шрифтов,
библиотек и ссылок на локальные файлы в выходе нет.

Использование:
  python3 build_dashboard.py "<папка 2. Исследование>" [--out "<папка>/Дашборд.html"] [--no-network] [--title "..."]
Визуал это только имя файла из `<I>/Визуалы/<имя разбора>/` с расширением картинки и заголовком PNG, JPEG,
GIF или WEBP; путь с папками, другой файл или файл не картинка не встраиваются.
Код выхода 1 и список проблем, если строка таблицы "Примеры" не ссылается на разбор, у разбора
нет раздела "Для дашборда" или таблицы полей, файл визуала не найден или не картинка, в HTML остался src=
не на data:, ссылка не на веб-страницу, пометка "[Д", номер S или запретное слово. При проблемах файл
пишется рядом с пометкой ", не готов" (`Дашборд, не готов.html`), прежний `Дашборд.html` не трогается.
"""
import argparse
import base64
import datetime
import glob
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dr_common import MARK_RE, VERIFY_RE  # noqa: E402

MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}
YT_RE = re.compile(r"(?:youtube\.com/(?:watch\?(?:[^#\s]*&)?v=|shorts/|embed/)|youtu\.be/)([\w-]{11})")
LINK_RE = re.compile(r"\[([^\]\n]+)\]\((<[^>\n]+>|[^)\s]+)\)")
URL_RE = re.compile(r"https?://[^\s<>|\"')\]]+")
REFS_RE = re.compile(r"\b[PS]\d{2,4}(?::\d+(?:[–-]\d+)?)?(?:\s*[–-]\s*[PS]?\d{2,4})?(?:\s*стр\.?\s*\d+)?\b")
TIMECODE_RE = re.compile(r"\[\d{2} \d{1,2}:\d{2}:\d{2}\]|\[[A-Z]{2,3} §\d+\]")
HYP = ""
TALK = ""  # [К]: высказывание (отзыв, слова компании, наблюдение), а не замер; в дашборде видимой меткой (аудит 15.12.2026, находка 16)
SEP_RE = re.compile(r"\|?[\s:|-]+\|?")
VERDICTS = (("не проходит", "v-no"), ("проходит", "v-ok"), ("формально", "v-mid"), ("по нижней границе", "v-mid"))
CARD_HEAD = ("название", "страна и год", "категория", "вердикт")


def nfc(s):
    return unicodedata.normalize("NFC", s)


def norm(s):
    return nfc(s).lower().replace("ё", "е").strip()


# ---------- разбор md ----------

def sections(text, level=2):
    """Заголовок раздела (нормализованный, без нумерации) -> тело до следующего заголовка того же уровня."""
    out, cur, mark = {}, None, "#" * level + " "
    for line in text.splitlines():
        if line.startswith(mark):
            cur = re.sub(r"^\d+(?:\.\d+)*[.)]?\s*", "", norm(line[len(mark):]))
            out.setdefault(cur, [])
        elif cur is not None:
            if re.match(r"^#{1,%d} " % (level - 1), line):
                cur = None
                continue
            out[cur].append(line)
    return {k: "\n".join(v) for k, v in out.items()}


def find(secs, name, exact=False):
    """Раздел с этим названием: exact только точное имя, иначе допустимо уточнение после двоеточия или в скобках."""
    for h, body in secs.items():
        if (h == name) if exact else (h == name or h.startswith((name + ":", name + " (", name + ", "))):
            return body
    return None


def split_cells(s):
    return [c.strip() for c in re.split(r"(?<!\\)\|", re.sub(r"^\||\|$", "", s.strip()))]


def tables(body):
    """[(заголовки в нижнем регистре, [строки ячеек])] всех таблиц текста."""
    out, cur, lines = [], None, body.splitlines()
    for i, line in enumerate(lines):
        s = line.strip()
        if not s.startswith("|"):
            cur = None
            continue
        if cur is None:
            nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
            if SEP_RE.fullmatch(nxt) and "-" in nxt:
                cur = ([norm(c) for c in split_cells(s)], [])
                out.append(cur)
            continue
        if SEP_RE.fullmatch(s) and "-" in s:
            continue
        cells = split_cells(s)
        if any(cells):
            cur[1].append(cells + [""] * (len(cur[0]) - len(cells)))
    return out


# ---------- текст ----------

KNOWN = None  # номера сохраненных страниц и первоисточников исследования; заполняет main()


def is_ref(token):
    """Номер источника, а не название модели ("Galaxy S24"): без списка номеров считается ссылкой любой."""
    sid = re.match(r"[PS]\d{2,4}", token).group(0)
    return KNOWN is None or sid in KNOWN or sid.startswith("P")


def clean(text):
    """Без служебных пометок и номеров источников; [Г] -> метка гипотезы."""
    t = VERIFY_RE.sub(lambda m: f" {HYP} " if m.group(1) == "Г" else (f" {TALK} " if m.group(1) == "К" else " "), text)
    t = MARK_RE.sub(" ", t)
    t = TIMECODE_RE.sub(" ", t)
    t = REFS_RE.sub(lambda m: " " if is_ref(m.group(0)) else m.group(0), t)
    t = re.sub(r"\(\s*[,;:\s]*\)", " ", t)  # скобки, в которых были только номера
    t = re.sub(r"[ \t]{2,}", " ", t)
    t = re.sub(r"\s+([.,;:!?)])", r"\1", t)
    t = re.sub(r"\(\s+", "(", t)
    t = re.sub(r"([,;:])(?:\s*[,;:])+", r"\1", t)
    t = re.sub(rf"\s*{HYP}(?:\s*{HYP})*\s*", f" {HYP} ", t)
    t = re.sub(rf"{HYP} ([.,;:!?)])", rf"{HYP}\1", t)
    t = re.sub(rf"\s*{TALK}(?:\s*{TALK})*\s*", f" {TALK} ", t)
    t = re.sub(rf"{TALK} ([.,;:!?)])", rf"{TALK}\1", t)
    return t.strip(" ,;")


def short_url(url):
    m = re.match(r"https?://(?:www\.)?([^/?#]+)", url)
    return m.group(1) if m else url


def a_tag(url, label):
    return f'<a href="{html.escape(url, quote=True)}" target="_blank" rel="noopener">{label}</a>'


def inline(text):
    """Строка md в HTML: ссылки на веб (локальные ссылки становятся текстом), **жирный**, `код`, метка гипотезы."""
    keep = []

    def hold(s):
        keep.append(s)
        return f"{len(keep) - 1}"

    def link(m):
        label, target = m.group(1), m.group(2).strip("<>")
        lab = html.escape(clean(label))
        return hold(a_tag(target, lab) if re.match(r"https?://", target) else lab)

    t = LINK_RE.sub(link, text)
    t = URL_RE.sub(lambda m: hold(a_tag(m.group(0).rstrip(".,;:"), html.escape(short_url(m.group(0))))) +
                   m.group(0)[len(m.group(0).rstrip(".,;:")):], t)
    t = html.escape(clean(t), quote=False)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)([^*]+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", t)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = t.replace(HYP, '<span class="hyp">гипотеза</span>')
    t = t.replace(TALK, '<span class="hyp talk">высказывание</span>')
    for _ in range(2):
        t = re.sub(r"(\d+)", lambda m: keep[int(m.group(1))], t)
    return t


def md_blocks(text):
    """Простая разметка md: абзацы, ###, списки, таблицы, цитаты."""
    out, para, lines, i = [], [], text.splitlines(), 0

    def flush():
        if para:
            out.append("<p>" + inline(" ".join(para)) + "</p>")
            para.clear()

    while i < len(lines):
        raw = lines[i]
        s = raw.strip()
        if not s or s.startswith("<!--"):
            flush()
            i += 1
            continue
        m = re.match(r"^(#{3,6})\s+(.*)", s)
        if m:
            flush()
            lvl = min(len(m.group(1)), 4)
            out.append(f"<h{lvl}>{inline(m.group(2))}</h{lvl}>")
            i += 1
            continue
        if s.startswith("|"):
            flush()
            block = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                block.append(lines[i].strip())
                i += 1
            rows = [split_cells(b) for b in block if not (SEP_RE.fullmatch(b) and "-" in b)]
            has_head = len(block) > 1 and SEP_RE.fullmatch(block[1]) and "-" in block[1]
            h = ["<div class=\"tbl\"><table>"]
            for k, r in enumerate(rows):
                tag = "th" if has_head and k == 0 else "td"
                h.append("<tr>" + "".join(f"<{tag}>{inline(c)}</{tag}>" for c in r) + "</tr>")
            out.append("".join(h) + "</table></div>")
            continue
        if re.match(r"^(?:[-*]|\d+[.)])\s+", s):
            flush()
            ordered = bool(re.match(r"^\d", s))
            items = []
            while i < len(lines):
                r = lines[i]
                rs = r.strip()
                mm = re.match(r"^(\s*)(?:[-*]|\d+[.)])\s+(.*)", r)
                if mm:
                    items.append([len(mm.group(1).expandtabs(4)) >= 2, mm.group(2)])
                elif rs and items and (r.startswith((" ", "\t")) or not re.match(r"^(?:#|\||>)", rs)):
                    items[-1][1] += " " + rs
                else:
                    break
                i += 1
            tag = "ol" if ordered else "ul"
            sub_cls = ' class="sub"'
            out.append(f"<{tag}>" + "".join(f"<li{sub_cls if sub else ''}>{inline(t)}</li>" for sub, t in items)
                       + f"</{tag}>")
            continue
        if s.startswith(">"):
            flush()
            q = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                q.append(lines[i].strip().lstrip("> "))
                i += 1
            out.append("<blockquote>" + inline(" ".join(q)) + "</blockquote>")
            continue
        para.append(s)
        i += 1
    flush()
    return "\n".join(out)


# ---------- картинки ----------

class Images:
    def __init__(self, network):
        self.network = network
        self._td = tempfile.TemporaryDirectory(prefix="dashboard-")  # сжатые копии, исчезают после сборки
        self.tmp = self._td.name
        self.sips = shutil.which("sips")
        self.cache, self.count, self.warn = {}, 0, []

    def local(self, path):
        if path in self.cache:
            self.count += 1
            return self.cache[path]
        ext = os.path.splitext(path)[1].lower()
        data, mime = None, MIME.get(ext)
        head = open(path, "rb").read(16)
        if mime is None or not is_picture_bytes(head):
            return None  # не картинка: в файл для передачи не встраивается (аудит 15.12.2026, находка 1)
        if self.sips:
            dst = os.path.join(self.tmp, f"{len(self.cache):03d}.jpg")
            r = subprocess.run([self.sips, "-s", "format", "jpeg", "-s", "formatOptions", "70", "-Z", "1000", path,
                                "--out", dst], capture_output=True)
            if r.returncode == 0 and os.path.exists(dst):
                data, mime = open(dst, "rb").read(), "image/jpeg"
            else:
                self.warn.append(f"sips не сжал {os.path.basename(path)}, встроен как есть (заголовок файла картинки проверен)")
        if data is None:
            data = open(path, "rb").read()
        uri = f"data:{mime};base64," + base64.b64encode(data).decode()
        self.cache[path] = uri
        self.count += 1
        return uri

    def youtube(self, vid, where):
        key = "yt:" + vid
        if key in self.cache:
            return self.cache[key]
        if not self.network:
            self.cache[key] = None
            self.warn.append(f"{where}: превью YouTube {vid} не скачано (--no-network)")
            return None
        try:
            req = urllib.request.Request(f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg", headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=15) as r:
                data = r.read()
            if len(data) < 1000 or not data.startswith(b"\xff\xd8"):
                raise ValueError("ответ не похож на картинку")
        except Exception as e:  # сеть или ролик удален: превью не обязательно
            self.cache[key] = None
            self.warn.append(f"{where}: превью YouTube {vid} не скачано ({e})")
            return None
        uri = "data:image/jpeg;base64," + base64.b64encode(data).decode()
        self.cache[key] = uri
        self.count += 1
        return uri


# ---------- карточки ----------

def show_state(value):
    """("показ" | "оговорка" | "скрыть" | "неизвестно", текст оговорки)."""
    v = norm(value)
    if v.startswith("для показа"):
        return "показ", ""
    if v.startswith("с оговоркой"):
        return "оговорка", re.sub(r"^с оговоркой\s*:?\s*", "", value.strip(), flags=re.I)
    if v.startswith(("не показывать", "не проверено")):
        return "скрыть", ""
    return "неизвестно", ""


def is_picture_bytes(head):
    """Начало файла PNG, JPEG, GIF или WEBP."""
    return (head.startswith(b"\x89PNG\r\n\x1a\n") or head.startswith(b"\xff\xd8\xff") or head[:6] in (b"GIF87a", b"GIF89a")
            or (head[:4] == b"RIFF" and head[8:12] == b"WEBP"))


def is_image_name(s):
    return bool(re.search(r"\.(?:png|jpe?g|webp|gif)\s*$", s, re.I)) and not re.match(r"https?://", s.strip())


def card(path, I, imgs, problems, warn):
    name = os.path.basename(path)
    stem = name[:-3]
    raw = open(path, encoding="utf8").read()
    body = find(sections(raw), "для дашборда")
    if body is None:
        problems.append(f"{name}: нет раздела \"## Для дашборда\"")
        return None
    if re.search(r"\[не сверено", "\n".join(body) if isinstance(body, list) else body):
        problems.append(f"{name}: в разделе \"Для дашборда\" есть пометка [не сверено]: непроверенное в карточке выглядело бы фактом")
    tbs = tables(body)
    by = {}
    for head, rows in tbs:
        by.setdefault(head[0] if head else "", (head, rows))
    missing = []
    if "поле" not in by:
        missing.append("таблицы полей \"| Поле | Текст |\"")
    if "что" not in by:
        warn.append(f"{name}: в разделе \"Для дашборда\" нет таблицы роликов и ссылок \"| Что | Адрес | Превью | Проверено | Показ |\"")
    if "файл" not in by:
        hint = " (визуалы записаны блоком кода, а не таблицей)" if "```" in body else ""
        warn.append(f"{name}: в разделе \"Для дашборда\" нет таблицы визуалов \"| Файл | Подпись | Показ |\"{hint}")
    for head, _ in tbs:
        if head and head[0] not in ("поле", "что", "файл"):
            warn.append(f"{name}: таблица с первым столбцом \"{head[0]}\" не по договору, пропущена")
    if missing:
        problems.append(f"{name}: в разделе \"Для дашборда\" нет " + ", ".join(missing))
        return None
    fields = [(norm(r[0]), r[0].strip(), r[1] if len(r) > 1 else "") for r in by["поле"][1] if r[0].strip()]
    got = dict((k, v) for k, _, v in fields)
    if not got.get("название"):
        problems.append(f"{name}: в таблице полей нет строки \"Название\"")
        return None
    vis_dir = os.path.join(I, "Визуалы", stem)

    def visual(file, where):
        f = file.strip()
        # только имя файла из папки визуалов разбора: строка таблицы пишется агентом по чужим страницам,
        # путь с папками или "../" вынес бы в файл для передачи любой файл диска (аудит 15.12.2026, находка 1)
        if not f or os.path.basename(f) != f or "/" in f or "\\" in f or f in (".", "..") or os.path.isabs(f):
            problems.append(f"{name}: {where}: \"{f}\" не имя файла из папки \"Визуалы/{stem}/\", не встраивается")
            return None
        if os.path.splitext(f)[1].lower() not in MIME:
            problems.append(f"{name}: {where}: \"{f}\" не картинка (нужно {', '.join(sorted(MIME))}), не встраивается")
            return None
        p = os.path.join(vis_dir, f)
        if not os.path.isfile(p):
            p2 = os.path.join(vis_dir, nfc(file.strip()))
            alt = [x for x in glob.glob(os.path.join(vis_dir, "*")) if nfc(os.path.basename(x)) == nfc(file.strip())]
            p = p2 if os.path.isfile(p2) else (alt[0] if alt else None)
        if not p:
            problems.append(f"{name}: {where}: нет файла \"Визуалы/{stem}/{file.strip()}\"")
            return None
        root = os.path.realpath(vis_dir)
        if os.path.commonpath([root, os.path.realpath(p)]) != root:
            problems.append(f"{name}: {where}: \"{f}\" ведет за пределы папки \"Визуалы/{stem}/\", не встраивается")
            return None
        uri = imgs.local(p)
        if uri is None:
            problems.append(f"{name}: {where}: \"{f}\" не открывается как картинка, не встраивается")
        return uri

    head, _, who = got["название"].partition(" (")
    who = who[:-1] if who.endswith(")") else who
    h = [f'<section class="card" id="{html.escape(stem)}">', "<header>", f"<h2>{inline(head)}</h2>"]
    if who:
        h.append(f'<div class="who">{inline(who)}</div>')
    meta = [inline(got[k]) for k in ("страна и год", "категория") if got.get(k)]
    if meta:
        h.append('<div class="meta">' + ' <span class="dot">·</span> '.join(meta) + "</div>")
    if got.get("вердикт"):
        v = clean(got["вердикт"])
        cls, key = "v-other", ""
        for word, c in VERDICTS:
            if norm(v).startswith(word):
                cls, key = c, v[:len(word)]
                break
        rest = v[len(key):].lstrip(" ,;:.") if key else v
        h.append(f'<div class="verdict"><span class="badge {cls}">{html.escape(key or "вердикт")}</span>'
                 + (f' <span class="vnote">{inline(rest)}</span>' if rest else "") + "</div>")
    h.append("</header>")
    rows = [(label, v) for k, label, v in fields if k not in CARD_HEAD and v.strip()]
    if rows:
        h.append('<dl class="fields">' + "".join(
            f'<div class="f f-{html.escape(norm(label).replace(" ", "-"))}"><dt>{html.escape(label)}</dt><dd>{inline(v)}</dd></div>'
            for label, v in rows) + "</dl>")
    # визуалы
    figs = []
    if "файл" in by:
        head, vrows = by["файл"]
        col = {c: i for i, c in enumerate(head)}
        for r in vrows:
            file = r[0]
            state, note = show_state(r[col["показ"]] if "показ" in col else "")
            if state == "неизвестно":
                warn.append(f"{name}: визуал \"{file}\": значение \"Показ\" не по договору, не показан")
                continue
            if state == "скрыть" or not file.strip():
                continue
            uri = visual(file, "визуал")
            if not uri:
                continue
            cap = inline(r[col["подпись"]]) if "подпись" in col else ""
            figs.append(f'<figure><img src="{uri}" alt="" loading="lazy"><figcaption>{cap}'
                        + (f'<span class="caveat">{inline(note)}</span>' if note else "") + "</figcaption></figure>")
    if figs:
        h.append('<div class="gallery">' + "".join(figs) + "</div>")
    # ролики и ссылки
    items = []
    if "что" in by:
        head, lrows = by["что"]
        col = {c: i for i, c in enumerate(head)}

        def get(r, c):
            return r[col[c]] if c in col and col[c] < len(r) else ""
        for r in lrows:
            state, note = show_state(get(r, "показ"))
            what = r[0]
            if state == "неизвестно":
                warn.append(f"{name}: ссылка \"{what[:50]}\": значение \"Показ\" не по договору, не показана")
                continue
            if state == "скрыть":
                continue
            urls = [u.strip() for u in re.split(r"\s+,\s*|\s*,\s+", get(r, "адрес")) if re.match(r"https?://", u.strip())]
            prev, thumb = get(r, "превью").strip(), None
            if is_image_name(prev):
                thumb = visual(prev, f"превью \"{what[:40]}\"")
            else:
                vid = next((m.group(1) for u in urls for m in [YT_RE.search(u)] if m), None)
                if vid:
                    thumb = imgs.youtube(vid, name)
            links = " ".join(a_tag(u, html.escape(short_url(u))) for u in urls)
            pic = ""
            if thumb:
                pic = (a_tag(urls[0], f'<img src="{thumb}" alt="">') if urls else f'<img src="{thumb}" alt="">')
                pic = pic.replace("<a ", '<a class="thumb" ', 1) if urls else f'<span class="thumb">{pic}</span>'
            items.append(f'<li>{pic}<div class="ltext"><div class="lwhat">{inline(what)}</div>'
                         + (f'<div class="lurls">{links}</div>' if links else "")
                         + (f'<div class="caveat">{inline(note)}</div>' if note else "") + "</div></li>")
    if items:
        h.append('<h3 class="lh">Ролики и материалы</h3><ul class="links">' + "".join(items) + "</ul>")
    h.append("</section>")
    return "\n".join(h), clean(got["название"].partition(" (")[0])


CSS = """
:root{--ink:#1d1d1f;--mute:#6e6e73;--line:#e3e3e8;--bg:#f6f6f8;--card:#fff;--acc:#0b57d0;--ok:#1e7f43;--mid:#a15c00;--no:#b3261e}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif}
.wrap{max-width:1180px;margin:0 auto;padding:32px 24px 48px}
h1{font-size:28px;line-height:1.25;margin:0 0 6px}
.sub{color:var(--mute);margin:0 0 20px}
nav.toc{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 28px}
nav.toc a{background:var(--card);border:1px solid var(--line);border-radius:999px;padding:4px 12px;color:var(--ink);text-decoration:none;font-size:13px}
nav.toc a:hover{border-color:var(--acc)}
.block{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:22px 26px;margin:0 0 22px}
.block>h2{margin:0 0 10px;font-size:20px}
h3{font-size:17px;margin:18px 0 6px}h4{font-size:15px;margin:14px 0 4px}
p{margin:0 0 10px}ul,ol{margin:0 0 10px;padding-left:22px}li{margin:0 0 4px}li.sub{margin-left:20px;list-style:circle}
blockquote{margin:0 0 10px;padding:6px 14px;border-left:3px solid var(--line);color:var(--mute)}
.tbl{overflow-x:auto;margin:0 0 12px}
table{border-collapse:collapse;width:100%;font-size:13.5px}
th,td{border:1px solid var(--line);padding:6px 8px;vertical-align:top;text-align:left}
th{background:#f0f0f4}
a{color:var(--acc)}
code{background:#f0f0f4;border-radius:4px;padding:0 4px;font-size:90%}
.talk{background:#eef3fd;color:#1f4a99;border-color:#b9cdf3}
.hyp{display:inline-block;font-size:11px;line-height:1.5;padding:0 6px;border-radius:999px;background:#fff4d6;color:#7a5200;border:1px solid #f0d58a;vertical-align:1px;white-space:nowrap}
.cards{display:grid;gap:22px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:22px 26px}
.card header{border-bottom:1px solid var(--line);padding-bottom:12px;margin-bottom:14px}
.card h2{margin:0 0 4px;font-size:21px;line-height:1.3}
.meta{color:var(--mute);font-size:14px}.who{color:var(--mute);font-size:12.5px;margin:2px 0 6px}.legend ul{margin:0;padding-left:18px;font-size:14px}.dot{margin:0 4px}
.verdict{margin-top:8px;font-size:14px}
.badge{display:inline-block;font-size:12px;font-weight:600;padding:2px 10px;border-radius:999px;color:#fff;background:#8e8e93}
.v-ok{background:var(--ok)}.v-mid{background:var(--mid)}.v-no{background:var(--no)}
.vnote{color:var(--mute)}
dl.fields{display:grid;grid-template-columns:1fr 1fr;gap:12px 24px;margin:0 0 16px}
dl.fields .f{min-width:0}
dl.fields .f-идея,dl.fields .f-механика,dl.fields .f-результат,dl.fields .f-что-взять{grid-column:1/-1}
dt{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--mute);margin-bottom:2px}
dd{margin:0}
.f-оговорка dd{color:#7a3b00}
.gallery{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:14px;margin:4px 0 16px}
figure{margin:0;background:#fafafc;border:1px solid var(--line);border-radius:10px;overflow:hidden}
figure img{display:block;width:100%;height:200px;object-fit:contain;background:#fff}
figcaption{font-size:13px;padding:8px 10px}
.caveat{display:block;font-size:12px;color:#7a3b00;margin-top:3px}
.lh{font-size:14px;text-transform:uppercase;letter-spacing:.04em;color:var(--mute);margin:6px 0 8px}
ul.links{list-style:none;padding:0;margin:0;display:grid;gap:10px}
ul.links li{display:flex;gap:12px;align-items:flex-start;border:1px solid var(--line);border-radius:10px;padding:10px}
.thumb img{display:block;width:160px;height:90px;object-fit:cover;border-radius:6px}
.ltext{min-width:0}.lwhat{font-weight:500}
.lurls a{margin-right:10px;font-size:13px;word-break:break-all}
footer{color:var(--mute);font-size:12.5px;margin-top:28px;border-top:1px solid var(--line);padding-top:12px}
@media (max-width:720px){dl.fields{grid-template-columns:1fr}.thumb img{width:110px;height:62px}.wrap{padding:18px 12px}}
@media print{body{background:#fff}.card,.block{break-inside:avoid;border-color:#ccc}nav.toc{display:none}}
"""


def select_files(I, ans_raw, problems, warn):
    """Разборы для дашборда: те, на которые ссылается первая таблица раздела "## Примеры" ответа, в ее порядке;
    без раздела "Примеры" (форма "конкуренты") все Конкуренты/*.md. Разборы из запаса, не вошедшие в ответ, не берутся."""
    body = find(sections(ans_raw), "примеры", exact=True) if ans_raw else None
    if body is None:
        # у карточки конкурента нет раздела "Для дашборда" в шаблоне: "Дашборд: да" пока только для формы "примеры"
        # (аудит 15.12.2026, находка 8)
        problems.append("в \"Ответ стратегу.md\" нет раздела \"## Примеры\": дашборд собирается только для формы \"примеры\"")
        return []
    tbs = tables(body)
    if not tbs:
        problems.append("в разделе \"## Примеры\" ответа стратегу нет таблицы примеров")
        return []
    pool = {}
    for folder in ("Примеры", "Конкуренты"):
        for x in glob.glob(os.path.join(I, folder, "*.md")):
            if not nfc(os.path.basename(x)).startswith("Короткий список"):
                pool.setdefault(norm(os.path.basename(x)[:-3]), x)
    files = []
    for k, row in enumerate(tbs[0][1], 1):
        cells = [nfc(c) for c in row]
        # явный путь или имя файла: Примеры/Oreo.md, <Примеры/Oreo.md>, Oreo.md
        named = [m.group(1) for c in cells for m in re.finditer(r"(?:^|[/<(\s\[|])([^/<>()\[\]|]+?)\.md\b", c)]
        found = None
        for n in named:
            key = norm(n)
            if key in pool:
                found = pool[key]
                break
            problems.append(f"разбор \"{n.strip()}.md\" из таблицы \"Примеры\" (строка {k}) не найден в папках Примеры/ и Конкуренты/")
            found = "нет"
            break
        if found is None and cells:
            # имя разбора без пути только в первой ячейке: в других ячейках упоминание чужого бренда давало чужой разбор
            low = norm(cells[0])
            hit = [(low.find(key), key) for key in pool if re.search(r"(?<!\w)" + re.escape(key) + r"(?!\w)", low)]
            if hit:
                found = pool[min(hit)[1]]
                warn.append(f"строка {k} таблицы \"Примеры\": разбор найден по имени в первой ячейке, нужна ссылка "
                            f"[Название](<Примеры/{os.path.basename(found)}>)")
        if found is None:
            problems.append(f"строка {k} таблицы \"Примеры\" не ссылается ни на один разбор (нужна ссылка "
                            f"[Название](<Примеры/Имя.md>) в первой ячейке): {clean(row[0])[:60]}")
        elif found != "нет" and found not in files:
            files.append(found)
    if not files and not any("таблицы \"Примеры\"" in p for p in problems):
        problems.append("в таблице раздела \"## Примеры\" ответа стратегу не найдено ни одного разбора: нужна ссылка "
                        "вида [Название](<Примеры/Имя.md>) или имя файла разбора в строке")
    return files


def final_checks(doc, problems):
    for m in re.finditer(r"\bsrc\s*=\s*(?:\"|'|(?=[^\"']))(?!data:)([^\"'\s>]{0,60})", doc):
        problems.append(f"в HTML src не на data: {m.group(1)}")
    for m in re.finditer(r"\bhref\s*=\s*\"(?!https?://|#)([^\"]{0,80})", doc):
        problems.append(f"в HTML ссылка не на веб-страницу: {m.group(1)}")
    visible = re.sub(r"data:[\w/+.-]+;base64,[A-Za-z0-9+/=]+", "", doc)
    visible = re.sub(r"\bhref\s*=\s*\"[^\"]*\"", "", visible)
    for pat, what in ((r"\[Д", "пометка [Д"), (r"\bS\d{3,4}\b", "номер источника")):
        for m in re.finditer(pat, visible):
            if what == "номер источника" and not is_ref(m.group(0)):
                continue
            problems.append(f"в HTML осталась {what}: …{html.unescape(visible[max(0, m.start() - 40):m.end() + 20])}…")


EMPTY_RE = re.compile(r"(?i)\s*(?:нет|не нужно|не задан|не указан|—|-|\{)")


def legend_html(I):
    """Пояснение меток один раз вверху: служебный текст и строки карточки заказа (правило отбора, KPI клиента)."""
    items = ['<li><b>Метка "гипотеза"</b>: вывод или прием, который предлагают аналитики по материалам кейса; это не факт из источника, его проверяют до запуска.</li>',
             "<li><b>Кто посчитал</b>: указано в каждой карточке; цифры из заявок на премии и кейсов агентств это данные агентства или компании, а не независимый замер.</li>"]
    path = os.path.join(I, "Рабочие файлы", "Карточка заказа.md")
    if os.path.isfile(path):
        text = open(path, encoding="utf8").read()
        rule = find(sections(text), "что считать результатом")
        if rule and rule.strip() and not EMPTY_RE.match(clean(rule.strip())):
            first = clean(rule.strip().split("\n\n")[0])
            first = re.split(r"(?<=[.!?])\s+(?=[А-ЯЁA-Z])", first)[0]
            items.append(f"<li><b>Вердикт карточки</b> (проходит / формально / по нижней границе / не проходит): насколько кейс отвечает правилу отбора из заказа. Правило: {inline(first)}</li>")
        m = re.search(r"(?m)^- *KPI клиента: *(.+)$", text)
        if m and not EMPTY_RE.match(clean(m.group(1))):
            items.append(f"<li><b>KPI клиента</b>: {inline(clean(m.group(1)))} Строка \"KPI клиента\" в карточке кейса говорит, двигал ли кейс тот же показатель, близкий или другой.</li>")
    return '<section class="block legend"><h2>Как читать</h2><ul>' + "".join(items) + "</ul></section>\n"


def forbidden_hits(I, doc):
    """Слова из `Рабочие файлы/Запретные слова.md` в видимом тексте дашборда (легенда берет строки карточки заказа)."""
    path = os.path.join(I, "Рабочие файлы", "Запретные слова.md")
    if not os.path.isfile(path):
        return []
    try:
        from check_forbidden import load_list, patterns, hits  # noqa: E402
        pats = patterns(load_list(path))
    except Exception as e:  # список не читается: сообщаем, но не падаем
        return [f"список запретных слов не прочитан ({e})"]
    visible = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"data:[\w/+.-]+;base64,[A-Za-z0-9+/=]+", "", doc)))
    return [f"в дашборде запретное слово проекта: {w}" for w in hits(visible, pats)]


def main(argv):
    ap = argparse.ArgumentParser(description="Дашборд примеров одним HTML-файлом из сверенных md.")
    ap.add_argument("research_dir")
    ap.add_argument("--out")
    ap.add_argument("--no-network", action="store_true")
    ap.add_argument("--title")
    a = ap.parse_args(argv)
    I = a.research_dir
    if not os.path.isdir(I):
        print(f"Нет папки исследования: {I}")
        return 2
    global KNOWN
    KNOWN = {m.group(1) for x in glob.glob(os.path.join(I, "Источники", "S*.md"))
             for m in [re.match(r"(S\d{2,4})\b", os.path.basename(x))] if m} or None  # нет страниц: любой номер считается ссылкой
    out = a.out or os.path.join(I, "Дашборд.html")
    problems, warn, used = [], [], []
    imgs = Images(not a.no_network)
    # ответ стратегу
    ans_path = os.path.join(I, "Ответ стратегу.md")
    title, answer_html, ans_raw = "", "", ""
    if os.path.isfile(ans_path):
        ans_raw = open(ans_path, encoding="utf8").read()
        used.append("Ответ стратегу.md")
        m = re.search(r"(?m)^# +(.+)$", ans_raw)
        if m:
            title = clean(re.sub(r"^Ответ стратегу\s*:\s*", "", m.group(1).strip()))
        secs = sections(ans_raw)
        for head, exact in (("ответ", True), ("что взять", False), ("что может это изменить", False)):
            body = find(secs, head, exact)
            if body is None:
                warn.append(f"Ответ стратегу.md: нет раздела \"## {head.capitalize()}\", пропущен")
                continue
            answer_html += f'<section class="block"><h2>{html.escape(head.capitalize())}</h2>{md_blocks(body)}</section>\n'
    else:
        warn.append("нет файла \"Ответ стратегу.md\": дашборд без блоков \"Ответ\" и \"Что взять\"")
    title = a.title or title or "Дашборд примеров"
    legend = legend_html(I)
    # разборы
    files = select_files(I, ans_raw, problems, warn)
    cards, toc = [], []
    for p in files:
        r = card(p, I, imgs, problems, warn)
        if r:
            cards.append(r[0])
            used.append(os.path.basename(p))
            toc.append(f'<a href="#{html.escape(os.path.basename(p)[:-3])}">{html.escape(r[1])}</a>')
    stamp = datetime.datetime.now().strftime("%d.%m.%Y %H:%M")
    doc = (f'<!DOCTYPE html>\n<html lang="ru"><head><meta charset="utf-8">'
           f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(title)}</title>'
           f"<style>{CSS}</style></head><body><div class=\"wrap\">\n"
           f"<h1>{html.escape(title)}</h1>"
           f'<p class="sub">Примеров: {len(cards)}</p>'
           + legend
           + (f'<nav class="toc">{"".join(toc)}</nav>' if toc else "")
           + answer_html
           + f'<div class="cards">{"".join(cards)}</div>'
           + f"<footer>Собрано {stamp}. Собрано скриптом из сверенных файлов: {html.escape(', '.join(nfc(u) for u in used))}.</footer>"
           + "</div></body></html>\n")
    final_checks(doc, problems)
    problems += forbidden_hits(I, doc)
    warn += imgs.warn
    imgs._td.cleanup()
    if problems:  # прежний готовый дашборд не затирается черновиком (аудит 15.12.2026, находка 15)
        base, ext = os.path.splitext(out)
        out = f"{base}, не готов{ext or '.html'}"
    with open(out, "w", encoding="utf8") as fh:
        fh.write(doc)
    size = os.path.getsize(out) / 1024 / 1024
    if warn:
        print("Предупреждения:")
        print("\n".join(f"- {w}" for w in warn))
    if problems:
        print(f"Проблемы ({len(problems)}), дашборд отдавать нельзя; записан черновик \"{os.path.basename(out)}\", прежний дашборд не тронут:")
        print("\n".join(f"- {p}" for p in problems))
    print(f"Разборов: {len(cards)}. Картинок: {imgs.count}. Размер: {size:.1f} МБ. Путь: {out}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
