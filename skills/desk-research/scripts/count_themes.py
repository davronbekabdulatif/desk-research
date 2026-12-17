"""Подсчет тем в отзывах и комментариях по разметке аналитика.

Курс предупреждает: частотность, посчитанную ИИ на глаз, проверять вручную [22 0:19:40]. Поэтому
модель только размечает каждый отзыв темами, а считает скрипт. Разметка лежит в
`Рабочие файлы/Разметка отзывов.md`, одна строка на пару "отзыв и тема":

| Отзыв | Бренд | Площадка | Тема | Тон |
|---|---|---|---|---|
| S310:45 | Бренд А | Uzum | слишком сладкий | минус |
| S310:45 | Бренд А | Uzum | цена | плюс |

"Отзыв" это номер сохраненной страницы и строка, где начинается отзыв. Если в одной строке текста
несколько отзывов, к ним добавляется порядковый номер: S310:45#1, S310:45#2. Тон: плюс, минус, нейтрально.
Таблиц в файле может быть несколько (разметку дописывали частями): считаются все.
Отзыв без темы записывается с темой "без темы", чтобы попасть в базу.
Бренд и тема сравниваются без учета регистра, лишних пробелов и "ё" ("Бренд А" и "бренд а", "Цена" и "цена"
считаются вместе), ссылка без пробелов ("S106: 13" и "S106:13" это один отзыв); в таблице стоит первое
написание, а о слитых написаниях скрипт предупреждает (аудит 15.12.2026, пункт 27: темы дробились,
база и доли выходили неверными).

Скрипт проверяет, что страница есть в `Источники/`, строка существует и не пустая, и печатает
таблицы по брендам: тема, упоминаний (разных отзывов), из них плюс, минус, нейтрально, база
(все размеченные отзывы бренда), доля. Числа из этих таблиц в файле аналитика помечаются
`[Р, Разметка отзывов]`.

Использование:
  python3 count_themes.py "<папка 2. Исследование>" ["<файл разметки>"]
Код выхода 1, если в разметке есть ссылки на отсутствующие страницы или строки.
"""
import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_structure import table_dicts  # noqa: E402
from dr_common import saved_pages  # noqa: E402

TONES = ("плюс", "минус", "нейтрально")


def key(s):
    return re.sub(r"\s+", " ", s.strip().lower().replace("ё", "е"))


def main(argv):
    if not argv or not os.path.isdir(argv[0]):
        print(__doc__)
        return 2
    research = argv[0]
    path = argv[1] if len(argv) > 1 else os.path.join(research, "Рабочие файлы", "Разметка отзывов.md")
    if not os.path.exists(path):
        print(f"Нет файла разметки: {path}")
        return 2
    pages = saved_pages(research)
    rows, chunk = [], []
    for line in open(path, encoding="utf8").read().splitlines() + [""]:
        if line.strip().startswith("|"):
            chunk.append(line)
        elif chunk:
            rows += table_dicts("\n".join(chunk))  # все таблицы файла, если разметку дописывали частями
            chunk = []
    errors, cache = [], {}
    by_brand = defaultdict(lambda: defaultdict(lambda: defaultdict(set)))
    base = defaultdict(set)
    names, spellings = {}, defaultdict(set)  # ключ -> первое написание; ключ -> все написания
    for n, r in enumerate(rows, 1):
        ref = r.get("отзыв", "")
        m = re.fullmatch(r"(S\d{2,4})\s*:\s*(\d+)\s*(#\s*\d+)?", ref.strip())
        if not m:
            errors.append(f"строка {n}: отзыв \"{ref}\" не в виде S123:45 или S123:45#2")
            continue
        sid, line = m.group(1), int(m.group(2))
        if sid not in pages:
            errors.append(f"строка {n}: нет сохраненной страницы {sid}")
            continue
        if sid not in cache:
            cache[sid] = open(pages[sid][0], encoding="utf8").read().splitlines()
        lines = cache[sid]
        if line < 1 or line > len(lines) or not lines[line - 1].strip():
            errors.append(f"строка {n}: в {sid} нет непустой строки {line}")
            continue
        tone = r.get("тон", "").lower()
        if tone not in TONES:
            errors.append(f"строка {n}: тон \"{r.get('тон', '')}\", нужен один из: {', '.join(TONES)}")
            continue
        ref = f"{sid}:{line}" + re.sub(r"\s", "", m.group(3) or "")
        brand_raw = re.sub(r"\s+", " ", r.get("бренд", "").strip()) or "без бренда"
        theme_raw = re.sub(r"\s+", " ", r.get("тема", "").strip()) or "без темы"
        brand, theme = key(brand_raw), (key(brand_raw), key(theme_raw))
        for k, raw in ((brand, brand_raw), (theme, theme_raw)):
            names.setdefault(k, raw)
            spellings[k].add(raw)
        base[brand].add(ref)
        by_brand[brand][theme][tone].add(ref)
    # без заголовков: вывод вставляется внутрь раздела "Подсчет по темам" как есть
    out = [f"Разметка: `{os.path.basename(path)}`, строк {len(rows)}.", ""]
    for brand in sorted(by_brand):
        b = len(base[brand])
        out += [f"**{names[brand]}: база {b} отзывов**", "",
                "| Тема | Упоминаний | Плюс | Минус | Нейтрально | База | Доля |", "|---|---|---|---|---|---|---|"]
        themes = sorted(by_brand[brand].items(), key=lambda kv: -len(set().union(*kv[1].values())))
        for theme, tones in themes:
            total = len(set().union(*tones.values()))
            out.append(f"| {names[theme]} | {total} | {len(tones['плюс'])} | {len(tones['минус'])} | {len(tones['нейтрально'])} "
                       f"| {b} | {round(100 * total / b) if b else 0}% |")
        out.append("")
    merged = {", ".join(f'"{x}"' for x in sorted(v)) for v in spellings.values() if len(v) > 1}
    if merged:
        out += ["**Написания посчитаны вместе** (привести разметку к одному написанию):", ""] + \
               [f"- {x}" for x in sorted(merged)] + [""]
    if errors:
        out += ["**Ошибки разметки** (исправить до переноса в файл):", ""] + [f"- {e}" for e in errors]
    print("\n".join(out))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
