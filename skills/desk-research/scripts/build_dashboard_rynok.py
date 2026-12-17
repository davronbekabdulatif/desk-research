#!/usr/bin/env python3
"""Дашборд ответа для заказа о рынке (тип "вопросы", форма "рынок") одним HTML-файлом.

Не универсальный: только для заказов о рынке и емкости (решение стратега 17.12.2026: формат под
тип заказа, для конкурентов и примеров свои скрипты). Вход: `<I>/Рабочие файлы/Дашборд, текст.md`
по шаблону `шаблоны/Дашборд рынка, текст.md` (пишет синтезатор в режиме "дашборд", проверяют
сверщик и smysl). Скрипт ничего не пишет сам, он собирает страницу и проверяет текст:

- каждое число видимого текста есть в сверенных файлах исследования (`Ответ стратегу.md`,
  `Исходные цифры для расчёта.md` и другие md в корне `I`, `Направления/`, `Конкуренты/`,
  `Примеры/`, `Рабочие файлы/Таблица расхождений.md`, `Карточка заказа.md`, `Решения на остановках.md`)
  как есть или округлением (с делением на тысячу, миллион, миллиард): новых чисел в дашборде нет;
- строка с числом несет пометку источника `[Д, S..]`, `[Р, ..]`, `[Г]` сама или в заголовке своего
  блока (`полосы`, `колонки`, `лестница`, `сравнение`); шапка, заголовки разделов и раздел "Термины"
  без пометок, их числа только сверяются с файлами;
- каждый номер S и P есть в `Источники/` или `Первоисточники/Синтезы/`;
- нет длинного тире и кавычек-елочек; нет запретных слов проекта (`Рабочие файлы/Запретные слова.md`).

При проблемах код 1, список проблем и файл рядом с пометкой ", не готов"; прежний дашборд не трогается.
У цифры кнопка источника: название, издатель, кто измерил и оценка из реестра, ссылка на оригинал
и на сохраненную копию (относительная ссылка, работает внутри папки проекта). Шрифт системный,
внешних шрифтов и библиотек нет.

Использование:
  python3 build_dashboard_rynok.py "<папка 2. Исследование>" [--text "<текст.md>"] [--out "<I>/Дашборд.html"]
"""
import html
import json
import os
import re
import sys
import unicodedata
import urllib.parse


def nfc(s):
    return unicodedata.normalize("NFC", s)


def esc(s):
    return html.escape(s, quote=True)


# ---------- источники ----------

def load_sources(root, out_dir):
    src = {}
    sdir = os.path.join(root, "Источники")
    for name in sorted(os.listdir(sdir)):
        name = nfc(name)
        m = re.match(r"(S\d{3}) ", name)
        if not m or not name.endswith(".md"):
            continue
        head = {}
        with open(os.path.join(sdir, name), encoding="utf-8") as f:
            lines = f.read().split("\n")
        if lines and lines[0].strip() == "---":
            for ln in lines[1:40]:
                if ln.strip() == "---":
                    break
                if ":" in ln:
                    k, v = ln.split(":", 1)
                    head[k.strip()] = v.strip()
        rel = os.path.relpath(os.path.join(sdir, name), out_dir)
        src[m.group(1)] = {
            "t": head.get("заголовок", name[5:-3]),
            "pub": head.get("издатель", ""),
            "date": head.get("дата публикации", ""),
            "url": head.get("url", ""),
            "file": urllib.parse.quote(rel),
        }
    # реестр: кто измерил и оценка (первая строка на источник)
    reg = os.path.join(root, "Рабочие файлы", "Реестр источников.md")
    if os.path.exists(reg):
        with open(reg, encoding="utf-8") as f:
            for ln in f:
                m = re.match(r"\|\s*([SP]\d{2,3})\s*\|", ln)
                if not m:
                    continue
                cells = [c.strip() for c in ln.strip().strip("|").split("|")]
                key = m.group(1)
                d = src.setdefault(key, {"t": cells[1], "pub": "", "date": "", "url": "", "file": ""})
                if "who" not in d and len(cells) > 4:
                    d["who"] = cells[3]
                    d["grade"] = cells[4]
                    if key.startswith("P"):
                        d["t"] = cells[1]
    # первоисточники: файл PDF из шапки синтеза
    syn = os.path.join(root, "Первоисточники", "Синтезы")
    if os.path.isdir(syn):
        for name in os.listdir(syn):
            name = nfc(name)
            m = re.match(r"(P\d{2}) ", name)
            if not m:
                continue
            with open(os.path.join(syn, name), encoding="utf-8") as f:
                txt = f.read(3000)
            fm = re.search(r"Файл:? `([^`]+)`", txt)
            d = src.setdefault(m.group(1), {"t": name[4:-3], "pub": "", "date": "", "url": ""})
            path = os.path.join(root, fm.group(1)) if fm else ""
            if not (path and os.path.isfile(path)):
                path = os.path.join(syn, name)
            d["file"] = urllib.parse.quote(os.path.relpath(path, out_dir))
    return src


