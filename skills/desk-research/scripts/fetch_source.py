"""Сохранение страниц в обход модели: через Exa API или напрямую.

Скрипт сам скачивает текст страницы, пишет его в `Источники/S… .md` с шапкой по
соглашениям и печатает короткую карточку. Агент потом читает файл, а не перепечатывает
страницу. Ключ берется из переменной окружения EXA_API_KEY и никуда не выводится.
Без ключа (или с --direct) страница скачивается напрямую и текст вынимается из HTML:
сайты, которые показывают текст только в браузере, так не открываются, это видно
по предупреждению "текста мало". Exa дает чистый текст таких страниц и кэш.

До запроса скрипт проверяет:
- адрес по списку `Рабочие файлы/Запретные слова.md` (хук MCP этот скрипт не видит; без файла
  списка скрипт не работает);
- не сохранен ли адрес раньше: тогда печатает номер и не скачивает;
- не отклонен ли источник (раздел "Отклонено" реестра или оценка В в файлах агентов): тогда
  печатает причину и не скачивает.
Если раньше сохранена только выдержка поиска или более короткий фрагмент, страница скачивается.

Использование:
  python3 fetch_source.py "<папка 2. Исследование>" S100-S199 --country UZ <адрес> [...]
  python3 fetch_source.py "<папка 2. Исследование>" --check <адрес> [...]     только проверка, без сети
Параметры:
  --country UZ      страна, о которой данные (обязательно; глобальные: "глобально")
  --lang ru         язык, если скрипт определил его неверно
  --max 100000      предел знаков; длиннее сохраняется фрагмент с пометкой в шапке
  --fresh           загрузить заново, а не из кэша Exa (цены, наличие, новости дня)
  --again "причина" скачать повторно, хотя адрес сохранен или отклонен; причина пишется в шапку
  --direct          скачать напрямую, без Exa, даже если ключ есть
Код выхода: 0 все адреса обработаны, 1 часть не скачалась, 2 запрос не отправлен.
"""
import argparse
import datetime
import fcntl
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dr_common import is_excerpt, saved_pages, url_key  # noqa: E402
from check_forbidden import hits, load_list, patterns  # noqa: E402
from build_registry import grade_rows  # noqa: E402

API = "https://api.exa.ai/contents"


def one_line(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def language(text):
    t = text[:6000].lower()
    w = re.findall(r"[^\W\d_]+(?:[ʻ’'`][^\W\d_]+)?", t)
    if not w:
        return "не определен"
    if re.search(r"[ўқғҳ]", t):
        return "uz"
    if len(re.findall(r"[а-яё]", t)) > len(re.findall(r"[a-z]", t)):
        return "ru"
    share = {lang: sum(x in words for x in w) / len(w) for lang, words in (
        ("uz", {"va", "uchun", "bilan", "bu", "ham", "bo'yicha", "bo‘yicha", "boʻyicha", "yil", "o'z", "o‘z"}),
        ("en", {"the", "and", "of", "to", "in", "for", "is", "with"}))}
    best = max(share, key=share.get)
    return best if share[best] > 0.03 else "не определен"


def request(url, limit, fresh):
    body = {"urls": [url], "text": {"maxCharacters": limit}}
    if fresh:
        body["maxAgeHours"] = 0
    req = urllib.request.Request(API, json.dumps(body).encode(), {
        "Content-Type": "application/json", "User-Agent": "desk-research",
        "x-api-key": os.environ["EXA_API_KEY"]})
    for attempt in (1, 2, 3):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503) and attempt < 3:
                time.sleep(3 * attempt)
                continue
            reason = {401: "ключ не принят", 402: "на счете Exa нет средств", 403: "доступ запрещен"}
            raise RuntimeError(f"Exa ответила {e.code}: {reason.get(e.code, 'запрос не выполнен')}") from None
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt < 3:
                time.sleep(3 * attempt)
                continue
            raise RuntimeError(f"нет связи с Exa: {getattr(e, 'reason', e)}") from None


