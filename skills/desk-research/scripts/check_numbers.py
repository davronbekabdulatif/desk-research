"""Проверка цифр: каждая цифра факта найдена в сохраненном источнике или честно помечена.

Защита от главной ошибки ранних прогонов: цифра из пересказа ("64%", "97%") попадала в итог
без сверки с первоисточником. Скрипт не верит пометке "[Д]" на слово: он ищет саму цифру
в тексте источника, на который ссылается строка (для первоисточника с номером страницы
ищет на этой странице).

По каждой строке с цифрами:
- ок: все цифры найдены в источниках строки;
- не найдена: цифры нет в указанном источнике (или на указанной странице);
- нет источника: цифра без ссылки P/S и без пометки [Г] или [Р];
- источник отсутствует: ссылка на P/S, которого нет в папке исследования;
- нет пометки проверки / рынка: не хватает одной из двух осей пометок;
- гипотеза, расчет: не ошибка, выводятся списком для стратега;
- не сверено: цифра найдена в сохраненной выдержке поиска, но страница не открыта; не ошибка, списком;
- только на картинке: цифры нет в тексте страницы, но пометка "[Д, P01 стр. N, изображение]"
  и страница отрисована картинкой; не ошибка, выводится списком для сверки глазами.

В разделе "Ответ" ответа стратегу, полной версии и саммари цифра может стоять без пометок (так велит шаблон),
если то же число ниже в файле стоит в строке с пометкой и найдено в источнике этой строки; иначе ошибка
"цифра главного абзаца не подтверждена ниже".
Пропускаются заголовки, разделы "Журнал запросов", "Источники", "Строка покрытия" (название раздела
сравнивается целиком, допустимо уточнение после двоеточия или в скобках: "Источники роста" проверяется),
блоки кода и служебные строки таблиц. Цифры внутри адресов (http, https, www), имен файлов
с расширением (png, jpg, jpeg, webp, gif, pdf, md, mp4) и в ячейках столбцов "Адрес", "Файл",
"Превью" не проверяются; даты вида 15.12.2026 тоже. В разделе "Для дашборда" не проверяется
строка "Страна и год", в таблицах столбцы "Страна, год" и "Страна и год" (год кампании проверяется
в тексте разбора). В коротком списке примеров вводная часть и разделы "Для чего примеры",
"Как отбирали", "Пробелы" описывают сам отбор и не проверяются; цифры в таблицах кандидатов
и отброшенных нужны со ссылкой на S и найденными на странице, пометка рынка не нужна (страна в столбце).

Использование:
  python3 check_numbers.py "<папка 2. Исследование>" <файл или папка> [...]
Код выхода 1, если есть ошибки.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dr_common import (file_kind, NO_FACTS, Sources, VERIFY_RE, MARKET_RE, numbers_in, number_groups, refs, strip_marks,  # noqa: E402
                       md_files, code_blocks_removed, head_is)

SKIP_SECTIONS = ("журнал запросов", "источники", "строка покрытия", "таблица источников", "площадки", "посмотреть самому",
                 "подсчет по темам",  # вывод count_themes.py: числа проверяет он сам по разметке
                 "что осталось выяснить")
# условие опровержения и состояние черновика говорят о будущих данных, а не о фактах источника
# в итоговых файлах вопросы и пробелы говорят о том, чего нет; вводная часть до первого раздела описывает задачу
FINAL_KINDS = ("полная версия", "саммари", "ответ")
FINAL_SKIP = ("заказ", "пробелы", "вопросы клиенту", "вопросы следующему этапу")
EXAMPLE_SKIP = ("ссылки", "насколько можно верить", "пробелы")  # годы материалов и пересказ того, что уже проверено выше
SKIP_LINE = re.compile(r"^(?:[-*]\s*)?\**(?:Состояние|Что опровергнет):")
SHORTLIST_SKIP = ("для чего примеры", "как отбирали", "пробелы")  # счет просмотренного и отобранного самим агентом
SKIP_COLUMNS = ("адрес", "файл", "превью", "страна, год", "страна и год")  # адреса, имена файлов и год примера, а не цифры факта
SEP_RE = re.compile(r"\|?[\s:|-]+\|?")


def cells(s):
    return [c.strip() for c in re.sub(r"^\||\|$", "", s.strip()).split("|")]


def check_file(path, src):
    text = code_blocks_removed(open(path, encoding="utf8").read())
    errors, notes, ok = [], [], 0
    verified = set()  # числа строк, найденные в своих источниках: ими подтверждается раздел "Ответ"
    answer = []  # строки раздела "Ответ" итоговых файлов без пометок: проверяются в конце
    section = ""
    final, started = file_kind(path) in FINAL_KINDS, False
    example = file_kind(path) == "разбор примера"
    shortlist = file_kind(path) == "короткий список"
    lines = text.splitlines()
    head = None  # заголовки столбцов текущей таблицы
    for n, line in enumerate(lines, 1):
        s = line.strip()
        if s.startswith("#"):
            section = s.lstrip("#").strip().lower()
            started = started or s.startswith("## ")
            continue
        if not s.startswith("|"):
            head = None
        elif n < len(lines) and SEP_RE.fullmatch(lines[n].strip()) and "-" in lines[n]:
            head = [c.lower().replace("ё", "е") for c in cells(s)]
            continue  # шапка таблицы
        if not s or s.startswith("<!--") or SEP_RE.fullmatch(s) or SKIP_LINE.match(s):
            continue
        if shortlist and (not started or head_is(section, SHORTLIST_SKIP)):
            continue
        if s.startswith("|") and head:
            row = cells(s)
            if head_is(section, "для дашборда") and head[0] == "поле" and row[0].lower().startswith("страна и год"):
                continue
            if any(h.startswith(SKIP_COLUMNS) for h in head):
                s = "| " + " | ".join("" if i < len(head) and head[i].startswith(SKIP_COLUMNS) else c
                                      for i, c in enumerate(row)) + " |"
        if head_is(section, SKIP_SECTIONS):
            continue
        if example and head_is(section, EXAMPLE_SKIP):
            continue
        if final and (not started or head_is(section, FINAL_SKIP)):
            continue
        groups = number_groups(strip_marks(s))
        nums = {sorted(g, key=len)[0] for g in groups}  # одна запись на число для вывода
        if not groups:
            continue
        v = VERIFY_RE.search(s)
        if final and head_is(section, "ответ") and not v:
            # шаблон: главный абзац без пометок внутри фраз; его цифры должны стоять ниже с пометкой и источником
            answer.append((n, s, groups))
            continue
        kind = v.group(1) if v else None
        where = f"{os.path.basename(path)}:{n}"
        short = s[:140]
        if not MARKET_RE.search(s) and not shortlist:  # в коротком списке страна в своем столбце
            errors.append((where, "нет пометки рынка", short))
        if kind == "Г":
            notes.append((where, "гипотеза", short))
            continue
        rs = refs(s, src)
        if kind == "Р":
            lost = [r for r, _ in rs if not src.has(r)]
            if lost:
                errors.append((where, "источник отсутствует: " + ", ".join(lost), short))
            else:
                notes.append((where, "расчет", short))
            continue
        if not kind:
            errors.append((where, "нет пометки проверки", short))
        if not rs:
            errors.append((where, "нет источника у цифр " + ", ".join(sorted(nums)), short))
            continue
        lost = [r for r, _ in rs if not src.has(r)]
        if lost:
            errors.append((where, "источник отсутствует: " + ", ".join(lost), short))
        found = set()
        for r, page in rs:
            if src.has(r):
                found |= numbers_in(src.page(r, page), words=True)
        miss = sorted({sorted(g, key=len)[0] for g in groups if not g & found})
        if miss and v and "изображение" in v.group(0) and any(src.is_picture(r, p) for r, p in rs):
            pages = ", ".join(f"{r} стр. {p}" for r, p in rs if p)
            notes.append((where, f"только на картинке {pages}, сверить глазами: " + ", ".join(miss), short))
        elif miss:
            pages = ", ".join(f"{r}" + (f" стр. {p}" if p else "") for r, p in rs)
            errors.append((where, f"не найдена в {pages}: " + ", ".join(miss), short))
        else:
            ok += 1
            if kind != "не сверено":
                verified |= set().union(*groups)
            if kind == "не сверено":
                notes.append((where, "не сверено: выдержка поиска, страница не открыта", short))
    for n, s, groups in answer:
        miss = sorted({sorted(g, key=len)[0] for g in groups if not g & verified})
        where = f"{os.path.basename(path)}:{n}"
        if miss:
            errors.append((where, "цифра главного абзаца не подтверждена ниже (нужна строка с пометкой и найденным "
                                  "источником): " + ", ".join(miss), s[:140]))
        else:
            ok += 1
    return errors, notes, ok


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    src = Sources(argv[0])
    all_err, all_notes, total_ok = [], [], 0
    for f in md_files(argv[1:]):
        if file_kind(f) in NO_FACTS:
            continue  # каталог кандидатов и план не содержат фактов
        e, nt, ok = check_file(f, src)
        all_err += e
        all_notes += nt
        total_ok += ok
    out = ["# Проверка цифр", ""]
    if src.missing_counter:
        out.append("Внимание: нет `Первоисточники/Конвертировано/_счётчик.json`, ссылки P не проверяются.\n")
    out.append(f"Строк с цифрами сверено: {total_ok}. Ошибок: {len(all_err)}. "
               f"Гипотез и расчетов: {len(all_notes)}.\n")
    if all_err:
        out += ["## Ошибки", "", "| Где | Что | Строка |", "|---|---|---|"]
        out += [f"| {w} | {k} | {s.replace('|', '/')} |" for w, k, s in all_err]
        out.append("")
    if all_notes:
        out += ["## Гипотезы и расчеты (не ошибка, посмотреть)", "", "| Где | Что | Строка |", "|---|---|---|"]
        out += [f"| {w} | {k} | {s.replace('|', '/')} |" for w, k, s in all_notes]
    print("\n".join(out))
    return 1 if all_err else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
