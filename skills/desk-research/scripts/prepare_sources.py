"""Конвертация первоисточников исследования и честный счетчик покрытия.

Копия prepare_brief.py скилла razbor-brifa с двумя отличиями: каждому файлу присваивается
номер P01, P02, … (по нему агенты ссылаются: [Д, P01 стр. 14]); папка по умолчанию
`2. Исследование/Первоисточники`. Номера уже обработанных файлов сохраняются при
повторном запуске, новые файлы получают следующие номера.


Для каждого файла в папке брифа пишет текст в `<папка>/Конвертировано/<имя>.txt`
с разметкой страниц и слайдов (`=== Страница 3 ===`, `=== Слайд 5 ===`), чтобы
цитата аналитика `[бриф, с. 3]` находилась по месту. Страницы и слайды, где текста
почти нет, и все картинки складывает в `Конвертировано/картинки/` — их чтец
смотрит глазами. Итог — `Конвертировано/_счётчик.md` (для чтеца и стратега) и
`_счётчик.json` (для ведущего): сколько страниц, слайдов и картинок нужно покрыть.

Скрипт считает сам, а не со слов агента: число страниц PDF берётся из pdfinfo,
слайдов — из XML презентации. Строка покрытия в описи чтеца сверяется с этим счётом.

Использование:
  python3 prepare_sources.py ["2. Исследование/Первоисточники"]
"""
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from html import unescape

OUT_NAME = "Конвертировано"
IMG_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".heic", ".bmp", ".tif", ".tiff"}
TEXT_EXT = {".md", ".txt", ".csv"}
MIN_TEXT = 80  # символов: меньше — страница считается картинкой
MIN_PIC = 200 * 200  # пикселей: меньше — иконка или логотип, глазами не смотрим


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout


def safe(name):
    return re.sub(r'[/\\:*?"<>|]', "_", name)


def pdf(path, out_txt, img_dir, stem):
    info = run(["pdfinfo", path])
    pages = int(re.search(r"^Pages:\s+(\d+)", info, re.M).group(1))
    # страницы с крупными картинками (графики, фото, сканы) — их тоже смотреть глазами,
    # даже если текст на странице есть
    with_pics = set()
    for line in run(["pdfimages", "-list", path]).splitlines()[2:]:
        f = line.split()
        if len(f) > 4 and f[2] == "image" and int(f[3]) * int(f[4]) >= MIN_PIC:
            with_pics.add(int(f[0]))
    parts, visual, render = [], [], []
    for i in range(1, pages + 1):
        t = run(["pdftotext", "-layout", "-f", str(i), "-l", str(i), path, "-"]).strip()
        parts.append(f"=== Страница {i} ===\n{t}\n")
        if len(t) < MIN_TEXT:
            visual.append(i)
        if len(t) < MIN_TEXT or i in with_pics:
            prefix = os.path.join(img_dir, f"{stem} — с. {i}")
            subprocess.run(["pdftoppm", "-r", "100", "-png", "-singlefile",
                            "-f", str(i), "-l", str(i), path, prefix], check=True)
            render.append(i)
    open(out_txt, "w").write("\n".join(parts))
    imgs = [f"{stem} — с. {i}.png" for i in render]
    return {"тип": "pdf", "единица": "страниц", "всего": pages,
            "без_текста": visual, "с_картинками": sorted(with_pics - set(visual)),
            "картинки": imgs}


def slide_order(z):
    """Порядок слайдов по presentation.xml, а не по номеру в имени файла."""
    try:
        pres = z.read("ppt/presentation.xml").decode("utf8")
        rels = z.read("ppt/_rels/presentation.xml.rels").decode("utf8")
        rid2t = dict(re.findall(r'Id="(rId\d+)"[^>]*Target="(slides/slide\d+\.xml)"', rels))
        rid2t.update({a: b for b, a in re.findall(r'Target="(slides/slide\d+\.xml)"[^>]*Id="(rId\d+)"', rels)})
        ids = re.findall(r'<p:sldId [^>]*r:id="(rId\d+)"', pres)
        order = ["ppt/" + rid2t[i] for i in ids if i in rid2t]
        if order:
            return order
    except KeyError:
        pass
    names = [n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)]
    return sorted(names, key=lambda n: int(re.search(r"(\d+)", n.rsplit("/", 1)[1]).group(1)))


def pptx(path, out_txt, img_dir, stem):
    z = zipfile.ZipFile(path)
    slides = slide_order(z)
    parts, visual, imgs = [], [], []
    for i, s in enumerate(slides, 1):
        xml = z.read(s).decode("utf8")
        paras = []
        for p in re.findall(r"<a:p>.*?</a:p>|<a:p .*?</a:p>", xml, re.S):
            t = "".join(unescape(x) for x in re.findall(r"<a:t>(.*?)</a:t>", p, re.S))
            if t.strip():
                paras.append(t)
        text = "\n".join(paras)
        notes = ""
        rel = s.replace("slides/", "slides/_rels/") + ".rels"
        media = []
        if rel in z.namelist():
            r = z.read(rel).decode("utf8")
            media = re.findall(r'Target="\.\./media/([^"]+)"', r)
            nt = re.findall(r'Target="\.\./notesSlides/([^"]+)"', r)
            if nt:
                nx = z.read("ppt/notesSlides/" + nt[0]).decode("utf8")
                notes = " ".join(unescape(x) for x in re.findall(r"<a:t>(.*?)</a:t>", nx, re.S)).strip()
        block = f"=== Слайд {i} ===\n{text}\n"
        if notes:
            block += f"[заметки докладчика] {notes}\n"
        parts.append(block)
        pics = [m for m in media if os.path.splitext(m)[1].lower() in IMG_EXT]
        for m in pics:
            name = f"{stem} — слайд {i} — {safe(m)}"
            open(os.path.join(img_dir, name), "wb").write(z.read("ppt/media/" + m))
            imgs.append(name)
        if len(text) < MIN_TEXT:
            visual.append(i)
    open(out_txt, "w").write("\n".join(parts))
    return {"тип": "pptx", "единица": "слайдов", "всего": len(slides),
            "без_текста": visual, "картинки": imgs,
            "примечание": "слайды без текста картинкой не отрисовываются (нет LibreOffice): "
                          "смотреть вложенные картинки слайда; если их нет — попросить стратега PDF"
                          if visual else ""}


