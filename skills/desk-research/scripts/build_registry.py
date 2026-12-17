"""Реестр источников: собирает оценки А, Б, В из таблиц "Источники" в файлах агентов.

Агенты в общий реестр не пишут, чтобы не затирать строки друг друга: каждый ставит оценку
в своем файле, скрипт сводит их. Изменить оценку значит исправить ее в файле агента и
собрать реестр заново. Оценка сборщика (файлы `Сбор/`) предварительная: в реестр она не идет,
но участвует в списке `--unused` и защищает от повторного открытия отклоненного. Из прежнего реестра сохраняется то, чего нет в файлах агентов:
строки разделов "Надежно, но не меняет ответ" и "Отклонено".

Скрипт показывает, что нужно решить:
- спорные оценки: один источник и одно утверждение, а оценки у агентов разные;
- источники без оценки или без причины;
- оценку у страницы, которую не открывали (по соглашениям ее не бывает);
- оценку не кириллицей (латинская B похожа на В, но может значить Б).

Использование:
  python3 build_registry.py "<папка 2. Исследование>"            показать реестр
  python3 build_registry.py "<папка 2. Исследование>" --write    записать в Рабочие файлы, прежний
                                                                 реестр перенести в "Прежние версии"
  python3 build_registry.py "<папка 2. Исследование>" --unused <файл> [...]
      источники А и Б, которых нет в этих файлах (если в файлах есть строка "Сбор: Сбор/…md",
      только источники этих файлов сбора, иначе всего проекта); причина пропуска пишется в файле в разделе
      "Не вошло" или в реестре в разделе "Надежно, но не меняет ответ"
Код выхода 1, если есть что решить (для --unused: есть пропуски без причины).
"""
import datetime
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dr_common import REF_RE, code_blocks_removed, file_kind, is_excerpt, md_files, saved_pages  # noqa: E402
from check_structure import find_section, plain, sections, table_dicts  # noqa: E402

ID_RE = re.compile(r"\b[SP]\d{2,4}\b")
RANGE_RE = re.compile(r"\bS(\d{2,4})\s*[–—-]\s*S(\d{2,4})\b")
GRADES = ("А", "Б", "В")
NOT_USE = ("источники", "журнал запросов", "строка покрытия", "не вошло", "площадки")
FIELDS = ("источник", "заголовок", "утверждение", "измерил", "оценка", "причина", "вопрос", "файл")


def registry_path(research_dir):
    return os.path.join(research_dir, "Рабочие файлы", "Реестр источников.md")


COLLECT_RE = re.compile(r"Сбор/[^\n|`\"]+?\.md")


def read_sections(path):
    return sections(code_blocks_removed(open(path, encoding="utf8").read()))


def files_in(research_dir, folder):
    """Файлы агентов с указанным типом; в начале проекта папки еще может не быть."""
    path = os.path.join(research_dir, folder)
    return [p for p in md_files([path]) if file_kind(p)] if os.path.isdir(path) else []


def agent_files(research_dir):
    """Файлы с окончательными оценками: направления, соцсети и разборы примеров."""
    return files_in(research_dir, "Направления") + files_in(research_dir, "Примеры") + files_in(research_dir, "Конкуренты")


def collect_files(research_dir):
    return files_in(research_dir, "Сбор")


def agent_rows(research_dir, files=None):
    """Строки таблиц "Источники" файлов агентов, по одной на источник."""
    out = []
    for p in agent_files(research_dir) if files is None else files:
        for r in table_dicts(find_section(read_sections(p), "Источники")):
            for sid in ID_RE.findall(r.get("источник", "")):
                title = ", ".join(x for x in (r.get("заголовок", ""), r.get("издатель") or r.get("площадка", "")) if x)
                out.append(dict(zip(FIELDS, (sid, title, r.get("для какого утверждения", ""), r.get("кто измерил", ""),
                                             re.sub(r"^[—–-]$", "", r.get("оценка", "")), r.get("причина оценки", ""),
                                             r.get("вопрос плана", ""), os.path.basename(p)[:-3]))))
    return out