# ---------- текст ----------

MARK = re.compile(r"\[(Д|Р|Г)(?:,\s*([^\]]+))?\]")
GEO = re.compile(r"\s*\[(UZ|UZ, TJ|глобально)\]")
KIND = {"Д": "данные", "Р": "расчёт", "Г": "оценка аналитика"}
USED = []


def ref_chips(body):
    out = []
    for tok in [t.strip() for t in body.split(",") if t.strip()]:
        m = re.match(r"([SP]\d{2,3})", tok)
        if m:
            key = m.group(1)
            if key not in USED:
                USED.append(key)
            out.append(f'<button class="ref" data-s="{esc(key)}" data-n="{esc(tok)}">{esc(tok)}</button>')
        else:
            out.append(f'<span class="refx">{esc(tok)}</span>')
    return "".join(out)


def inline(text):
    text = GEO.sub("", text)
    parts, pos = [], 0
    for m in MARK.finditer(text):
        parts.append(fmt(text[pos:m.start()]))
        kind = KIND[m.group(1)]
        parts.append(f'<span class="src"><span class="kind k{m.group(1)}">{kind}</span>'
                     + (ref_chips(m.group(2)) if m.group(2) else "") + "</span>")
        pos = m.end()
    parts.append(fmt(text[pos:]))
    return "".join(parts)


