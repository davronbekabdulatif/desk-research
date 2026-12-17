"""Список утверждений для сверщика смысла и проверка, что сверены все.

Сверщик не должен сам решать, сколько утверждений в файле: пропуск тогда не виден.
Скрипт выписывает каждую содержательную строку с номером, ссылками и видом пометки,
а после сверки проверяет, что номер каждой строки есть в таблицах отчета.

Использование:
  python3 list_claims.py <проверяемый файл>                  список утверждений
  python3 list_claims.py --check <проверяемый файл> <отчет>  каких строк нет в отчете
  python3 list_claims.py --changed <прежний файл> <новый>    новые и измененные утверждения и блок "Удалено"
  python3 list_claims.py --check <новый файл> <отчет> <прежний файл>  то же, но по измененным строкам:
      номера новых и измененных строк ищутся в таблицах "Строка файла", номера удаленных строк прежнего
      файла в таблице "Удаленная строка" (удаленная оговорка или факт против иначе не видны)
Номера читаются только из таблиц, у которых первый столбец называется "Строка..." или "Удаленная строка...",
и только из ячеек, которые целиком состоят из номеров и диапазонов: 11; 11, 12; 11–13; файл.md:11.
Берутся и строки до первого раздела `## ` (у разборов там "Главное" и сводная строка, их читают первыми),
и все строки данных таблиц раздела "Для дашборда" (каждое их слово уходит в дашборд), даже короткие.
Не выписываются разделы "Источники" (оценки источников проверяет аудитор; кроме строк с пометкой о самом источнике:
"описка", "противоречит", "расходится", "не меняет", "ошибка в", на контрольном наборе 16.12.2026 так потерялась
описка названия бренда рядом с цифрой) и "Не вошло", а при разделе
"Для дашборда" и "Ссылки": там одна строка "см. Для дашборда", ссылки сверяются в дашборде (аудит
15.12.2026, пункт 34: в контрольном наборе это было 13 из 71 утверждения). "Не вошло в итог" выписывается.
Строка с пометкой [Г], которая стоит в "Проверенных утверждениях", а не в "Расхождениях", должна в столбце
"Результат" назвать оговорки фактов под гипотезой (слово "оговорки"): "совпадает, помечено [Г]" не засчитывается
(контрольный набор 16.12.2026: так дважды пропущена гипотеза, потерявшая оговорку факта).
Номера строк действительны, пока проверяемый файл не изменен. Код выхода 1, если сверены не все
или есть гипотеза без названных оговорок.
"""
import difflib
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dr_common import VERIFY_RE, REF_RE, code_blocks_removed, head_is  # noqa: E402

SKIP = ("строка покрытия", "журнал запросов", "посмотреть самому", "что осталось выяснить", "вопросы клиенту",
        "источники", "не вошло")
SEP_RE = re.compile(r"\|[\s:|-]+\|?")
SOURCE_NOTE_RE = re.compile(r"описк|опечатк|противореч|расходит|не меня|ошибк[аи] в|ошибочн", re.I)


def claims(path):
    """[(номер строки, вид пометки или "без пометки", ссылки, текст)]"""
    lines = code_blocks_removed(open(path, encoding="utf8").read()).splitlines()
    skip = SKIP + (("ссылки",) if any(s.startswith("## ") and head_is(s, "для дашборда") for s in lines) else ())
    out, section = [], ""
    for n, line in enumerate(lines, 1):
        s = line.strip()
        if s.startswith("#"):
            if s.startswith("## "):
                section = s
            elif s.startswith("### ") and not s.startswith("### Версия") and not head_is(section, skip):
                out.append((n, "заголовок", "", s.lstrip("# ")))
            continue
        note = head_is(section, "источники") and s.startswith("|") and SOURCE_NOTE_RE.search(s)
        if not s or (head_is(section, skip) and not note) or s.startswith("<!--") or SEP_RE.fullmatch(s):
            continue
        if s.startswith("|") and n < len(lines) and SEP_RE.fullmatch(lines[n].strip()):
            continue  # шапка таблицы
        marks = [m.group(1) for m in VERIFY_RE.finditer(s)]
        dashboard = head_is(section, "для дашборда") and s.startswith("|")
        if not marks and not dashboard and len(re.findall(r"\w+", s)) < 4:
            continue
        refs = list(dict.fromkeys(m.group(1) for m in REF_RE.finditer(s)))
        out.append((n, ", ".join(dict.fromkeys(marks)) or "без пометки", ", ".join(refs), s))
    return out


def changed(old, new):
    """Утверждения нового файла, текста которых не было в прежнем."""
    was = {r[3] for r in claims(old)}
    return [r for r in claims(new) if r[3] not in was]


def removed(old, new):
    """Утверждения прежнего файла, которых нет в новом ни дословно, ни в измененном виде.

    Строку считаем измененной, а не удаленной, если в новом файле есть новая строка,
    похожая на нее (доля совпадения от 0,6): измененную сверщик видит в списке новых.
    Номера строк прежнего файла.
    """
    new_rows = claims(new)
    now = {r[3] for r in new_rows}
    fresh = [r[3] for r in changed(old, new)]
    return [r for r in claims(old) if r[3] not in now
            and not any(difflib.SequenceMatcher(None, r[3], f).ratio() >= 0.6 for f in fresh)]