def docx(path, out_txt, img_dir, stem):
    text = run(["textutil", "-convert", "txt", "-stdout", path])
    open(out_txt, "w").write(text)
    imgs = []
    if path.lower().endswith(".docx"):
        z = zipfile.ZipFile(path)
        for n in z.namelist():
            if n.startswith("word/media/") and os.path.splitext(n)[1].lower() in IMG_EXT:
                name = f"{stem} — {safe(n.rsplit('/', 1)[1])}"
                open(os.path.join(img_dir, name), "wb").write(z.read(n))
                imgs.append(name)
    lines = text.count("\n") + 1
    return {"тип": "docx", "единица": "строк", "всего": lines, "символов": len(text),
            "без_текста": [], "картинки": imgs}


def plain(path, out_txt, img_dir, stem):
    text = open(path, encoding="utf8", errors="replace").read()
    open(out_txt, "w").write(text)
    return {"тип": "текст", "единица": "строк", "всего": text.count("\n") + 1,
            "символов": len(text), "без_текста": [], "картинки": []}


def image(path, out_txt, img_dir, stem):
    name = os.path.basename(path)
    shutil.copy(path, os.path.join(img_dir, name))
    return {"тип": "картинка", "единица": "шт.", "всего": 1,
            "без_текста": [1], "картинки": [name]}


HANDLERS = {".pdf": pdf, ".pptx": pptx, ".docx": docx, ".doc": docx, ".rtf": docx,
            ".odt": docx}


def main(src):
    out = os.path.join(src, OUT_NAME)
    img_dir = os.path.join(out, "картинки")
    os.makedirs(img_dir, exist_ok=True)
    result = {}
    old_ids = {}
    old = os.path.join(out, "_счётчик.json")
    if os.path.exists(old):
        for n, r in json.load(open(old, encoding="utf8")).get("файлы", {}).items():
            if r.get("id"):
                old_ids[n] = r["id"]
    next_id = 1 + max([int(v[1:]) for v in old_ids.values()] or [0])
    for name in sorted(os.listdir(src)):
        path = os.path.join(src, name)
        if name.startswith(".") or name == OUT_NAME or os.path.isdir(path):
            continue
        if name not in old_ids:
            old_ids[name] = f"P{next_id:02d}"
            next_id += 1
        stem, ext = os.path.splitext(name)
        ext = ext.lower()
        base = safe(stem) if ext in (".txt", ".md") or not any(
            os.path.splitext(o)[0] == stem and o != name for o in os.listdir(src)) else safe(name)
        out_txt = os.path.join(out, base + ".txt")
        try:
            if ext in HANDLERS:
                r = HANDLERS[ext](path, out_txt, img_dir, stem)
            elif ext in TEXT_EXT:
                r = plain(path, out_txt, img_dir, stem)
            elif ext in IMG_EXT:
                r = image(path, out_txt, img_dir, stem)
                out_txt = None
            else:
                r = {"тип": "не поддержан", "всего": 0, "без_текста": [], "картинки": []}
                out_txt = None
        except Exception as e:  # файл битый или защищён — показать, а не молчать
            r = {"тип": "ошибка", "ошибка": str(e), "всего": 0, "без_текста": [], "картинки": []}
            out_txt = None
        r["текст"] = os.path.relpath(out_txt, src) if out_txt else None
        r["id"] = old_ids[name]
        result[name] = r

    pages = sum(r["всего"] for r in result.values() if r["тип"] in ("pdf", "pptx"))
    imgs = sum(len(r["картинки"]) for r in result.values())
    problems = [n for n, r in result.items() if r["тип"] in ("ошибка", "не поддержан")]
    summary = {"файлов": len(result), "страниц_и_слайдов": pages, "картинок": imgs,
               "проблемы": problems, "файлы": result}
    json.dump(summary, open(os.path.join(out, "_счётчик.json"), "w"), ensure_ascii=False, indent=1)

    md = [f"# Счетчик первоисточников\n",
          f"Файлов: {len(result)}. Страниц и слайдов: {pages}. Картинок посмотреть глазами: {imgs}.\n",
          "| Номер | Файл | Тип | Объём | Без текста | С картинками | Картинок смотреть | Текст |",
          "|---|---|---|---|---|---|---|---|"]
    for n, r in result.items():
        vol = f"{r['всего']} {r.get('единица', '')}".strip()
        bt = ", ".join(map(str, r["без_текста"])) or "—"
        wp = ", ".join(map(str, r.get("с_картинками", []))) or "—"
        extra = r.get("ошибка") or r.get("примечание") or ""
        md.append(f"| {r['id']} | {n} | {r['тип']} | {vol} | {bt} | {wp} | {len(r['картинки'])} | "
                  f"{r['текст'] or '—'} {extra} |")
    if problems:
        md.append(f"\nНе прочитаны скриптом: {', '.join(problems)} — сказать стратегу.")
    open(os.path.join(out, "_счётчик.md"), "w").write("\n".join(md) + "\n")
    print("\n".join(md))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "2. Исследование/Первоисточники"))
