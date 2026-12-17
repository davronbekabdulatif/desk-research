"""Черновик таблицы расхождений из разделов "Противоречия" файлов агентов.

Таблицу расхождений ведет ведущий, агенты в нее не пишут. Раньше ведущий собирал ее, читая все
разборы и файлы направлений, и правило "без таблицы к ответу не переходи" держалось на этом чтении
(аудит 15.12.2026, пункт 22). Скрипт выписывает:
- строки таблиц раздела "Противоречия" файлов направлений, разборов примеров, карточек конкурентов
  и файлов соцсетей (столбцы как в шаблоне `Таблица расхождений.md`), со ссылкой "файл:строка";
  строки одного показателя из разных файлов стоят рядом;
- текстовые строки тех же разделов и раздела "Совпадения и расхождения с брифом" синтезов
  первоисточников, тоже со ссылкой: их ведущий переносит в таблицу сам;
- файлы, где раздела нет, и файлы, где в нем "нет".
Столбец "Какой сильнее и почему" ведущий заполняет сам или переносит из файла агента; черновик
становится таблицей, когда ведущий сохраняет его как `Рабочие файлы/Таблица расхождений.md`.

Использование:
  python3 collect_conflicts.py "<папка 2. Исследование>"            показать черновик
  python3 collect_conflicts.py "<папка 2. Исследование>" --write    записать в
      `Рабочие файлы/Таблица расхождений, черновик.md` (готовую таблицу скрипт не трогает)
Код выхода 1, если у файла направления, разбора или карточки конкурента нет раздела "Противоречия".
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dr_common import code_blocks_removed, file_kind, head_is, md_files  # noqa: E402

KINDS = {"направление": "противоречия", "разбор примера": "противоречия", "карточка конкурента": "противоречия",
         "соцсети": "противоречия", "синтез первоисточника": "совпадения и расхождения с брифом"}
REQUIRED = ("направление", "разбор примера", "карточка конкурента")
COLUMNS = ["Показатель", "Значение", "Что именно посчитано (рынок, год, валюта, розница или производство)", "Кто считал",
           "Метод", "Источник", "Какой сильнее и почему"]
SKIP_DIRS = ("Источники", "Сбор", "Прежние версии")
EMPTY_RE = re.compile(r"(нет|не найдено|расхождений нет|противоречий нет)[.]?", re.I)
SEP_RE = re.compile(r"\|[\s:|-]+\|?")


def cells(s):
    return [c.strip() for c in re.sub(r"^\||\|$", "", s.strip()).split("|")]


def read(path, wanted):
    """(найден ли раздел, [(строка, ячейки)], [(строка, текст)])"""
    found, rows, text, section, head = False, [], [], "", None
    for n, line in enumerate(code_blocks_removed(open(path, encoding="utf8").read()).splitlines(), 1):
        s = line.strip()
        if line.startswith("## "):
            section, head = line, None
            found = found or head_is(section, wanted)
            continue
        if not head_is(section, wanted) or not s or s.startswith("<!--"):
            continue
        if s.startswith("|"):
            if SEP_RE.fullmatch(s):
                continue
            c = cells(s)
            if head is None:
                head = [x.lower() for x in c]
            elif any(c) and head and head[0].startswith("показатель"):
                rows.append((n, (c + [""] * len(COLUMNS))[:len(COLUMNS)]))
            elif any(c):
                text.append((n, " / ".join(x for x in c if x)))
            continue
        head = None
        if not s.startswith("#") and not EMPTY_RE.fullmatch(s):
            text.append((n, s))
    return found, rows, text


def key(s):
    return re.sub(r"[^\w%]+", " ", s.lower().replace("ё", "е")).strip()


def main(argv):
    if not argv or not os.path.isdir(argv[0]):
        print(__doc__)
        return 2
    research = argv[0]
    files = [f for f in md_files([research])
             if not any(part in SKIP_DIRS for part in os.path.relpath(f, research).split(os.sep)[:-1])]
    rows, text, missing, empty, seen = [], [], [], [], 0
    for f in files:
        kind = file_kind(f)
        if kind not in KINDS:
            continue
        seen += 1
        rel = os.path.relpath(f, research)
        found, r, t = read(f, KINDS[kind])
        if not found:
            if kind in REQUIRED:
                missing.append(rel)
            continue
        if not r and not t:
            empty.append(rel)
        rows += [(rel, n, c) for n, c in r]
        text += [(rel, n, s) for n, s in t]
    rows.sort(key=lambda x: (key(x[2][0]), x[0], x[1]))
    count = {}
    for _, _, c in rows:
        count[key(c[0])] = count.get(key(c[0]), 0) + 1
    out = ["# Таблица расхождений цифр, черновик", "",
           f"Собрано скриптом `collect_conflicts.py` из {seen} файлов. Ведущий заполняет \"Какой сильнее и почему\", "
           "переносит нужные текстовые строки в таблицу и сохраняет как `Таблица расхождений.md`. "
           "Удобную цифру без этой таблицы не выбирать.", "",
           "| " + " | ".join(COLUMNS + ["Где", "В скольких строках показатель"]) + " |",
           "|" + "---|" * (len(COLUMNS) + 2)]
    for rel, n, c in rows:
        out.append("| " + " | ".join(c + [f"{rel}:{n}", str(count[key(c[0])])]) + " |")
    out += ["", "## Текстом в файлах агентов", ""]
    out += [f"- {rel}:{n}: {s}" for rel, n, s in text] or ["нет"]
    out += ["", "## Без раздела \"Противоречия\"", ""] + ([f"- {x}" for x in missing] or ["нет"])
    out += ["", "## Раздел есть, расхождений нет", ""] + ([f"- {x}" for x in empty] or ["нет"])
    doc = "\n".join(out) + "\n"
    if "--write" in argv:
        path = os.path.join(research, "Рабочие файлы", "Таблица расхождений, черновик.md")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "w", encoding="utf8").write(doc)
        print(f"Записан {path}: строк таблицы {len(rows)}, текстовых строк {len(text)}, без раздела {len(missing)}.")
    else:
        print(doc)
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