def old_registry(research_dir):
    """Строки прежнего реестра: (источники, надежно но не меняет ответ, отклонено)."""
    p = registry_path(research_dir)
    if not os.path.exists(p):
        return [], [], []
    secs = read_sections(p)
    rows = [dict(zip(FIELDS, (r.get("источник", ""), r.get("заголовок и издатель", ""), r.get("для какого утверждения", ""),
                              r.get("кто измерил", ""), r.get("оценка", ""), r.get("причина оценки", ""),
                              r.get("вопрос плана", ""), "реестр")))
            for r in table_dicts(find_section(secs, "Источники"))]
    spare = [(r.get("источник", ""), r.get("о чем", ""), r.get("почему не вошел", ""))
             for r in table_dicts(find_section(secs, "Надежно, но не меняет ответ"))]
    rejected = [dict(zip(FIELDS, (r.get("источник или адрес", ""), "", r.get("для какого утверждения", ""), "",
                                  r.get("оценка", ""), r.get("причина", ""), "", r.get("кто и когда отклонил", ""))))
                for r in table_dicts(find_section(secs, "Отклонено"))]
    return rows, spare, rejected


def grade_rows(research_dir, preliminary=False):
    """Оценки проекта: из файлов направлений, затем из реестра то, чего в них нет.
    С preliminary добавляются оценки сборщиков для источников, которых аналитик еще не оценил."""
    rows = [r for r in agent_rows(research_dir) if r["оценка"]]
    if preliminary:
        final = {r["источник"] for r in rows}
        rows += [r for r in agent_rows(research_dir, collect_files(research_dir))
                 if r["оценка"] and r["источник"] not in final]
    have = {r["источник"] for r in rows}
    old, _, rejected = old_registry(research_dir)
    keys = {(r["источник"], plain(r["утверждение"])) for r in rows}
    return (rows + [r for r in old if r["источник"] not in have]
            + [r for r in rejected if (r["источник"], plain(r["утверждение"])) not in keys])


def expand_ranges(text):
    """S100–S103 к виду S100 S101 S102 S103."""
    def full(m):
        a, b = int(m.group(1)), int(m.group(2))
        return " ".join(f"S{n:03d}" for n in range(a, b + 1)) if 0 <= b - a <= 50 else m.group(0)
    return RANGE_RE.sub(full, text)


def used_ids(path):
    """(использованы, пропущены с причиной) в одном файле."""
    used, skipped, head = set(), set(), ""
    for line in code_blocks_removed(open(path, encoding="utf8").read()).splitlines():
        if line.startswith("## "):
            head = re.sub(r"^[\d.\s]+", "", line.lstrip("#").strip()).lower()
        ids = {m.group(1) for m in REF_RE.finditer(expand_ranges(line))}
        if head.startswith("не вошло"):
            skipped |= ids
        elif not head.startswith(NOT_USE):
            used |= ids
    return used, skipped


def table(head, rows):
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(r) + " |" for r in rows]


def same_measure(rows):
    """Группы источников, которые пересказывают одно измерение."""
    groups = {}
    for r in rows:
        who = plain(r["измерил"])
        if who and not re.match(r"(не указан|не назван|неизвестн|нет\b|—|-)", who):
            groups.setdefault(who, []).append(r)
    out = []
    for g in groups.values():
        ids = list(dict.fromkeys(r["источник"] for r in g))
        if len(ids) < 2:
            continue
        who = plain(g[0]["измерил"])
        own = [r["источник"] for r in g if r["источник"].startswith("P") or who in plain(r["заголовок"])]
        out.append([g[0]["измерил"] + ": " + "; ".join(dict.fromkeys(r["утверждение"] for r in g if r["утверждение"])),
                    ", ".join(ids), "похоже, да: " + ", ".join(dict.fromkeys(own)) if own else "не видно, проверить"])
    return out


