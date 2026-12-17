"""Проверка цитат и живых слов: каждая цитата дословно есть в сохраненном источнике.

Берет цитаты в прямых кавычках "…" (и в «ёлочках», если встретятся) длиной от четырех слов.
Короткие кавычки (термины, названия) не проверяются. Если в строке есть ссылка P/S, цитата
ищется в этих источниках без учета регистра, пунктуации и ё/е; многоточие внутри цитаты
означает пропуск, каждый кусок от трех слов ищется отдельно. Цитата от шести слов без
ссылки в строке тоже ошибка.

Раздел "Заказ" ответа стратегу, полной версии и саммари сверяется не с источниками, а со словами стратега:
`Рабочие файлы/Карточка заказа.md` и `Рабочие файлы/Решения на остановках.md`. Карточка заказа (тип "заказ")
не проверяется: в ней слова стратега и брифа, а не источников. Кавычки сразу после цитаты в скобках
("…" ("перевод") или "…" (перевод: "…")) это перевод, он не ищется в источнике.

Итог по цитате: найдена; не найдена (рядом самый похожий кусок источника и процент
сходства, чтобы отличить опечатку от выдумки); без источника.

Использование:
  python3 check_quotes.py "<папка 2. Исследование>" <файл или папка> [...]
Код выхода 1, если есть ненайденные цитаты или цитаты без источника.
"""
import difflib
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dr_common import file_kind, NO_FACTS, Sources, refs, words, md_files, code_blocks_removed, head_is  # noqa: E402

MIN_QUOTE = 4
MIN_PIECE = 3
NEED_REF = 6
SKIP_SECTIONS = ("журнал запросов", "строка покрытия")
QUOTE_RE = re.compile(r'"([^"\n]+)"|«([^»\n]+)»|“([^”\n]+)”')
TRANSLATION_RE = re.compile(r'["»”]\s*\((?:[^()"«“\n]{0,30}:\s*)?$')  # "цитата" ("перевод") или (перевод: "…")
FINAL_KINDS = ("ответ", "полная версия", "саммари")
STRATEGIST_FILES = ("Карточка заказа.md", "Решения на остановках.md")


def contains(seq, corpus):
    n = len(seq)
    first = seq[0]
    for i in range(len(corpus) - n + 1):
        if corpus[i] == first and corpus[i:i + n] == seq:
            return True
    return False


def closest(seq, corpus):
    n = len(seq)
    target = " ".join(seq)
    best, best_r = "", 0.0
    step = max(1, n // 3)
    for i in range(0, max(1, len(corpus) - n + 1), step):
        cand = " ".join(corpus[i:i + n])
        r = difflib.SequenceMatcher(None, target, cand).quick_ratio()
        if r > best_r:
            best_r, best = r, cand
    if best:
        best_r = difflib.SequenceMatcher(None, target, best).ratio()
    return best, best_r


def strategist_words(src, cache):
    """Слова стратега: карточка заказа и решения на остановках (для раздела "Заказ" итоговых файлов)."""
    if "§стратег" not in cache:
        corpus = []
        for name in STRATEGIST_FILES:
            p = os.path.join(src.dir, "Рабочие файлы", name)
            if os.path.isfile(p):
                corpus += words(open(p, encoding="utf8").read()) + ["§"]
        cache["§стратег"] = corpus
    return cache["§стратег"]


def check_file(path, src, cache):
    text = code_blocks_removed(open(path, encoding="utf8").read())
    found, bad, noref = 0, [], []
    section = ""
    final = file_kind(path) in FINAL_KINDS
    for n, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if s.startswith("#"):
            section = s.lstrip("#").strip().lower()
            continue
        if head_is(section, SKIP_SECTIONS):
            continue
        for m in QUOTE_RE.finditer(s):
            q = m.group(1) or m.group(2) or m.group(3)
            w = words(q)
            if len(w) < MIN_QUOTE or TRANSLATION_RE.search(s[:m.start()]):
                continue
            where = f"{os.path.basename(path)}:{n}"
            if final and head_is(section, "заказ"):
                corpus = strategist_words(src, cache)
                if not corpus:
                    continue  # карточки нет (тестовая папка): сверять не с чем
                pieces = [words(p) for p in re.split(r"\.\.\.|…", q)]
                pieces = [p for p in pieces if len(p) >= MIN_PIECE] or [w]
                miss = [p for p in pieces if not contains(p, corpus)]
                if miss:
                    near, ratio = closest(miss[0], corpus)
                    bad.append((where, q[:120], "карточка заказа и решения на остановках", near[:120], ratio))
                else:
                    found += 1
                continue
            rs = [r for r, _ in refs(s, src) if src.has(r)]
            if not rs:
                if len(w) >= NEED_REF:
                    noref.append((where, q[:120]))
                continue
            corpus = []
            for r in rs:
                if r not in cache:
                    cache[r] = words(src.text[r])
                corpus += cache[r] + ["§"]
            pieces = [words(p) for p in re.split(r"\.\.\.|…", q)]
            pieces = [p for p in pieces if len(p) >= MIN_PIECE] or [w]
            miss = [p for p in pieces if not contains(p, corpus)]
            if miss:
                near, ratio = closest(miss[0], corpus)
                bad.append((where, q[:120], ", ".join(rs), near[:120], ratio))
            else:
                found += 1
    return found, bad, noref


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    src = Sources(argv[0])
    cache, total, bad, noref = {}, 0, [], []
    for f in md_files(argv[1:]):
        if file_kind(f) in NO_FACTS:
            continue  # каталог кандидатов и план не содержат фактов
        a, b, c = check_file(f, src, cache)
        total += a
        bad += b
        noref += c
    out = ["# Проверка цитат", "",
           f"Найдено дословно: {total}. Не найдено: {len(bad)}. Без источника: {len(noref)}.", ""]
    if bad:
        out += ["## Не найдены", "", "| Где | Цитата | Источник | Похожее в источнике | Сходство |",
                "|---|---|---|---|---|"]
        out += [f"| {w} | {q} | {r} | {near} | {ratio:.0%} |" for w, q, r, near, ratio in bad]
        out.append("")
    if noref:
        out += ["## Цитаты без источника в строке", "", "| Где | Цитата |", "|---|---|"]
        out += [f"| {w} | {q} |" for w, q in noref]
    print("\n".join(out))
    return 1 if bad or noref else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
