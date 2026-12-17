"""Счетчик расхода: сколько поисков Exa, открытий страниц, agent_run и заходов браузера.

Потолка расхода у скилла нет, поэтому стратег видит счетчик на каждой остановке и сам
решает, продолжать ли. Считает строки таблиц "Журнал запросов" по столбцу "Инструмент".

Использование:
  python3 count_calls.py <файл или папка> [...]
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dr_common import md_files  # noqa: E402
from check_forbidden import journal_rows  # noqa: E402

TOOLS = ["web_search_exa", "web_fetch_exa", "fetch_source", "agent_run", "chrome", "websearch", "webfetch"]


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    per_file, total, other = [], {t: 0 for t in TOOLS}, 0
    base = os.path.commonpath([os.path.abspath(a) for a in argv])
    if not os.path.isdir(base):
        base = os.path.dirname(base)
    for f in md_files(argv):
        c = {t: 0 for t in TOOLS}
        rows = journal_rows(f)
        if not rows:
            continue
        for _, cells in rows:
            tool = cells[1].strip("` ").lower() if len(cells) > 1 else ""
            if tool in c:
                c[tool] += 1
            else:
                other += 1
        per_file.append((os.path.relpath(os.path.abspath(f), base), c))
        for t in TOOLS:
            total[t] += c[t]
    out = ["# Расход по журналам запросов", "",
           "| Файл | " + " | ".join(TOOLS) + " |", "|---|" + "---|" * len(TOOLS)]
    out += [f"| {n} | " + " | ".join(str(c[t]) for t in TOOLS) + " |" for n, c in per_file]
    out.append("| **Итого** | " + " | ".join(f"**{total[t]}**" for t in TOOLS) + " |")
    if other:
        out.append(f"\nСтрок с неизвестным инструментом: {other} (проверить журнал).")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