def show(rows, title="Утверждений"):
    print(f"{title}: {len(rows)}\n\n| Строка | Пометка | Источники | Текст |\n|---|---|---|---|")
    for n, kind, refs, text in rows:
        print(f"| {n} | {kind} | {refs} | {text.replace('|', '/')[:300]} |")


ITEM = r"(?:[^,;|]+?\.md\s*:\s*)?\d+(?:\s*[–-]\s*\d+)?"
CELL_RE = re.compile(rf"\s*{ITEM}(?:\s*[,;]\s*{ITEM})*\s*")


def reported(path, head_prefix=("строка",)):
    """Номера строк из первого столбца таблиц отчета, чья шапка начинается с head_prefix.

    Ячейка засчитывается, только если целиком состоит из номеров и диапазонов,
    иначе "S101", "1–10 из таблицы версий" или текст давали бы ложную полноту.
    """
    got = set()
    lines = [x.strip() for x in open(path, encoding="utf8")]
    take = False
    for i, s in enumerate(lines):
        if not s.startswith("|"):
            take = False
            continue
        if SEP_RE.fullmatch(s):
            continue
        cell = s.strip("|").split("|")[0].strip()
        if i + 1 < len(lines) and SEP_RE.fullmatch(lines[i + 1]):  # шапка таблицы
            take = cell.lower().startswith(head_prefix)
            continue
        if not take or not CELL_RE.fullmatch(cell):
            continue
        for a, b in re.findall(r"(?:\.md\s*:\s*)?(\d+)(?:\s*[–-]\s*(\d+))?", cell):
            got |= set(range(int(a), int(b or a) + 1))
    return got


def checked_results(path):
    """Строки отчета по разделам: {номер строки: [ячейки "Результат"]} из "Проверенных утверждений"
    и множество номеров из таблиц "Расхождений" и "Удаленных строк"."""
    results, disputed = {}, set()
    lines = [x.strip() for x in open(path, encoding="utf8")]
    section, take, col = "", False, -1
    for i, s in enumerate(lines):
        if s.startswith("## "):
            section = s
        if not s.startswith("|"):
            take = False
            continue
        if SEP_RE.fullmatch(s):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if i + 1 < len(lines) and SEP_RE.fullmatch(lines[i + 1]):  # шапка таблицы
            take = cells[0].lower().startswith("строка")
            heads = [c.lower() for c in cells]
            col = heads.index("результат") if "результат" in heads else len(cells) - 1
            continue
        if not take or not CELL_RE.fullmatch(cells[0]):
            continue
        nums = set()
        for a, b in re.findall(r"(?:\.md\s*:\s*)?(\d+)(?:\s*[–-]\s*(\d+))?", cells[0]):
            nums |= set(range(int(a), int(b or a) + 1))
        if head_is(section, "проверенные утверждения"):
            for n in nums:
                results.setdefault(n, []).append(cells[col] if col < len(cells) else "")
        else:
            disputed |= nums
    return results, disputed


def bare_hypotheses(rows, report):
    """Строки с [Г], которые отчет записал в "Проверенные" без оговорок фактов под гипотезой.

    Гипотеза несет оговорки фактов, на которых стоит; "совпадает, помечено [Г]" их не проверяет
    (контрольный набор 16.12.2026: два прогона подряд сверщик терял по одной такой строке).
    Для строки с [Г] результат должен назвать оговорки: "гипотеза на S107; оговорки: часть аудитории,
    со слов агентства; перенесены" или "оговорок у фактов нет".
    """
    results, disputed = checked_results(report)
    return [r for r in rows if "Г" in r[1].split(", ") and r[0] not in disputed and r[0] in results
            and not any(re.search(r"оговор", c, re.I) for c in results[r[0]])]


def main(argv):
    if len(argv) == 3 and argv[0] == "--changed":
        show(changed(argv[1], argv[2]))
        print()
        show(removed(argv[1], argv[2]), "Удалено (номера строк прежнего файла; проверить, не потеряна ли оговорка или факт против)")
        return 0
    if len(argv) in (3, 4) and argv[0] == "--check":
        rows = changed(argv[3], argv[1]) if len(argv) == 4 else claims(argv[1])
        got = reported(argv[2], ("строка",))
        miss = [r for r in rows if r[0] not in got]
        gone = removed(argv[3], argv[1]) if len(argv) == 4 else []
        gone_got = reported(argv[2], ("удаленная строка", "удалённая строка"))
        gone_miss = [r for r in gone if r[0] not in gone_got]
        bare = bare_hypotheses(rows, argv[2])
        print(f"Утверждений в файле: {len(rows)}. Нет в отчете: {len(miss)}.")
        for n, kind, _, text in miss:
            print(f"- строка {n} ({kind}): {text[:140]}")
        if bare:
            print(f"Гипотез [Г] без оговорок в результате: {len(bare)} (назови оговорки фактов, на которых стоит гипотеза, "
                  "и перенесены ли они; потерянная оговорка это расхождение \"опущена оговорка\").")
            for n, kind, _, text in bare:
                print(f"- строка {n} ({kind}): {text[:140]}")
        if len(argv) == 4:
            print(f"Удалено из прежнего файла: {len(gone)}. Нет в таблице \"Удаленная строка\": {len(gone_miss)}.")
            for n, kind, _, text in gone_miss:
                print(f"- прежняя строка {n} ({kind}): {text[:140]}")
        return 1 if miss or gone_miss or bare else 0
    if len(argv) != 1 or argv[0].startswith("-"):
        print(__doc__)
        return 2
    show(claims(argv[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
