"""Запретные слова в поисковых запросах: конфиденциальное не уходит в Exa и браузер.

Список запретных слов задает стратег на остановке "Заказ" (в ветке стратегии бренда дополняется на остановке 1), файл
`2. Исследование/Рабочие файлы/Запретные слова.md`: одно слово или фраза на строку,
строки с # пропускаются. Совпадение ищется с начала слова без учета регистра и ё/е,
поэтому "тендер" ловит и "тендера", и "тендерный".
Сочетание через " + " ("Бренд + тендер + агентство") блокирует текст, только если в нем есть
все части: так клиента можно искать, а клиента вместе с тендером нельзя.
Если запретов нет, файл содержит одну строку-комментарий: "# запретов нет, слова стратега, дата".
Строки "нет", "запретов нет", "не задано" без # тоже не считаются словом (иначе "нет" блокировал
бы любой запрос со словом на "нет…"), но выводят предупреждение.

Два режима:

1. Проверка журналов (после раунда):
   python3 check_forbidden.py "<Запретные слова.md>" <файл или папка> [...]
   Смотрит таблицы разделов "Журнал запросов" во всех файлах. Код выхода 1, если нашел.

2. Хук перед вызовом инструмента (PreToolUse для mcp__exa__* и mcp__claude-in-chrome__navigate):
   python3 check_forbidden.py --hook "<Запретные слова.md>"
   python3 check_forbidden.py --hook auto     список ищется вверх от папки сессии (поле cwd вызова):
                                              `<проект>/2. Исследование/Рабочие файлы/Запретные слова.md`
   Читает JSON вызова из stdin, проверяет все строковые поля tool_input. Нашел запретное
   слово: пишет причину в stderr и выходит с кодом 2, вызов блокируется. Нет файла списка:
   пропускает вызов (код 0).
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dr_common import norm_text, md_files, code_blocks_removed  # noqa: E402


EMPTY_RE = re.compile(r"(?i)^(?:нет|запретов нет|запретных слов нет|не задано|не заданы)\.?$")


def load_list(path):
    items = []
    for line in open(path, encoding="utf8"):
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("<!--"):
            continue
        s = re.sub(r"^[-*]\s+", "", s).strip().strip('"')
        if EMPTY_RE.match(s):
            print(f"Внимание: строка \"{s}\" в {os.path.basename(path)} не считается запретным словом; "
                  "если запретов нет, пишите \"# запретов нет, слова стратега, дата\"", file=sys.stderr)
            continue
        if s:
            items.append(s)
    return items


def one(part):
    t = re.escape(norm_text(part).strip())
    t = t.replace(r"\ ", r"\s+")
    return re.compile(r"(?<!\w)" + t)


def patterns(items):
    """[(строка списка, [регулярные выражения всех частей])]; часть одна, если в строке нет " + "."""
    out = []
    for it in items:
        parts = [x for x in re.split(r"\s+\+\s+", it) if x.strip()]
        out.append((it, [one(x) for x in parts]))
    return out


def hits(text, pats):
    t = norm_text(text)
    return [it for it, ps in pats if all(p.search(t) for p in ps)]


def strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from strings(v)


LIST_REL = os.path.join("2. Исследование", "Рабочие файлы", "Запретные слова.md")


def find_list(start):
    """Список проекта: ищется вверх от папки сессии (`<проект>/2. Исследование/Рабочие файлы/`)."""
    d = os.path.abspath(start or os.getcwd())
    while True:
        for cand in (os.path.join(d, LIST_REL), os.path.join(d, "Рабочие файлы", "Запретные слова.md")):
            if os.path.exists(cand):
                return cand
        up = os.path.dirname(d)
        if up == d:
            return None
        d = up


def hook(list_path):
    try:
        call = json.load(sys.stdin)
    except Exception:
        return 0
    if list_path in (None, "auto"):
        list_path = find_list(call.get("cwd"))
    if not list_path or not os.path.exists(list_path):
        return 0
    pats = patterns(load_list(list_path))
    found = set()
    texts = list(strings(call.get("tool_input", {})))
    for s in texts + [" ".join(texts)]:  # сочетание "клиент + тендер" ловится и по разным полям вызова
        found |= set(hits(s, pats))
    if found:
        sys.stderr.write("Запрос заблокирован: в нем запретные слова проекта ("
                         + ", ".join(sorted(found))
                         + "). Переформулируй запрос без конфиденциальных слов и повтори.\n")
        return 2
    return 0


def journal_rows(path):
    text = code_blocks_removed(open(path, encoding="utf8").read())
    section, rows = "", []
    for n, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if s.startswith("#"):
            section = s.lstrip("#").strip().lower()
            continue
        if section.startswith("журнал запросов") and s.startswith("|") and not re.fullmatch(r"\|[\s:|-]+\|?", s):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if cells and cells[0].lower() in ("№", "n", "#"):
                continue
            rows.append((n, cells))
    return rows


def scan(list_path, paths):
    pats = patterns(load_list(list_path))
    total, bad = 0, []
    for f in md_files(paths):
        for n, cells in journal_rows(f):
            total += 1
            h = hits(" ".join(cells), pats)
            if h:
                bad.append((f"{os.path.basename(f)}:{n}", ", ".join(h), " | ".join(cells)[:140]))
    out = ["# Запретные слова в запросах", "",
           f"Слов в списке: {len(pats)}. Запросов проверено: {total}. Нарушений: {len(bad)}.", ""]
    if bad:
        out += ["| Где | Слово | Запрос |", "|---|---|---|"]
        out += [f"| {w} | {h} | {q} |" for w, h, q in bad]
    print("\n".join(out))
    return 1 if bad else 0


def main(argv):
    if argv and argv[0] == "--hook":
        return hook(argv[1] if len(argv) > 1 else "auto")
    if len(argv) < 2:
        print(__doc__)
        return 2
    return scan(argv[0], argv[1:])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