class _Text(HTMLParser):
    """Текст страницы без скриптов, стилей, меню и подвала; блоки с новой строки."""
    SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "header", "form", "iframe", "template"}
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article",
             "blockquote", "pre", "table", "ul", "ol", "dd", "dt", "figcaption", "time"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.skip, self.title, self.in_title, self.meta = [], 0, "", False, {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in self.SKIP:
            self.skip += 1
        elif tag == "title":
            self.in_title = True
        elif tag == "meta":
            if (a.get("http-equiv") or "").lower() == "refresh" and a.get("content"):
                self.meta.setdefault("refresh", a["content"])
            key = (a.get("property") or a.get("name") or a.get("itemprop") or "").lower()
            if key and a.get("content"):
                self.meta.setdefault(key, a["content"])
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        elif tag == "title":
            self.in_title = False
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        elif not self.skip:
            self.parts.append(data)

    def text(self):
        lines = [re.sub(r"[ \t\u00a0]+", " ", x).strip() for x in "".join(self.parts).split("\n")]
        out = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
        return out


def request_direct(url, limit, hop=0):
    """Тот же ответ, что у Exa (results, statuses), но страница скачана напрямую."""
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
        "Accept-Language": "ru,en;q=0.8"})
    for attempt in (1, 2, 3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                ctype = r.headers.get("Content-Type", "")
                raw = r.read(20_000_000)
                final = r.geturl()
            break
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503) and attempt < 3:
                time.sleep(3 * attempt)
                continue
            raise RuntimeError(f"сайт ответил {e.code}") from None
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt < 3:
                time.sleep(3 * attempt)
                continue
            raise RuntimeError(f"нет связи с сайтом: {getattr(e, 'reason', e)}") from None
    if "pdf" in ctype.lower() or raw[:5] == b"%PDF-":
        raise RuntimeError("это PDF: скачайте файл в Первоисточники (curl -L -o) и прочитайте целиком")
    m = re.search(r"charset=([\w-]+)", ctype)
    html = raw.decode(m.group(1) if m else "utf-8", errors="replace")
    p = _Text()
    p.feed(html)
    text = p.text()[:limit]
    meta = p.meta
    m = re.search(r"url\s*=\s*['\"]?([^'\";]+)", meta.get("refresh", ""), re.I)
    if m and len(text) < 500 and hop == 0:
        from urllib.parse import urljoin
        return request_direct(urljoin(final, m.group(1).strip()), limit, hop=1)
    title = meta.get("og:title") or p.title
    date = (meta.get("article:published_time") or meta.get("datepublished") or meta.get("date") or "")[:10]
    return {"results": [{"text": text, "title": title, "url": final, "publishedDate": date}],
            "statuses": [{"status": "success", "source": "direct"}]}


def saved_limit(head):
    """Сколько знаков сохранено, если страница сохранена фрагментом; None, если целиком."""
    note = head.get("фрагмент") or (head.get("способ", "") if "фрагмент" in head.get("способ", "") else "")
    if not note:
        return None
    m = re.search(r"\d[\d\s]*", note)
    return int(re.sub(r"\s", "", m.group(0))) if m else 0


def known(url, pages, rejected, limit):
    """(можно ли скачать, сообщение) по уже сохраненному и отклоненному."""
    key = url_key(url)
    same = [s for s, (_, h, _) in pages.items()
            if key in {url_key(h[f]) for f in ("url", "конечный адрес") if h.get(f)}]
    for r in rejected:
        ids = set(re.findall(r"\b[SP]\d{2,4}\b", r["источник"]))
        if ids & set(same) or key in {url_key(u) for u in re.findall(r"https?://[^\s|)\"]+", r["источник"])}:
            return False, (f"ОТКЛОНЕН {r['источник']} для утверждения \"{r['утверждение'] or 'не указано'}\": "
                           f"{r['причина'] or 'причина не записана'}")
    full = [s for s in same if not is_excerpt(pages[s][1])
            and (saved_limit(pages[s][1]) is None or saved_limit(pages[s][1]) >= limit)]
    if full:
        return False, f"УЖЕ СОХРАНЕН {full[0]}: {os.path.basename(pages[full[0]][0])}"
    if same:
        return True, f"раньше сохранено не целиком ({', '.join(same)}), страница открывается"
    return True, ""


def next_number(pages, lo, hi):
    used = [int(s[1:]) for s in pages if lo <= int(s[1:]) <= hi]
    n = max(used) + 1 if used else lo
    return n if n <= hi else None


def save(research_dir, rng, url, res, status, opt):
    """Пишет файл под блокировкой папки, чтобы параллельные вызовы не взяли один номер."""
    text = (res.get("text") or "").strip()
    folder = os.path.join(research_dir, "Источники")
    os.makedirs(folder, exist_ok=True)
    lock = os.open(folder, os.O_RDONLY)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        pages = saved_pages(research_dir)
        if not opt.again:
            for s, (p, _, body) in pages.items():
                if len(text) > 500 and body.strip() == text:
                    return f"УЖЕ СОХРАНЕН {s}: тот же текст под другим адресом ({os.path.basename(p)})"
        n = next_number(pages, *rng)
        if n is None:
            raise RuntimeError("диапазон номеров кончился, попроси у ведущего новый")
        sid = f"S{n:03d}"
        host = re.sub(r"^www\.", "", urlsplit(url).hostname or "")
        title = one_line(res.get("title")) or "без заголовка"
        head = [("id", sid), ("url", url)]
        final = one_line(res.get("url"))
        if final and url_key(final) != url_key(url):
            head.append(("конечный адрес", final))
        lang = opt.lang or language(text)
        head += [("заголовок", title), ("издатель", host),
                 ("дата публикации", one_line(res.get("publishedDate"))[:10] or "не указана"),
                 ("дата обращения", datetime.date.today().isoformat()), ("страна", opt.country), ("язык", lang),
                 ("способ", "страница открыта (fetch_source)"),
                 ("копия", {"cached": "из кэша Exa", "crawled": "загружена заново",
                            "direct": "скачана напрямую, без Exa"}.get(status.get("source"), "не указано"))]
        if len(text) >= opt.max:
            head.append(("фрагмент", f"первые {len(text)} знаков"))
        if opt.again:
            head.append(("повторно", one_line(opt.again)))
        name = re.sub(r"\s+", " ", re.sub(r"[^\w\s.,-]", " ", f"{host} {title}")).strip()[:70].strip(" .,-")
        path = os.path.join(folder, f"{sid} {name}.md")
        with open(path, "x", encoding="utf8") as fh:
            fh.write("---\n" + "".join(f"{k}: {v}\n" for k, v in head) + "---\n\n" + text + "\n")
    finally:
        os.close(lock)
    d = dict(head)
    card = [f"СОХРАНЕН {sid}: {os.path.basename(path)}",
            f"  заголовок: {title}", f"  издатель: {host}; дата публикации: {d['дата публикации']}; язык: {lang}",
            f"  объем: {len(text)} знаков, строк {text.count(chr(10)) + 1}; копия: {d['копия']}"]
    if "фрагмент" in d:
        card.append("  ВНИМАНИЕ: страница длиннее предела, сохранен фрагмент; нужное дальше: --max больше")
    if len(text) < 500:
        card.append("  ВНИМАНИЕ: текста мало, возможно, страница закрыта или требует браузера")
    card.append(f"  начало: {one_line(text)[:400]}")
    card.append(f"  журнал: | № | fetch_source | {url} | 1 | {sid} |")
    return "\n".join(card)


