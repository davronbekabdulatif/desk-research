"""Опора ключевых выводов: на чем стоит каждый вывод и хватает ли этого.

Правило соглашений: вывод стоит на одном источнике А (тогда рядом слова "один источник") или
на двух независимых Б. Иначе это гипотеза и нужна пометка [Г]. Пересказы одного измерения
("Кто измерил" совпадает) считаются одним источником. Качественные данные [К] требуют двух
разных источников.

Проверяются: "Ключевые выводы" в файлах направлений и соцсетей, "Что это значит для
стратегии" в полной версии и саммари, "Что взять" в разборах примеров (любой предмет) и в ответе
стратегу, "Что из этого следует" в ответе формы "вопросы", "Что взять" и "Что это значит для нас" в карточках конкурентов. Вывод это пункт списка
верхнего уровня вместе с вложенными строками или строка таблицы со столбцом "Вывод". Текст после
"И что" гипотезой вывод не делает. Абзацы без списка не проверяются, поэтому раздел, где есть текст,
но нет ни одного пункта списка, это ошибка "выводы не списком" (короткая пометка до четырех слов, например
"нет" или "Не сделаны.", значит пустой раздел) (аудит 15.12.2026, пункт 13: карточка
конкурента с абзацем давала "Выводов не найдено" с кодом 0, и строка "опора: ошибок 0" ничего не значила).
В ответе стратегу пункты "Что взять" и "Что из этого следует" с [Г] проходят как гипотезы, без [Г] должны стоять на источниках.

Скрипт не знает, подтверждает ли источник именно эту мысль: это проверяют аудитор и сверщик.

Использование:
  python3 check_support.py "<папка 2. Исследование>" <файл или папка> [...]
Код выхода 1, если есть выводы без достаточной опоры.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dr_common import REF_RE, VERIFY_RE, code_blocks_removed, file_kind, is_excerpt, md_files, saved_pages, head_is, refs  # noqa: E402
from check_structure import plain  # noqa: E402
from build_registry import expand_ranges, grade_rows  # noqa: E402

WHERE = {"направление": "ключевые выводы", "соцсети": "ключевые выводы",
         "полная версия": "что это значит для стратегии", "саммари": "что это значит для стратегии",
         "разбор примера": "что взять", "ответ": ("что взять", "что из этого следует"),
         "карточка конкурента": ("что взять", "что это значит для нас")}
SKIP_SUB = ("чего не встретилось", "чего не встретилось в просмотренных материалах", "вопросы", "вопросы клиенту",
            "вопросы следующему этапу", "пробелы")  # подразделы о том, чего нет; названия целиком
ITEM_RE = re.compile(r"^(?:\d+[.)]|[-*])\s+")
SO_WHAT_RE = re.compile(r"(?:^|(?<=[\s.;*-]))И что\b.*", re.S)


def conclusions(path, wanted, texts=None):
    """[(номер строки, текст вывода со вложенными строками)]

    В словарь texts пишется по каждому проверяемому разделу с текстом: первая строка текста и число
    выводов, чтобы раздел с абзацами вместо списка не проходил молча.
    """
    out, section, sub, columns, cur = [], "", "", None, False
    for n, line in enumerate(code_blocks_removed(open(path, encoding="utf8").read()).splitlines(), 1):
        if line.startswith("## "):
            section, sub, columns, cur = line, "", None, False
            continue
        if not head_is(section, wanted):
            continue
        s = line.strip()
        if s.startswith("#"):
            sub, columns, cur = s.lstrip("# ").lower(), None, False
            continue
        if head_is(sub, SKIP_SUB) or not s:
            continue
        here = texts.setdefault(section[3:].strip(), [n, 0, 0]) if texts is not None and not s.startswith("<!--") else None
        if here is not None:
            here[2] += len(re.findall(r"\w+", s))
        before = len(out)
        if s.startswith("|"):
            cur = False
            cells = [c.strip() for c in s.strip("|").split("|")]
            if columns is None:
                columns = [plain(c) for c in cells]
            elif "вывод" in columns and not re.fullmatch(r"[\s:|-]+", s):
                out.append([n, " | ".join(cells)])
        elif ITEM_RE.match(line):
            out.append([n, s])
            cur = True
        elif cur:
            out[-1][1] += "\n" + s
        if here is not None:
            here[1] += len(out) - before
    return out


def judge(text, grades, excerpts, known=None):
    """("ок" | "гипотеза" | "смотреть" | "ошибка", пояснение)"""
    core = "\n".join(SO_WHAT_RE.sub("", part) for part in text.split("\n"))
    marks = [m.group(1) for m in VERIFY_RE.finditer(core)]
    if marks and marks[0] == "Г":
        return "гипотеза", ""
    text = expand_ranges(text)
    weak = {i for m in VERIFY_RE.finditer(text) if m.group(1) == "не сверено" for i, _ in REF_RE.findall(m.group(0))}
    talk = {i for m in VERIFY_RE.finditer(text) if m.group(1) == "К" for i, _ in REF_RE.findall(m.group(0))}
    ids = list(dict.fromkeys(i for ln in text.split("\n") for i, _ in refs(ln, known)))
    problems, look, strong, medium, voices = [], [], set(), set(), set()
    if not ids:
        problems.append("не названы источники")
    for i in ids:
        if i in weak or i in excerpts:
            look.append(f"{i}: страницу не открывали, в опору не считается")
            continue
        rows = grades.get(i, [])
        got = {r["оценка"] for r in rows}
        if got == {"В"}:
            problems.append(f"{i} отклонен (В): {rows[0]['причина'] or 'причина не записана'}")
            continue
        if i in talk:
            voices.add(i)
            continue
        if not got:
            problems.append(f"у {i} нет оценки")
            continue
        if len(got) > 1:
            look.append(f"{i}: для разных утверждений оценки {', '.join(sorted(got))}, проверить, какая подходит")
        for r in rows:
            who = plain(r["измерил"])
            if r["оценка"] == "А":
                strong.add(who or i)
            elif r["оценка"] == "Б":
                if who:
                    medium.add(who)
                else:
                    look.append(f"{i}: не указано, кто измерил, независимость не подтверждена")
    medium -= strong
    single = re.search(r"один источник|одному источнику|одном источнике|единственный источник", text, re.I)
    if not (strong or len(medium) >= 2 or len(voices) >= 2 or (medium and voices)):
        have = f"независимых Б {len(medium)}, высказываний {len(voices)}, источников А нет"
        problems.append(f"опоры мало ({have}): нужна пометка [Г] или еще один независимый источник")
    elif len(strong) == 1 and not medium and not voices and not single:
        problems.append("стоит на одном источнике А, нет слов \"один источник\"")
    if problems and "Г" in marks:
        return "смотреть", "часть вывода помечена [Г]; " + "; ".join(problems + look)
    if problems:
        return "ошибка", "; ".join(problems + look)
    return ("смотреть", "; ".join(look)) if look else ("ок", "")


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    grades = {}
    for r in grade_rows(argv[0]):
        for i in re.findall(r"\b[SP]\d{2,4}\b", r["источник"]):
            grades.setdefault(i, []).append(r)
    pages = saved_pages(argv[0])
    excerpts = {s for s, (_, h, _) in pages.items() if is_excerpt(h)}
    known = set(pages) | set(grades)
    rows, count, empty = [], {"ок": 0, "гипотеза": 0, "смотреть": 0, "ошибка": 0}, []
    for f in md_files(argv[1:]):
        wanted = WHERE.get(file_kind(f))
        if not wanted:
            continue
        texts = {}
        found = conclusions(f, wanted, texts)
        for name, (first, items, nwords) in list(texts.items()):
            if nwords <= 4:  # "нет", "Не сделаны.": раздел пуст, а не написан абзацем
                del texts[name]
            elif not items:
                count["ошибка"] += 1
                rows.append(("ошибка", f"{os.path.basename(f)}:{first}", f"раздел \"{name}\"",
                             "выводы не списком: в разделе есть текст, но нет пунктов списка или строк таблицы "
                             "со столбцом \"Вывод\"; опора не проверена"))
        if not found and not texts:
            empty.append(os.path.basename(f))
        for n, text in found:
            verdict, why = judge(text, grades, excerpts, known)
            count[verdict] += 1
            if why:
                rows.append((verdict, f"{os.path.basename(f)}:{n}", re.sub(r"\s+", " ", text)[:120].replace("|", "/"), why))
    print(f"# Опора выводов\n\nВыводов проверено: {sum(count.values())}. С опорой: {count['ок']}. Гипотез: {count['гипотеза']}. "
          f"Посмотреть глазами: {count['смотреть']}. Ошибок: {count['ошибка']}.")
    if empty:
        print("Выводов не найдено: " + ", ".join(empty))
    if rows:
        rows.sort(key=lambda r: r[0] != "ошибка")
        print("\n| Что | Где | Вывод | Почему |\n|---|---|---|---|")
        print("\n".join("| " + " | ".join(r) + " |" for r in rows))
    return 1 if count["ошибка"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
