"""Структура файлов агентов и строки покрытия.

Ловит агента, который прочитал половину, не завел журнал или сослался на страницу,
которую не сохранил. Тип файла берется из первой строки `<!-- тип: … -->`
(см. `шаблоны/Соглашения о файлах.md`).

Проверки:
- есть все обязательные разделы своего типа (заголовок начинается с названия, нумерация не важна);
- есть раздел "Строка покрытия"; в нем каждое "прочитано A из B" с A = B;
- у исследователя и сборщика: число запросов в строке покрытия равно числу строк журнала,
  число источников в строке покрытия равно числу S в разделе "Источники";
- у аналитика (в разделе "Журнал запросов" названы файлы сбора): "прочитано N из N страниц сбора"
  совпадает с числом страниц в таблицах этих файлов, кроме оценки В;
- разбор примера: у каждого этапа позиционирования есть период и причина смены, есть ссылки, в бизнес-результате
  названа связь с позиционированием или сказано "не найдены";
- каждая ссылка S и P в файле есть в папке исследования;
- план: у каждого вопроса заполнено, какой ответ изменит выбор, и названо решение из раздела "Решения";
- черновик ответа: не меньше двух версий, у каждой есть доводы за и против и условие опровержения;
- реестр: оценка А или Б (в разделе "Отклонено" В) кириллицей и причина;
- ответ стратегу: длина не больше предела формы; с разделом "Примеры" предел
  max(предел формы, 3000 + 1500 × число строк данных первой таблицы раздела);
  строка "Предел ответа: N знаков" в карточке заказа (решение стратега) заменяет расчет; в форме "вопросы"
  у каждой строки таблицы "Ответы на вопросы" заполнены вопрос, ответ, на чем стоит, уверенность, что изменит ответ;
- карточка заказа типа "вопросы": раздел "Вопросы" с таблицей до семи строк, у каждого вопроса заполнены
  "Какой ответ изменит решение" и "Достаточное доказательство".

Использование:
  python3 check_structure.py "<папка 2. Исследование>" <файл или папка> [...]
Файлы без строки типа пропускаются (выводятся списком). Код выхода 1 при ошибках.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dr_common import Sources, REF_RE, md_files, code_blocks_removed, head_is, refs  # noqa: E402

LINKS = ["Глобальный контекст", "Локальный контекст", "Рынок и категория", "Культурный контекст",
         "Конкуренты", "Потребитель", "Мы сами"]
REQUIRED = {
    "план": ["Задача и тип стратегии", "Решения", "Вопросы", "Направления", "Первоисточники",
             "Рынки-аналоги", "Пределы поиска", "Не исследуем", "Запретные слова и темы", "Строка покрытия"],
    "черновик ответа": ["Ответ сейчас", "Версии", "Сравнение версий", "Противоречия", "Что изменилось", "Что осталось выяснить",
                        "Посмотреть самому", "Строка покрытия"],
    "реестр": ["Источники", "Один первоисточник", "Надежно, но не меняет ответ", "Отклонено", "Строка покрытия"],
    "синтез первоисточника": ["Шапка", "Главное", "Конспект по страницам", "Стратегия клиента его словами",
                              "Словарь языка клиента", "Цифры для итога", "Ограничения",
                              "Отрицательные находки", "Строка покрытия"],
    "сбор": ["Находки по вопросам", "Расхождения", "Проверка версий", "Пробелы", "Источники", "Журнал запросов",
             "Строка покрытия"],
    "направление": ["Ключевые выводы", "Факты", "Противоречия", "Пробелы", "Источники",
                    "Журнал запросов", "Строка покрытия"],
    "соцсети": ["Ключевые выводы", "Живые слова", "Площадки", "Пробелы", "Источники",
                "Журнал запросов", "Строка покрытия"],
    "кандидаты": ["Кандидаты", "Отброшено", "Пробелы", "Источники", "Журнал запросов", "Строка покрытия"],
    "аудит": ["Итог", "По направлениям", "Подмена рынка", "Одиночные источники", "Противоречия",
              "Задания на доисследование", "Строка покрытия"],
    "сверка смысла": ["Итог", "Расхождения", "Выводы и версии", "Проверенные утверждения", "Строка покрытия"],
    "полная версия": ["Ответ", "Версии"] + LINKS + ["Таблица сведения", "Таблица расхождений", "Что это значит для стратегии",
                              "Пробелы", "Строка покрытия"],
    "саммари": ["Ответ"] + LINKS + ["Что это значит для стратегии", "Что может изменить ответ", "Вопросы клиенту"],
}
EXAMPLE_HEADS = ["Ситуация и барьер", "Идея", "Как менялось позиционирование", "Как провели идею", "Бизнес-результат",
                 "Что взять", "Ссылки", "Насколько можно верить", "Противоречия", "Пробелы", "Источники", "Строка покрытия"]
REQUIRED["разбор примера"] = EXAMPLE_HEADS
REQUIRED["ответ"] = ["Заказ", "Ответ", "Решения", "На что посмотреть", "Что открыто и что занято", "Что может это изменить",
                     "Строка покрытия"]
REQUIRED["короткий список"] = ["Для чего примеры", "Как отбирали", "Кандидаты", "Отброшено", "Журнал запросов", "Строка покрытия"]
REQUIRED["заказ"] = ["Заказ", "Что стратег уже знает и чего ожидает", "Тип исследования", "Рамки", "Что считать результатом",
                     "Доступы", "Объем", "Форма ответа", "Остановки", "Допущения", "Не делаем", "Запретные слова",
                     "Строка покрытия"]
REQUIRED["карточка конкурента"] = ["Главное", "Кто это", "Позиционирование", "Сегменты и аудитория", "Продукт и запуски",
                                   "Коммуникация", "Цены и каналы", "Что видят покупатели", "Что это значит для нас",
                                   "Противоречия", "Пробелы", "Не вошло", "Источники", "Журнал запросов", "Строка покрытия"]
# Разбор примера не о позиционировании (активация, digital, запуск, кампания): второй строкой <!-- предмет: … -->
EXAMPLE_OTHER_HEADS = ["Ситуация и задача", "Идея", "Как это работает", "Как провели", "Результат", "Что взять", "Ссылки",
                       "Насколько можно верить", "Противоречия", "Пробелы", "Источники", "Строка покрытия"]
# Ответ стратегу: форма по типу заказа, строкой <!-- форма: примеры, отзывы -->; без строки "стратегия"
ANSWER_COMMON = ["Заказ", "Ответ", "Что может это изменить", "Строка покрытия"]
ANSWER_FORMS = {
    "стратегия": ["Решения", "На что посмотреть", "Что открыто и что занято"],
    "примеры": ["Примеры", "Что взять"],
    "конкуренты": ["Матрица конкурентов", "Что занято и что свободно"],
    "отзывы": ["Что говорят", "Напряжения", "Кандидаты в инсайт"],
    "тренды": ["Что важно для заказа"],
    "рынок": ["Оценка"],
    "вопросы": ["Ответы на вопросы", "Что из этого следует"],
}
QUESTION_COLS = ("вопрос", "ответ", "на чем стоит", "уверенность", "что изменит ответ")
CARD_QUESTION_COLS = ("вопрос", "какой ответ изменит решение", "достаточное доказательство")
SEARCHERS = ("направление", "соцсети", "кандидаты", "сбор")
COLLECT_RE = re.compile(r"Сбор/[^\n|`\"]+?\.md")


def norm_head(h):
    h = h.lstrip("#").strip()
    h = re.sub(r"^\d+(?:\.\d+)*[.)]?\s*", "", h)
    return h.lower().replace("ё", "е")


def sections(text):
    out, cur = {}, None
    for line in text.splitlines():
        if re.match(r"^#{2,4}\s", line):
            cur = norm_head(line)
            out.setdefault(cur, [])
        elif cur is not None:
            out[cur].append(line)
    return out


def find_section(secs, name):
    """Тело раздела с этим названием целиком (допустимо уточнение после двоеточия или в скобках)."""
    for h, body in secs.items():
        if head_is(h, name):
            return "\n".join(body)
    return None


def table_rows(body):
    rows = []
    for s in (body or "").splitlines():
        s = s.strip()
        if s.startswith("|") and not re.fullmatch(r"\|[\s:|-]+\|?", s):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if cells and cells[0].lower() in ("№", "n", "#", "id", "источник"):
                continue
            rows.append(cells)
    return rows


def table_dicts(body):
    """Строки первой таблицы раздела как словари "заголовок столбца: ячейка"; пустые строки шаблона пропускаются."""
    head, out = None, []
    for s in (body or "").splitlines():
        s = s.strip()
        if not s.startswith("|"):
            if head:
                break
            continue
        if re.fullmatch(r"\|[\s:|-]+\|?", s) and "-" in s:
            continue
        cells = [c.strip() for c in re.sub(r"^\||\|$", "", s).split("|")]
        if head is None:
            head = [c.lower().replace("ё", "е") for c in cells]
        elif any(cells):
            out.append(dict(zip(head, cells + [""] * len(head))))
    return out


def plain(s):
    return re.sub(r"[\"*`]", "", s).strip().lower().replace("ё", "е")


def check_plan(secs, name):
    err = []
    decisions = {plain(r.get("решение", "")) for r in table_dicts(find_section(secs, "Решения"))} - {""}
    if not decisions:
        err.append((name, "в разделе \"Решения\" нет ни одного решения"))
    questions = table_dicts(find_section(secs, "Вопросы"))
    if not questions:
        err.append((name, "в разделе \"Вопросы\" нет ни одного вопроса"))
    for q in questions:
        short = q.get("вопрос", "")[:60]
        if not q.get("какой ответ изменит выбор"):
            err.append((name, f"у вопроса \"{short}\" не записано, какой ответ изменит выбор"))
        named = plain(q.get("решение", ""))
        if not named or not any(d in named for d in decisions):
            err.append((name, f"вопрос \"{short}\" не связан с решением из раздела \"Решения\""))
    return err


def check_draft(text, name):
    parts = re.split(r"(?m)^### +(?=Версия)", text)[1:]
    err = []
    if len(parts) < 2:
        err.append((name, f"версий ответа {len(parts)}, нужно не меньше двух"))
    for p in parts:
        title, body = p.split("\n", 1) if "\n" in p else (p, "")
        body = re.split(r"(?m)^## ", body)[0]
        for label in ("Доводы за", "Доводы против", "Что опровергнет"):
            m = re.search(rf"{label}:?\**:?(.*?)(?=\n(?:[-*] )?\*\*|\Z)", body, re.S)
            if not m or not m.group(1).strip():
                err.append((name, f"{title.strip()}: не заполнено \"{label}\""))
    return err


def check_example(secs, name):
    err = []
    stages = table_dicts(find_section(secs, "Как менялось позиционирование"))
    if not stages:
        err.append((name, "нет ни одного этапа позиционирования"))
    for r in stages:
        what = r.get("позиционирование", "")[:50]
        if not re.search(r"\d{4}", r.get("период", "")):
            err.append((name, f"у этапа \"{what}\" нет периода с годом"))
        if not r.get("почему сменили или оставили"):
            err.append((name, f"у этапа \"{what}\" не записано, почему сменили (или \"причина не найдена\")"))
    result = find_section(secs, "Бизнес-результат") or ""
    rows = table_dicts(result)
    if not rows and not re.search(r"не найден", result, re.I):
        err.append((name, "в бизнес-результате нет показателей и не сказано, что они не найдены"))
    for r in rows:
        if not re.match(r"(измерена|вероятна|не доказана)", r.get("связь с позиционированием", ""), re.I):
            err.append((name, f"у показателя \"{r.get('показатель', '')[:50]}\" не указана связь с позиционированием"))
    if not has_links(secs):
        err.append((name, "нет ссылок на материалы (ни в \"Ссылки\", ни в \"Для дашборда\")"))
    return err


def has_links(secs):
    """Ссылки на материалы лежат в "Ссылки" или, при дашборде, в "Для дашборда" (тогда в "Ссылки" строка "см. Для дашборда")."""
    return any(re.search(r"https?://", find_section(secs, s) or "") for s in ("Ссылки", "Для дашборда"))


def check_example_other(secs, name):
    err = []
    result = find_section(secs, "Результат") or ""
    rows = table_dicts(result)
    if not rows and not re.search(r"не найден", result, re.I):
        err.append((name, "в результате нет показателей и не сказано, что они не найдены"))
    for r in rows:
        link = next((v for k, v in r.items() if k.startswith("связь с")), "")
        if not re.match(r"(измерена|вероятна|не доказана)", link, re.I):
            err.append((name, f"у показателя \"{r.get('показатель', '')[:50]}\" не указана связь с идеей"))
        if not r.get("кто посчитал"):
            err.append((name, f"у показателя \"{r.get('показатель', '')[:50]}\" не указано, кто посчитал"))
    if not has_links(secs):
        err.append((name, "нет ссылок на материалы (ни в \"Ссылки\", ни в \"Для дашборда\")"))
    return err


def check_registry(secs, name):
    err = []
    for section, col, allowed in (("Источники", "причина оценки", ("А", "Б")), ("Отклонено", "причина", ("В",))):
        for r in table_dicts(find_section(secs, section)):
            who = r.get("источник") or r.get("источник или адрес") or "?"
            if r.get("оценка") not in allowed:
                err.append((name, f"{section}, {who}: оценка \"{r.get('оценка', '')}\", нужна {' или '.join(allowed)} кириллицей"))
            if not r.get(col):
                err.append((name, f"{section}, {who}: нет причины оценки"))
    return err


def collected(files, research_dir):
    """Сохраненные страницы из таблиц файлов сбора, кроме отклоненных; и каких файлов нет."""
    ids, lost = set(), []
    for f in files:
        p = os.path.join(research_dir, f)
        if not os.path.exists(p):
            lost.append(f)
            continue
        secs = sections(code_blocks_removed(open(p, encoding="utf8").read()))
        for r in table_dicts(find_section(secs, "Источники")):
            if r.get("оценка") != "В":
                ids |= set(re.findall(r"\bS\d{2,4}\b", r.get("источник", "")))
    return ids, lost


def card_limit(text):
    """Предел ответа из строки карточки "Предел ответа: 12 500 знаков" / "12 тыс. знаков" / "по умолчанию".

    Число знаков (int); None, если строки нет или стоит "по умолчанию"; текст ошибки, если значение не распознано.
    """
    m = re.search(r"(?m)^[-*\s]*Предел ответа:\s*(.*)$", text)
    if not m:
        return None
    v = m.group(1).strip().lower().replace("\u00a0", " ")
    if not v or v.startswith(("по умолчанию", "{")):
        return None
    mm = re.match(r"(\d+(?:[ ,.]\d+)*)\s*(тыс\.?|тысяч\w*|k)?", v)
    if not mm:
        return f"предел ответа в карточке не распознан: \"{m.group(1).strip()[:40]}\" (нужно \"12 500 знаков\" или \"12 тыс. знаков\")"
    num = mm.group(1)
    if mm.group(2):
        return int(round(float(re.sub(r"\s", "", num).replace(",", ".")) * 1000))
    return int(re.sub(r"\D", "", num))


def check_file(path, src):
    raw = open(path, encoding="utf8").read()
    m = re.match(r"\s*<!--\s*тип:\s*([^>]+?)\s*-->", raw)
    if not m:
        return None, []
    kind = m.group(1).strip().lower()
    text = code_blocks_removed(raw)
    secs = sections(text)
    name = os.path.basename(path)
    err = []
    if kind not in REQUIRED:
        return kind, [(name, f"неизвестный тип файла: {kind}")]
    subject = (re.search(r"<!--\s*предмет:\s*([^>]+?)\s*-->", raw[:600]) or [None, "позиционирование"])[1].strip().lower()
    forms = [f.strip().lower() for f in
             (re.search(r"<!--\s*форма:\s*([^>]+?)\s*-->", raw[:600]) or [None, "стратегия"])[1].split(",") if f.strip()]
    required = REQUIRED[kind]
    if kind == "разбор примера" and subject != "позиционирование":
        required = EXAMPLE_OTHER_HEADS
    if kind == "ответ":
        unknown = [f for f in forms if f not in ANSWER_FORMS]
        err += [(name, f"неизвестная форма ответа: {f}") for f in unknown]
        required = ANSWER_COMMON + [h for f in forms if f in ANSWER_FORMS for h in ANSWER_FORMS[f]]
    for req in required:
        if find_section(secs, req) is None:
            err.append((name, f"нет раздела \"{req}\""))
    if kind == "план":
        err += check_plan(secs, name)
    elif kind == "черновик ответа":
        err += check_draft(text, name)
    elif kind == "реестр":
        err += check_registry(secs, name)
    elif kind == "разбор примера" and subject == "позиционирование":
        err += check_example(secs, name)
    elif kind == "разбор примера":
        err += check_example_other(secs, name)
    elif kind == "заказ" and re.search(r"\bвопрос", plain(find_section(secs, "Тип исследования") or "").split(".")[0]):
        # тип "вопросы": вопросы утверждает стратег на остановке "Заказ", у каждого критерий и доказательство
        rows = table_dicts(find_section(secs, "Вопросы"))
        if not rows:
            err.append((name, "тип \"вопросы\", но нет раздела \"Вопросы\" с таблицей"))
        elif len(rows) > 7:
            err.append((name, f"вопросов {len(rows)}, больше семи: разделить заказ или перенести часть в \"Не делаем\""))
        for r in rows:
            for col in CARD_QUESTION_COLS:
                if not r.get(col):
                    err.append((name, f"вопрос \"{r.get('вопрос', '')[:50]}\": не заполнено \"{col}\""))
    elif kind == "ответ":
        if "стратегия" in forms:
            rows = table_dicts(find_section(secs, "Решения"))
            if not 3 <= len(rows) <= 5:
                err.append((name, f"решений {len(rows)}, нужно от трех до пяти"))
            for r in rows:
                for col in ("что предлагаем", "вместо чего", "самый сильный довод"):
                    if not r.get(col):
                        err.append((name, f"решение \"{r.get('решение', '')[:50]}\": не заполнено \"{col}\""))
        if "вопросы" in forms:
            # тип "вопросы": по строке на вопрос карточки заказа, все столбцы заполнены
            rows = table_dicts(find_section(secs, "Ответы на вопросы"))
            if not rows:
                err.append((name, "в разделе \"Ответы на вопросы\" нет таблицы с вопросами"))
            for r in rows:
                for col in QUESTION_COLS:
                    if not r.get(col):
                        err.append((name, f"вопрос \"{r.get('вопрос', '')[:50]}\": не заполнено \"{col}\""))
        limit = 7000 + 3000 * (len(forms) - 1) + (3000 if "примеры" in forms or "конкуренты" in forms else 0)
        how = f"{limit // 1000} тыс. для формы {', '.join(forms)}"
        examples = find_section(secs, "Примеры")
        if examples is not None:
            # с разделом "Примеры" предел растет с числом разборов: 3000 + 1500 знаков на строку первой таблицы
            n = len(table_dicts(examples))
            by_rows = 3000 + 1500 * n
            how = f"max({limit}, 3000 + 1500 × {n} строк таблицы \"Примеры\" = {by_rows}) = {max(limit, by_rows)}"
            limit = max(limit, by_rows)
        card = os.path.join(src.dir, "Рабочие файлы", "Карточка заказа.md")
        if os.path.isfile(card):
            # предел, который стратег сам назначил в карточке заказа, сильнее предела по умолчанию
            got = card_limit(open(card, encoding="utf8").read())
            if isinstance(got, int):
                limit, how = got, f"{got} по карточке заказа (решение стратега)"
            elif got:
                err.append(("Карточка заказа.md", got))
        if len(text) > limit:
            err.append((name, f"ответ длинный: {len(text)} знаков, предел {how}"))
    rows_ins = [ln.strip() for ln in (find_section(secs, "Кандидаты в инсайт") or "").splitlines()]
    for i, line in enumerate(rows_ins):
        is_head = line.startswith("|") and i + 1 < len(rows_ins) and re.match(r"\|[\s:|-]+\|?$", rows_ins[i + 1])
        if line.startswith(("-", "|")) and not re.match(r"\|[\s:|-]+\|?$", line) and not is_head and "[Г]" not in line:
            err.append((name, f"кандидат в инсайт без пометки [Г]: {line[:60]}"))
    cov = find_section(secs, "Строка покрытия")
    if kind != "саммари":
        if cov is None or not cov.strip():
            err.append((name, "пустая или отсутствующая строка покрытия"))
        else:
            for a, b in re.findall(r"прочитано\s+(\d+)\s+из\s+(\d+)", cov, re.I):
                if a != b:
                    err.append((name, f"покрытие неполное: прочитано {a} из {b}"))
            for a, b in re.findall(r"просмотрено\s+(\d+)\s+из\s+(\d+)", cov, re.I):
                if a != b:
                    err.append((name, f"картинки просмотрены не все: {a} из {b}"))
            for a, b in re.findall(r"сверено\s+(\d+)\s+из\s+(\d+)", cov, re.I):
                if a != b:
                    err.append((name, f"сверены не все утверждения: {a} из {b}"))
            if kind == "сверка смысла" and not re.search(r"сверено\s+\d+\s+из\s+\d+", cov, re.I):
                err.append((name, "в строке покрытия нет числа сверенных утверждений"))
    if kind == "аудит" and os.path.isdir(os.path.join(src.dir, "Сбор")):
        err += [(name, f"нет раздела \"{req}\"") for req in ("Оценки источников", "Потери при передаче", "Доводы против главной версии")
                if find_section(secs, req) is None]
    journal = find_section(secs, "Журнал запросов") or ""
    from_collect = COLLECT_RE.findall(journal) if kind in ("направление", "соцсети", "разбор примера", "карточка конкурента") else []
    if from_collect and kind == "направление" and not (find_section(secs, "Ответ для решения") or "").strip():
        err.append((name, "нет раздела \"Ответ для решения\""))
    if from_collect and cov:
        ids, lost_files = collected(from_collect, src.dir)
        if lost_files:
            err.append((name, "нет файла сбора: " + ", ".join(lost_files)))
        m = re.search(r"прочитано\s+\d+\s+из\s+(\d+)", cov)
        if not m:
            err.append((name, "в строке покрытия нет \"прочитано N из N страниц сбора\""))
        elif int(m.group(1)) != len(ids):
            err.append((name, f"страниц сбора в строке покрытия {m.group(1)}, в файлах сбора {len(ids)}"))
    if kind in SEARCHERS and cov:
        q = re.search(r"запросов\s+(\d+)", cov)
        rows = table_rows(find_section(secs, "Журнал запросов"))
        if from_collect:
            pass
        elif not q:
            err.append((name, "в строке покрытия нет числа запросов"))
        elif int(q.group(1)) != len(rows):
            err.append((name, f"запросов в строке покрытия {q.group(1)}, в журнале {len(rows)}"))
        k = re.search(r"источников в таблице\s+(\d+)", cov)
        listed = set(re.findall(r"\bS\d{2,4}\b", find_section(secs, "Источники") or ""))
        if not k:
            err.append((name, "в строке покрытия нет числа источников в таблице"))
        elif int(k.group(1)) != len(listed):
            err.append((name, f"источников в строке покрытия {k.group(1)}, в таблице {len(listed)}"))
    body = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    body = re.sub(r"\bS\d{2,4}\s*[–—-]\s*S\d{2,4}\b", " ", body)  # диапазон номеров агента, а не ссылка
    ids = {i for ln in body.splitlines() for i, _ in refs(ln, src)}
    lost = sorted(i for i in ids if not src.has(i))
    if lost:
        err.append((name, "ссылки на отсутствующие источники: " + ", ".join(lost)))
    return kind, err


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    src = Sources(argv[0])
    checked, skipped, errors = [], [], []
    for f in md_files(argv[1:]):
        kind, err = check_file(f, src)
        if kind is None:
            skipped.append(os.path.basename(f))
            continue
        checked.append(f"{os.path.basename(f)} ({kind})")
        errors += err
    out = ["# Проверка структуры и покрытия", "",
           f"Файлов проверено: {len(checked)}. Ошибок: {len(errors)}.", ""]
    if errors:
        out += ["| Файл | Ошибка |", "|---|---|"] + [f"| {a} | {b} |" for a, b in errors] + [""]
    if skipped:
        out.append("Без строки типа, не проверялись: " + ", ".join(skipped))
    print("\n".join(out))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