def build(research_dir):
    rows, pages = agent_rows(research_dir), saved_pages(research_dir)
    old, spare, rejected = old_registry(research_dir)
    closed = {s for s, (_, h, _) in pages.items() if is_excerpt(h)}
    users = {}
    finals = [os.path.join(research_dir, n) for n in ("Полная версия.md", "Саммари.md")]
    for p in agent_files(research_dir) + [f for f in finals if os.path.exists(f)]:
        for sid in used_ids(p)[0]:
            users.setdefault(sid, []).append(os.path.basename(p)[:-3])

    todo, good, bad, by_key = [], [], [], {}
    for r in rows:
        if not r["оценка"]:
            continue
        sid, key = r["источник"], (r["источник"], plain(r["утверждение"]))
        if r["оценка"] not in GRADES:
            todo.append(f"{sid} ({r['файл']}): оценка \"{r['оценка']}\", нужна А, Б или В кириллицей")
            continue
        if not r["причина"]:
            todo.append(f"{sid} ({r['файл']}): нет причины оценки")
        if sid in closed:
            todo.append(f"{sid} ({r['файл']}): оценка стоит, но страницу не открывали, сохранена только выдержка")
        by_key.setdefault(key, []).append(r)
    for (sid, _), same in by_key.items():
        grades = sorted({r["оценка"] for r in same})
        if len(grades) > 1:
            todo.append(f"{sid}, \"{same[0]['утверждение']}\": оценки расходятся: "
                        + "; ".join(f"{r['оценка']} в {r['файл']} ({r['причина']})" for r in same))
        # при расхождении до решения стратега действует более строгая оценка
        worst = max(same, key=lambda r: GRADES.index(r["оценка"]))
        (bad if worst["оценка"] == "В" else good).append(worst)
    # из прежнего реестра сохраняется только то, о чем файлы агентов молчат
    graded = {r["источник"] for r in good + bad}
    kept = [r for r in old if r["источник"] and r["источник"] not in graded]
    good += kept
    for r in rejected:
        key = (r["источник"], plain(r["утверждение"]))
        if key not in by_key:
            bad.append(r)
        elif not any(x["оценка"] == "В" for x in by_key[key]):
            todo.append(f"{r['источник']}, \"{r['утверждение']}\": в реестре отклонен ({r['причина']}), "
                        f"а в файле {by_key[key][0]['файл']} оценка {by_key[key][0]['оценка']}")
    graded = {i for r in good + bad for i in ID_RE.findall(r["источник"])}
    spare_ids = {i for s, _, _ in spare for i in ID_RE.findall(s)}
    # не ошибка: страницы разведчика (указатели на первоисточники), страницы с предварительной
    # оценкой сборщика, которые аналитик не использовал, и "Надежно, но не меняет ответ"
    scout = {i for p in files_in(research_dir, os.path.join("Направления", "Раунд 0"))
             for i in ID_RE.findall(open(p, encoding="utf8").read())}
    prelim = {r["источник"] for r in agent_rows(research_dir, collect_files(research_dir)) if r["оценка"]}
    no_grade = sorted(set(pages) - graded - closed - spare_ids - scout - prelim)
    if no_grade:
        todo.append(f"без оценки {len(no_grade)}: " + ", ".join(no_grade))

    good.sort(key=lambda r: (r["источник"][0], r["источник"][1:].zfill(4)))
    body = ["## Источники", "Одна строка на пару \"источник и утверждение\".", ""]
    body += table(["Источник", "Заголовок и издатель", "Для какого утверждения", "Кто измерил", "Оценка", "Причина оценки",
                   "Вопрос плана", "Где использован"],
                  [[r["источник"], r["заголовок"], r["утверждение"], r["измерил"], r["оценка"], r["причина"], r["вопрос"],
                    ", ".join(users.get(r["источник"], [])) or
                    ("не использован: см. \"Надежно, но не меняет ответ\"" if r["источник"] in spare_ids
                     else "не использован: причина не записана")] for r in good])
    body += ["", "## Один первоисточник", "Источники, которые пересказывают одно измерение. Считаются одним источником.", ""]
    body += table(["Кто измерил и что", "Пересказы", "Открыт ли сам первоисточник"], same_measure(good))
    body += ["", "## Надежно, но не меняет ответ", ""]
    body += table(["Источник", "О чем", "Почему не вошел"], [list(x) for x in spare])
    body += ["", "## Отклонено", "Не открывать и не использовать повторно для указанного утверждения.", ""]
    body += table(["Источник или адрес", "Для какого утверждения", "Оценка", "Причина", "Кто и когда отклонил"],
                  [[r["источник"], r["утверждение"], r["оценка"], r["причина"], r["файл"]] for r in bad])
    body += ["", "## Что решить", ""] + ([f"- {t}" for t in todo] or ["Нет."])
    body += ["", "## Строка покрытия",
             f"источников сохранено {len(pages)}, в реестре {len(graded & set(pages))}, "
             f"только выдержка поиска без оценки {len(closed - graded)}, без оценки {len(no_grade)}"]
    head = ["<!-- тип: реестр -->", "# Реестр источников", "",
            f"Собран скриптом build_registry.py {datetime.date.today().strftime('%d.%m.%Y')} из файлов агентов. "
            "Оценку исправлять в файле агента. Руками правятся только \"Надежно, но не меняет ответ\" и \"Отклонено\". "
            "Критерии оценок: шаблон \"Реестр источников.md\" скилла.", ""]
    return "\n".join(head + body) + "\n", todo