def main(argv):
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("dir")
    ap.add_argument("args", nargs="*")
    for f in ("--country", "--lang", "--again", "--test-answer"):
        ap.add_argument(f)
    ap.add_argument("--max", type=int, default=100000)
    ap.add_argument("--fresh", action="store_true")
    ap.add_argument("--direct", action="store_true")
    ap.add_argument("--check", action="store_true")
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    opt = ap.parse_intermixed_args(argv)
    rng, urls = None, []
    for a in opt.args:
        m = re.fullmatch(r"S(\d{2,4})\s*[–-]\s*S?(\d{2,4})", a)
        if m:
            rng = (int(m.group(1)), int(m.group(2)))
        else:
            urls.append(a)

    def stop(msg):
        print("Запрос не отправлен: " + msg)
        return 2

    if not os.path.isdir(opt.dir):
        return stop(f"нет папки {opt.dir}")
    bad = [u for u in urls if not re.match(r"https?://[^/\s]+", u)]
    if bad or not urls:
        return stop("нужен адрес вида https://…" + (f", получено: {', '.join(bad)}" if bad else ""))
    if not opt.check:
        if not rng or rng[0] > rng[1]:
            return stop("не указан диапазон номеров, например S100-S199")
        if not opt.country:
            return stop("не указана страна данных, например --country UZ")
        if not opt.test_answer and not opt.direct and not os.environ.get("EXA_API_KEY"):
            opt.direct = True
            print("Ключа EXA_API_KEY нет: страницы скачиваются напрямую, без Exa.")
    words_file = os.path.join(opt.dir, "Рабочие файлы", "Запретные слова.md")
    if not os.path.exists(words_file):
        return stop(f"нет списка запретных слов {words_file}")
    pats = patterns(load_list(words_file))
    for u in urls:
        plain = unquote(u)
        found = set(hits(plain, pats)) | set(hits(re.sub(r"[-_+/.=&?%]+", " ", plain), pats))
        if found:
            return stop(f"в адресе запретные слова проекта ({', '.join(sorted(found))}): {u}")

    rejected = [r for r in grade_rows(opt.dir, preliminary=True) if r["оценка"] == "В"]
    failed, cost, pages = 0, 0.0, saved_pages(opt.dir)
    for u in dict.fromkeys(urls):
        can, msg = known(u, pages, rejected, opt.max)
        if opt.check:
            print(f"{u}\n  {msg or 'новый адрес'}")
            continue
        if not can and not opt.again:
            print(f"{msg}\n  адрес: {u}")
            continue
        if msg:
            print(f"{u}: {msg}")
        if next_number(pages, *rng) is None:
            print("НЕ СОХРАНЕН: диапазон номеров кончился, попроси у ведущего новый")
            return 1
        try:
            if opt.test_answer:
                data = json.load(open(opt.test_answer, encoding="utf8"))
            elif opt.direct:
                data = request_direct(u, opt.max)
            else:
                data = request(u, opt.max, opt.fresh)
            cost += (data.get("costDollars") or {}).get("total") or 0
            status = (data.get("statuses") or [{}])[0]
            res = (data.get("results") or [{}])[0]
            if status.get("status") == "error" or not (res.get("text") or "").strip():
                tag = (status.get("error") or {}).get("tag") or "пустой текст"
                raise RuntimeError(f"страница не открылась ({tag})")
            print(save(opt.dir, rng, u, res, status, opt))
        except RuntimeError as e:
            failed += 1
            print(f"НЕ СОХРАНЕН {u}: {e}\n  журнал: | № | fetch_source | {u} | 0 | — |")
        pages = saved_pages(opt.dir)
    if cost:
        print(f"Стоимость: ${cost:.4f}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