def fmt(s):
    s = esc(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    return s


def num(s):
    return float(s.replace(" ", "").replace(" ", "").replace(",", "."))


def cells(ln):
    return [c.strip() for c in ln.split("|")]


# ---------- блоки ----------

def b_korotko(lines, arg):
    items = []
    for ln in lines:
        c = cells(ln)
        q, a, big = c[0], c[1], c[2] if len(c) > 2 else ""
        items.append(f'<div class="qa"><p class="q">{fmt(q)}</p>'
                     + (f'<p class="big">{fmt(big)}</p>' if big else "")
                     + f'<p class="a">{inline(a)}</p></div>')
    return '<div class="qas">' + "".join(items) + "</div>"


def b_cifry(lines, arg):
    out = []
    for ln in lines:
        c = cells(ln)
        out.append(f'<div class="kpi"><p class="v">{fmt(c[0])}</p><p class="l">{inline(c[1])}</p></div>')
    return '<div class="kpis">' + "".join(out) + "</div>"


def b_kolonki(lines, arg):
    # первая строка: подписи рядов; далее: метка | ряд1 | ряд2 ...
    a = cells(arg)
    title, unit, refs = a[0], (a[1] if len(a) > 1 else ""), (a[2] if len(a) > 2 else "")
    series = cells(lines[0])[1:]
    rows = [cells(ln) for ln in lines[1:]]
    mx = max(num(v) for r in rows for v in r[1:] if v)
    cols = []
    for r in rows:
        bars = "".join(
            f'<div class="cb s{i}" style="height:{num(v) / mx * 100:.1f}%"><span>{esc(v)}</span></div>' if v else '<div class="cb"></div>'
            for i, v in enumerate(r[1:]))
        cols.append(f'<div class="col"><div class="bars">{bars}</div><p>{esc(r[0])}</p></div>')
    legend = "" if len(series) < 2 else '<p class="lg">' + "".join(
        f'<span class="s{i}">{esc(s)}</span>' for i, s in enumerate(series)) + "</p>"
    return (f'<figure class="chart"><figcaption>{fmt(title)} <small>{esc(unit)}</small></figcaption>{legend}'
            f'<div class="cols">{"".join(cols)}</div>'
            + (f'<p class="cap">{inline(refs)}</p>' if refs else "") + "</figure>")


def b_polosy(lines, arg):
    a = cells(arg)
    title, unit, refs = a[0], (a[1] if len(a) > 1 else ""), (a[2] if len(a) > 2 else "")
    rows = [cells(ln) for ln in lines]
    mx = max(num(r[1]) for r in rows)
    out = []
    for r in rows:
        hl = " hl" if len(r) > 3 and r[3] == "*" else ""
        out.append(f'<div class="hb{hl}"><p>{fmt(r[0])}</p><div class="track"><div style="width:{num(r[1]) / mx * 100:.1f}%"></div></div>'
                   f'<p class="hv">{esc(r[2] if len(r) > 2 and r[2] else r[1])}</p></div>')
    return (f'<figure class="chart"><figcaption>{fmt(title)} <small>{esc(unit)}</small></figcaption>{"".join(out)}'
            + (f'<p class="cap">{inline(refs)}</p>' if refs else "") + "</figure>")


def b_lestnica(lines, arg):
    a = cells(arg)
    title, refs = a[0], (a[1] if len(a) > 1 else "")
    steps = cells(lines[0])[1:]
    out = []
    for ln in lines[1:]:
        r = cells(ln)
        segs = []
        for i, v in enumerate(r[1:6]):
            p = num(v.replace("%", "").replace("менее ", "")) if v not in ("", "0%") else 0
            lab = esc(v) if p >= 7 else ""
            segs.append(f'<div class="sg g{i}" style="width:{p:.2f}%" title="{esc(steps[i])}: {esc(v)}">{lab}</div>')
        mid = r[6] if len(r) > 6 else ""
        out.append(f'<div class="lad"><p class="ln">{fmt(r[0])}</p><div class="stk">{"".join(segs)}</div>'
                   f'<p class="mid">{esc(mid)}</p></div>')
    legend = "".join(f'<span class="g{i}">{esc(s)}</span>' for i, s in enumerate(steps[:5]))
    return (f'<figure class="chart"><figcaption>{fmt(title)}</figcaption><p class="lg lgl">{legend}'
            f'<span class="midh">{esc(steps[5]) if len(steps) > 5 else ""}</span></p>{"".join(out)}'
            + (f'<p class="cap">{inline(refs)}</p>' if refs else "") + "</figure>")


def b_sravnenie(lines, arg):
    rows, verdict = [], ""
    for ln in lines:
        if ln.startswith("вывод:"):
            verdict = ln[6:].strip()
            continue
        c = cells(ln)
        g = c[3] if len(c) > 3 else ""
        rows.append(f'<tr><td class="cv">{fmt(c[0])}</td><td>{fmt(c[1])}</td><td>{fmt(c[2])}</td>'
                    f'<td><span class="gr gr{esc(g[:1])}">{esc(g)}</span></td><td>{inline(c[4]) if len(c) > 4 else ""}</td></tr>')
    return (f'<div class="cmp"><h3>{fmt(arg)}</h3><div class="scroll"><table class="stack"><thead><tr><th>Цифра</th>'
            f'<th>Что измерено</th><th>Кто</th><th>Оценка</th><th>Источник</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
            + (f'<p class="verdict">{inline(verdict)}</p>' if verdict else "") + "</div>")


def b_vazhno(lines, arg):
    return '<aside class="note">' + "".join(f"<p>{inline(ln)}</p>" for ln in lines) + "</aside>"


def b_tablica(lines, arg):
    rows = [cells(ln.strip().strip("|")) for ln in lines if not re.match(r"^\|?\s*-", ln)]
    head = "".join(f"<th>{fmt(c)}</th>" for c in rows[0])
    body = "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in rows[1:])
    return f'<div class="scroll"><table class="stack"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def b_cepochka(lines, arg):
    st = {"есть": ("ok", "есть данные"), "нет": ("no", "нет в открытых данных"), "стратег": ("me", "задаёт стратег")}
    out = []
    for i, ln in enumerate(lines):
        c = cells(ln)
        cls, lab = st.get(c[2] if len(c) > 2 else "", ("", ""))
        if i:
            out.append('<div class="arr" aria-hidden="true">→</div>')
        out.append(f'<div class="lnk {cls}"><p class="lt">{fmt(c[0])}</p><p class="lv">{inline(c[1]) if len(c) > 1 else ""}</p>'
                   f'<p class="ls">{lab}</p></div>')
    return f'<figure class="chain"><figcaption>{fmt(arg)}</figcaption><div class="links">{"".join(out)}</div></figure>'


def b_podrobnee(lines, arg):
    items = "".join(f'<p class="li">{inline(ln[2:] if ln.startswith("- ") else ln)}</p>' for ln in lines)
    return f'<details class="more"><summary>{fmt(arg or "Подробнее и оговорки")}</summary>{items}</details>'


BLOCKS = {"подробнее": b_podrobnee, "цепочка": b_cepochka, "коротко": b_korotko, "цифры": b_cifry, "колонки": b_kolonki, "полосы": b_polosy,
          "лестница": b_lestnica, "сравнение": b_sravnenie, "важно": b_vazhno, "таблица": b_tablica}


def render_body(text):
    meta, body = {}, text
    if text.startswith("---"):
        _, fm, body = text.split("---", 2)
        for ln in fm.strip().split("\n"):
            k, v = ln.split(":", 1)
            meta[k.strip()] = v.strip()
    secs, cur = [], None
    lines = body.split("\n")
    i = 0
    intro = []
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("## "):
            h = ln[3:].strip()
            short, _, full = h.partition(" | ")
            cur = {"h": full or short, "short": short, "html": []}
            secs.append(cur)
        elif ln.startswith(":::"):
            spec = ln[3:].strip()
            kind, _, arg = spec.partition("|")
            kind, arg = kind.strip(), arg.strip()
            j = i + 1
            blk = []
            while j < len(lines) and lines[j].strip() != ":::":
                if lines[j].strip():
                    blk.append(lines[j].strip())
                j += 1
            h = BLOCKS[kind](blk, arg)
            (cur["html"] if cur else intro).append(h)
            i = j
        elif ln.strip():
            p = f"<p>{inline(ln.strip())}</p>"
            if ln.startswith("- "):
                p = f'<p class="li">{inline(ln[2:].strip())}</p>'
            (cur["html"] if cur else intro).append(p)
        i += 1
    return meta, intro, secs


CSS = """
:root{color-scheme:light;--bg:#ffffff;--ink:#0b1f4b;--mut:#5a6785;--line:#dde3ee;--band:#0b1f4b;--acc:#e0115f;--soft:#f3f5fa;
--g0:#c9d3e6;--g1:#8fa3c8;--g2:#e0115f;--g3:#b00d4b;--g4:#3b4a6b}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif;overflow-x:clip}
h1,h2,h3,.big,.v{font-weight:700;line-height:1.2}
.band{padding-block:clamp(24px,4vw,56px);padding-inline:max(5vw,16px)}
.wrap{max-width:1160px;margin:0 auto}
header.band{background:var(--band);color:#fff}
header h1{font-size:clamp(26px,4vw,44px);margin:.2em 0 .4em;max-width:22ch}
header .lead{font-size:clamp(16px,1.6vw,19px);max-width:62ch;color:#dbe3f5}
header .meta{font-size:13px;color:#9fb0d6;margin:0}
nav.scroll{display:flex;gap:8px;overflow-x:auto;padding:10px max(5vw,16px);border-bottom:1px solid var(--line);position:sticky;top:0;background:var(--bg);z-index:5}
nav a{flex:none;font-size:13px;color:var(--ink);text-decoration:none;padding:6px 10px;border-radius:99px;background:var(--soft)}
nav a:hover{background:var(--g0)}
section{border-bottom:1px solid var(--line)}
section h2{font-size:clamp(21px,2.6vw,30px);max-width:30ch;margin:0 0 .6em}
section .step{font-size:13px;color:var(--acc);font-weight:600;margin:0 0 6px}
section>.wrap>p{max-width:72ch}
p.li{max-width:72ch;padding-left:1.1em;position:relative;margin:.35em 0}
p.li::before{content:"";position:absolute;left:0;top:.7em;width:6px;height:6px;border-radius:50%;background:var(--acc)}
.qas{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:14px;margin-top:18px}
.qa{background:var(--soft);border-radius:14px;padding:16px 18px}
.qa .q{font-weight:600;margin:0 0 6px;color:var(--mut)}
.qa .big{font-size:clamp(22px,2.6vw,30px);margin:0 0 8px;color:var(--acc)}
.qa .a{margin:0}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,220px),1fr));gap:14px;margin:18px 0}
.kpi{border-top:3px solid var(--ink);padding-top:10px}
.kpi .v{font-size:clamp(24px,3vw,34px);margin:0 0 6px}
.kpi .l{margin:0;font-size:15px;color:var(--mut)}
.chart{margin:22px 0;padding:16px 18px;border:1px solid var(--line);border-radius:14px}
.chart figcaption{font-weight:600;margin-bottom:10px}
.chart small{font-weight:400;color:var(--mut)}
.cap{font-size:13px;color:var(--mut);margin:10px 0 0}
.cols{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);gap:8px;height:220px;align-items:end}
.col{display:flex;flex-direction:column;height:100%}
.col p{margin:6px 0 0;font-size:13px;text-align:center;color:var(--mut)}
.bars{flex:1;display:flex;gap:3px;align-items:flex-end}
.cb{flex:1;background:var(--g1);border-radius:6px 6px 0 0;position:relative;min-height:2px}
.cb.s0{background:var(--ink)}.cb.s1{background:var(--acc)}.cb.s2{background:var(--g1)}
.cb span{position:absolute;bottom:100%;left:50%;transform:translateX(-50%);font-size:12px;white-space:nowrap;padding-bottom:2px;color:var(--ink)}
.lg{display:flex;flex-wrap:wrap;gap:14px;font-size:13px;margin:0 0 10px}
.lg span::before{content:"";display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px;vertical-align:-1px;background:var(--g1)}
.lg .s0::before{background:var(--ink)}.lg .s1::before{background:var(--acc)}
.lg .g0::before{background:var(--g0)}.lg .g1::before{background:var(--g1)}.lg .g2::before{background:var(--g2)}.lg .g3::before{background:var(--g3)}.lg .g4::before{background:var(--g4)}
.lg .midh{font-weight:600;color:var(--acc)}.lg .midh::before{display:none}
.hb{display:grid;grid-template-columns:minmax(0,13em) minmax(0,1fr) auto;gap:10px;align-items:center;margin:7px 0}
.hb p{margin:0;font-size:14px}
.track{background:var(--soft);border-radius:6px;height:18px}
.track div{height:100%;background:var(--ink);border-radius:6px}
.hb.hl .track div{background:var(--acc)}
.hb .hv{font-weight:600;font-variant-numeric:tabular-nums}
.lad{display:grid;grid-template-columns:minmax(0,15em) minmax(0,1fr) 4em;gap:10px;align-items:center;margin:8px 0}
.lad p{margin:0;font-size:14px}
.lad .mid{font-weight:700;color:var(--acc);text-align:right}
.stk{display:flex;height:26px;border-radius:6px;overflow:hidden;background:var(--soft)}
.sg{display:flex;align-items:center;justify-content:center;font-size:11px;color:#fff;white-space:nowrap;overflow:hidden}
.g0{background:var(--g0);color:var(--ink)!important}.g1{background:var(--g1)}.g2{background:var(--g2)}.g3{background:var(--g3)}.g4{background:var(--g4)}
.lg .g0,.lg .g1,.lg .g2,.lg .g3,.lg .g4{background:none}
@media(max-width:640px){.hb,.lad{grid-template-columns:1fr auto}.hb .track,.lad .stk{grid-column:1/-1;grid-row:2}}
.chain{margin:22px 0}
.chain figcaption{font-weight:600;margin-bottom:10px}
.links{display:flex;flex-wrap:wrap;gap:8px;align-items:stretch}
.lnk{flex:1 1 170px;border-radius:12px;padding:12px 14px;background:var(--soft);border-top:4px solid var(--g1)}
.lnk p{margin:0}.lnk .lt{font-weight:700}.lnk .lv{font-size:14px;margin:4px 0}.lnk .ls{font-size:12px;font-weight:600}
.lnk.ok{border-color:#1f9d55}.lnk.ok .ls{color:#1f7a45}
.lnk.no{border-color:var(--acc)}.lnk.no .ls{color:var(--acc)}
.lnk.me{border-color:#c98a00}.lnk.me .ls{color:#8a5d00}
.arr{align-self:center;font-size:20px;color:var(--mut)}
@media(max-width:640px){.arr{display:none}}
.more{margin:14px 0;max-width:80ch}
.more summary{cursor:pointer;color:var(--mut);font-size:14px;font-weight:600}
.more[open] summary{margin-bottom:6px}
.more .li{font-size:14px;color:var(--mut)}
.note{background:#fff3f7;border-left:4px solid var(--acc);padding:12px 16px;border-radius:0 12px 12px 0;margin:18px 0;max-width:80ch}
.note p{margin:.3em 0}
.cmp{margin:22px 0}
.cmp h3{font-size:18px;margin:0 0 10px}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:14px}
th{text-align:left;font-weight:600;color:var(--mut);border-bottom:2px solid var(--ink);padding:8px 10px 8px 0}
td{border-bottom:1px solid var(--line);padding:8px 10px 8px 0;vertical-align:top}
td.cv{font-weight:700;white-space:nowrap}
.verdict{background:var(--soft);padding:10px 14px;border-radius:10px;margin:10px 0 0}
.gr{display:inline-block;font-weight:700;border-radius:6px;padding:0 7px}
.grА{background:#d9f2e3;color:#0d5c2f}.grБ{background:#fff0c2;color:#6b4b00}.grВ,.grм,.grн{background:#fde0e8;color:#8a0f3c}
.src{white-space:normal}
.kind{font-size:11px;color:var(--mut);margin:0 3px 0 6px}
.ref{font-family:inherit;font-size:11px;font-weight:600;line-height:1;color:var(--ink);background:var(--g0);border:0;border-radius:99px;padding:4px 7px;margin:0 2px;cursor:pointer;vertical-align:1px}
.ref:hover,.ref:focus-visible{background:var(--acc);color:#fff;outline:none}
.refx{font-size:11px;color:var(--mut);margin:0 2px}
#pop{position:absolute;z-index:20;max-width:min(380px,92vw);background:#fff;border:1px solid var(--line);border-radius:12px;box-shadow:0 10px 30px rgba(11,31,75,.18);padding:14px 16px;font-size:14px;display:none}
#pop b{display:block;margin-bottom:4px}
#pop p{margin:.3em 0;color:var(--mut)}
#pop a{color:var(--acc);font-weight:600;margin-right:12px}
.srcs .li{font-size:14px}
.srcs a{color:var(--acc)}
@media(max-width:600px){table{font-size:13px}.stack thead{display:none}table.stack tr{display:grid;padding-block:10px}table.stack td{display:flow-root;border:0;padding:3px 0;padding-inline-start:8em;text-align:start}table.stack td::before{content:attr(data-l);float:inline-start;width:7.5em;margin-inline-start:-8em;white-space:normal;color:var(--mut)}table.stack td:empty{display:none}td.cv{white-space:normal}}
@media print{nav{display:none}#pop{display:none!important}}
"""

JS = """
{
const S=JSON.parse(document.getElementById('srcdata').textContent);
const pop=document.getElementById('pop');
function show(btn){
  const d=S[btn.dataset.s]; if(!d) return;
  pop.replaceChildren();
  const b=document.createElement('b'); b.textContent=btn.dataset.n+': '+(d.t||''); pop.append(b);
  const add=(txt)=>{if(!txt) return; const p=document.createElement('p'); p.textContent=txt; pop.append(p);};
  add(d.pub?('Издатель: '+d.pub):'');
  add(d.who?('Кто измерил: '+d.who):'');
  add(d.grade?('Оценка: '+d.grade+(d.grade.startsWith('А')?' (можно опираться)':d.grade.startsWith('Б')?' (ориентир с оговоркой)':'')):'');
  add(d.date&&d.date!=='не указана'?('Дата: '+d.date):'');
  const p=document.createElement('p');
  if(d.url){const a=document.createElement('a'); a.href=d.url; a.target='_blank'; a.rel='noopener'; a.textContent='Открыть оригинал'; p.append(a);}
  if(d.file){const a=document.createElement('a'); a.href=d.file; a.target='_blank'; a.textContent='Сохранённая копия'; p.append(a);}
  pop.append(p);
  const r=btn.getBoundingClientRect();
  pop.style.display='block';
  const w=pop.offsetWidth;
  pop.style.left=Math.max(8,Math.min(window.scrollX+r.left,window.scrollX+document.documentElement.clientWidth-w-8))+'px';
  pop.style.top=(window.scrollY+r.bottom+6)+'px';
}
document.addEventListener('click',e=>{
  const btn=e.target.closest('.ref');
  if(btn){e.preventDefault(); show(btn); return;}
  if(!e.target.closest('#pop')) pop.style.display='none';
});
document.addEventListener('keydown',e=>{if(e.key==='Escape') pop.style.display='none';});
new MutationObserver(()=>{}).observe(document.body,{childList:false});
for(const c of document.querySelectorAll('table.stack td:not([data-l])')){let i=0,p=c;while(p=p.previousElementSibling)i+=p.colSpan;c.dataset.l=c.closest('table').rows[0].cells[i]?.textContent||''}
}
"""


DEC = re.compile(r"(?<![\w.,])\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d+)?(?![\w])|(?<![\w.,])\d+(?:[.,]\d+)?(?![\w])")
VERIFIED_DIRS = ("Направления", "Конкуренты", "Примеры")
VERIFIED_WORK = ("Таблица расхождений.md", "Карточка заказа.md", "Решения на остановках.md")


def to_val(tok):
    t = re.sub(r"[ \u00a0\u202f]", "", tok).replace(",", ".")
    dec = len(t.split(".")[1]) if "." in t else 0
    return float(t), dec


def verified_numbers(root):
    files = [os.path.join(root, f) for f in os.listdir(root) if f.endswith(".md")]
    for d in VERIFIED_DIRS:
        for dp, _, fs in os.walk(os.path.join(root, d)):
            files += [os.path.join(dp, f) for f in fs if f.endswith(".md")]
    files += [os.path.join(root, "Рабочие файлы", f) for f in VERIFIED_WORK]
    vals = set()
    for fp in files:
        if not os.path.isfile(fp):
            continue
        with open(fp, encoding="utf-8") as f:
            t = re.sub(r"\b[SP]\d{2,4}\b", " ", nfc(f.read()))
        for m in re.finditer(r"\b(\d{4}) (\d{2})\b", t):
            vals.add(float(m.group(1) + m.group(2)))
        for m in DEC.finditer(t):
            try:
                vals.add(to_val(m.group(0))[0])
            except ValueError:
                pass
    return vals


def found(v, dec, vals):
    tol = 0.5 * 10 ** -dec + 1e-9
    for x in vals:
        for sc in (1, 1e3, 1e6, 1e9):
            if abs(x / sc - v) <= tol:
                return True
    return False


def visible_numbers(line):
    line = re.sub(r"\[(?:Д|Р|Г)(?:,[^\]]*)?\]", " ", line)
    line = re.sub(r"\[(?:UZ|UZ, TJ|глобально)\]", " ", line)
    line = re.sub(r"\b[SP]\d{2,4}\b", " ", line)
    line = re.sub(r"\bстр\. \d+", " ", line)
    line = re.sub(r"\b\d{1,2}\.\d{1,2}\.\d{4}\b", " ", line)
    return [m.group(0) for m in DEC.finditer(line)]


def check_text(text, root, src):
    problems = []
    vals = verified_numbers(root)
    lines = text.split("\n")
    in_front = lines[0].strip() == "---"
    block_mark, block = False, None
    section = ""
    for n, ln in enumerate(lines, 1):
        st = ln.strip()
        if in_front:
            if n > 1 and st == "---":
                in_front = False
            nums_need_mark = False
        elif st.startswith("## "):
            section = st[3:].split("|")[0].strip()
            nums_need_mark = False
        elif st.startswith(":::"):
            spec = st[3:].strip()
            block = spec.split("|")[0].strip() if spec else None
            block_mark = bool(MARK.search(spec)) and block in ("полосы", "колонки", "лестница", "сравнение", "цепочка")
            nums_need_mark = False
        else:
            nums_need_mark = bool(st)
        if "\u2014" in ln or "\u00ab" in ln or "\u00bb" in ln:
            problems.append(f"строка {n}: длинное тире или кавычки-елочки")
        for k in re.findall(r"\b([SP]\d{2,4})\b", " ".join(MARK.findall(ln) and [m.group(0) for m in MARK.finditer(ln)] or [])):
            if k not in src or not (src[k].get("url") or src[k].get("file")):
                problems.append(f"строка {n}: нет источника {k} в Источники/ или Первоисточники/Синтезы/")
        nums = visible_numbers(ln)
        if not nums:
            continue
        for tok in nums:
            v, dec = to_val(tok)
            if not found(v, dec, vals):
                problems.append(f"строка {n}: число {tok} не найдено в сверенных файлах исследования")
        if not nums_need_mark or MARK.search(ln) or st.startswith(":::") or section in ("Термины", "Чего нет"):
            continue
        cells_ = [c.strip() for c in st.split("|")]
        if block in ("полосы", "колонки", "лестница") and block_mark:
            continue
        if block == "сравнение" and (st.startswith("вывод:") or (len(cells_) > 4 and cells_[4])):
            continue
        if block == "цепочка" and len(cells_) > 2 and cells_[2] in ("стратег", "нет"):
            continue
        problems.append(f"строка {n}: число без пометки источника")
    return problems


def forbidden(root, visible):
    path = os.path.join(root, "Рабочие файлы", "Запретные слова.md")
    if not os.path.isfile(path):
        return []
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        from check_forbidden import load_list, patterns, hits  # noqa: E402
        pats = patterns(load_list(path))
    except Exception as e:
        return [f"список запретных слов не прочитан ({e})"]
    # сочетания "клиент + контекст" защищают поисковые запросы, во внутреннем дашборде они стоят законно
    return [f"в дашборде запретное слово проекта: {w}" for w in hits(visible, pats) if " + " not in w]


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="Дашборд ответа о рынке из сверенного текста.")
    ap.add_argument("research_dir")
    ap.add_argument("--text")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    root = os.path.abspath(a.research_dir)
    text_path = a.text or os.path.join(root, "Рабочие файлы", "Дашборд, текст.md")
    out = a.out or os.path.join(root, "Дашборд.html")
    out_dir = os.path.dirname(os.path.abspath(out))
    with open(text_path, encoding="utf-8") as f:
        text = nfc(f.read())
    USED.clear()
    meta, intro, secs = render_body(text)
    src = load_sources(root, out_dir)
    problems = check_text(text, root, src)
    # список источников в конце
    items = []
    for k in sorted(USED, key=lambda x: (x[0], int(re.sub(r"\D", "", x)))):
        d = src.get(k, {})
        links = []
        if d.get("url"):
            links.append(f'<a href="{esc(d["url"])}" target="_blank" rel="noopener">оригинал</a>')
        if d.get("file"):
            links.append(f'<a href="{esc(d["file"])}" target="_blank">копия</a>')
        g = d.get("grade", "")
        items.append(f'<p class="li" id="src-{esc(k)}"><b>{esc(k)}</b> {esc(d.get("t", "нет данных"))}'
                     + (f' · {esc(d["pub"])}' if d.get("pub") else "")
                     + (f' · оценка {esc(g)}' if g else "") + (" · " + " · ".join(links) if links else "") + "</p>")
    secs.append({"h": "Все источники этой страницы", "short": "Источники", "html": ['<div class="srcs">' + "".join(items) + "</div>"], "plain": True})
    nav = "".join(f'<a href="#s{i}">{esc(s.get("short", s["h"].split(":")[0]))}</a>' for i, s in enumerate(secs))
    body_secs = []
    n = 0
    for i, s in enumerate(secs):
        step = ""
        if not s.get("plain") and s.get("short") not in ("Коротко", "Сравнение источников", "Чего нет", "Термины"):
            n += 1
            step = f'<p class="step">Шаг {n}</p>'
        body_secs.append(f'<section class="band" id="s{i}"><div class="wrap">{step}<h2>{fmt(s["h"])}</h2>{"".join(s["html"])}</div></section>')
    page = f"""<!DOCTYPE html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(meta.get("вкладка", "Дашборд ответа"))}</title>
<style>{CSS}</style></head><body>
<header class="band"><div class="wrap"><p class="meta">{esc(meta.get("надзаголовок", ""))}</p><h1>{fmt(meta.get("заголовок", ""))}</h1>
<p class="lead">{inline(meta.get("подзаголовок", ""))}</p><p class="meta">{esc(meta.get("дата", ""))}</p></div></header>
<nav class="scroll">{nav}</nav>
{"".join(body_secs)}
<div id="pop" role="dialog"></div>
<script type="application/json" id="srcdata">{json.dumps(src, ensure_ascii=False).replace("</", "<\\/")}</script>
<script>{JS}</script>
</body></html>"""
    visible = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?</script>", " ", page, flags=re.S)))
    problems += forbidden(root, visible)
    if problems:
        base, ext = os.path.splitext(out)
        draft = base + ", не готов" + ext
        with open(draft, "w", encoding="utf-8") as f:
            f.write(page)
        print(f"Проблем: {len(problems)}. Дашборд не готов, черновик: {draft}")
        for p_ in problems:
            print("- " + p_)
        return 1
    with open(out, "w", encoding="utf-8") as f:
        f.write(page)
    print(f"Готово: {out}. Разделов: {len(secs)}. Источников: {len(USED)}. Проблем: 0.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