def own_collected(research_dir, files):
    """Источники из файлов сбора, названных в проверяемых файлах строкой "Сбор: Сбор/…md".
    None, если ссылок на сбор нет: тогда смотрится весь проект."""
    refs = set()
    for f in files:
        refs |= set(COLLECT_RE.findall(open(f, encoding="utf8").read()))
    if not refs:
        return None
    ids = set()
    for ref in refs:
        p = os.path.join(research_dir, ref.strip())
        if os.path.exists(p):
            for r in table_dicts(find_section(read_sections(p), "Источники")):
                ids |= set(ID_RE.findall(r.get("источник", "")))
    return ids


def unused(research_dir, files):
    used, explained = set(), {i for s, _, _ in old_registry(research_dir)[1] for i in ID_RE.findall(s)}
    for f in files:
        u, sk = used_ids(f)
        used |= u
        explained |= sk
    scope = own_collected(research_dir, files)
    rows = {}
    for r in grade_rows(research_dir, preliminary=True):
        if scope is not None and r["источник"] not in scope:
            continue
        if r["оценка"] in ("А", "Б") and r["источник"] not in used:
            rows.setdefault(r["источник"], []).append(r)
    silent = {s: rr for s, rr in rows.items() if s not in explained}
    print(f"# Источники А и Б, которых нет в файле\n\nНе вошло: {len(rows)}. С причиной: {len(rows) - len(silent)}. "
          f"Без причины: {len(silent)}.\n")
    if silent:
        print("\n".join(table(["Источник", "Оценка", "Заголовок", "О чем", "Вопрос плана", "Файл агента"],
                              [[s, ", ".join(dict.fromkeys(r["оценка"] for r in rr)), rr[0]["заголовок"],
                                "; ".join(dict.fromkeys(r["утверждение"] for r in rr)), rr[0]["вопрос"], rr[0]["файл"]]
                               for s, rr in sorted(silent.items())])))
    return 1 if silent else 0


def main(argv):
    if not argv or not os.path.isdir(argv[0]):
        print(__doc__)
        return 2
    if len(argv) > 2 and argv[1] == "--unused":
        return unused(argv[0], md_files(argv[2:]))
    if argv[1:] not in ([], ["--write"]):
        print(__doc__)
        return 2
    text, todo = build(argv[0])
    if argv[1:]:
        path = registry_path(argv[0])
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.exists(path):
            back = os.path.join(os.path.dirname(path), "Прежние версии")
            os.makedirs(back, exist_ok=True)
            os.rename(path, os.path.join(back, f"Реестр источников {datetime.datetime.now():%Y-%m-%d %H%M%S}.md"))
        with open(path, "w", encoding="utf8") as fh:
            fh.write(text)
        print(f"Реестр записан: {path}\n" + text[text.index("## Что решить"):])
    else:
        print(text)
    return 1 if todo else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
