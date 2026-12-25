#!/usr/bin/env python3
"""Ubah berkas Markdown Khawatir asy-Sya'rawi menjadi satu index.html statis.

Pemakaian:
  python3 -I build.py --src /mnt/project-files --out index.html            # semua berkas
  python3 -I build.py --src /mnt/project-files --out index.html --only 03 12 43   # contoh
Berkas bertanda waktu (mis. 07-...-20261222T100955-d902.md) dilewati sebagai salinan ganda.
Tidak ada teks yang dikarang: seluruh isi berasal dari berkas; skrip hanya memilah dan menandai.
"""
import argparse, html, json, re, sys
from pathlib import Path

AR = "\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF\u0610-\u061A\u064B-\u065F«»﴿﴾۝"
AR_RUN = re.compile(r"[%s]+(?:[ \u00a0]+[%s]+)*" % (AR, AR))
DUP = re.compile(r"-\d{8}T\d{6}-[0-9a-f]{4}\.md$")

def inline(s):
    s = html.escape(s, quote=False)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"(?<![\w*])\*([^*\n]+?)\*(?![\w*])", r"<i>\1</i>", s)
    s = AR_RUN.sub(lambda m: '<span class="ari" lang="ar" dir="rtl">%s</span>' % m.group(0), s)
    return s

def plain(s):
    return re.sub(r"[*`]", "", s)

def classify(label, text):
    """Kembalikan kode penanda: ok, part, nosrc, opin, info."""
    t = text.strip()
    if label == "Verifikasi":
        if re.match(r"✓\s*\(?sebagian", t) or re.match(r"⚠️?\s*sebagian", t): return "part"
        if t.startswith("✓"): return "ok"
        if t.startswith("⚠"): return "nosrc"
        return "info"
    if "⚠" in t:
        if re.search(r"pandangan|komentar|klaim|penalaran|pendapat|opini|jangan dijadikan rujukan|ilmiah|politik", t[:260], re.I): return "opin"
        if re.search(r"tanpa (sumber|rujukan|nama|perawi)|tidak (saya )?(temukan|telusuri)|tidak terverifikasi", t[:260], re.I): return "nosrc"
        return "opin"
    return "info"

def parse_front(text):
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    meta = {}
    if m:
        for ln in m.group(1).splitlines():
            k, _, v = ln.partition(":")
            meta[k.strip()] = v.strip().strip('"')
        text = text[m.end():]
    return meta, text

def parse_quote(lines, ctx_out):
    """lines: isi blockquote tanpa '> '. Hasil: daftar blok."""
    out, i, last_ar = [], 0, ""
    n = len(lines)
    while i < n:
        ln = lines[i]
        if not ln.strip(): i += 1; continue
        if ln.startswith("*["):
            buf = [ln]
            while not buf[-1].rstrip().endswith("]*") and i + 1 < n:
                i += 1; buf.append(lines[i])
            raw = " ".join(x.strip() for x in buf if x.strip())
            raw = re.sub(r"^\*\[", "", raw); raw = re.sub(r"\]\*$", "", raw)
            m = re.match(r"(Verifikasi|Catatan)([^:*]*):?\s*(.*)", raw, re.S)
            label, extra, body = (m.group(1), m.group(2).strip(), m.group(3)) if m else ("Catatan", "", raw)
            if extra: body = extra + " " + body
            out.append({"t": "note", "k": classify(label, body), "lab": label, "h": inline(body), "ctx": last_ar})
            i += 1; continue
        if ln.startswith("﴿") or ln.startswith("«"):
            head = ln; tr = []
            i += 1
            while i < n and lines[i].strip() and not lines[i].startswith("*["):
                tr.append(lines[i].strip()); i += 1
            ref = ""
            m = re.match(r"^(.*?[﴾»])\s*[—-]\s*\*\((.+?)\)\*\s*$", head)
            if m: arab, ref = m.group(1), m.group(2)
            else: arab = head
            kind = "ayat" if arab.startswith("﴿") else "hadis"
            out.append({"t": kind, "ar": html.escape(arab, quote=False), "ref": html.escape(ref, quote=False),
                        "tr": inline(" ".join(tr).strip().strip('"“”')) if tr else ""})
            last_ar = re.sub(r"[﴿﴾«»]", "", arab)[:110]
            continue
        txt = [ln.strip()]
        i += 1
        while i < n and lines[i].strip() and not lines[i].startswith("*[") and not lines[i].startswith(("﴿", "«")):
            txt.append(lines[i].strip()); i += 1
        out.append({"t": "q", "h": inline(" ".join(txt))})
    return out

def parse_body(lines):
    blocks, i, n = [], 0, len(lines)
    while i < n:
        ln = lines[i]
        s = ln.strip()
        if not s or s == "---": i += 1; continue
        m = re.match(r"<!--\s*hlm\s+(\d+)\s*-->", s)
        if m: blocks.append({"t": "hlm", "n": int(m.group(1))}); i += 1; continue
        if s.startswith("<!--"): i += 1; continue
        if s.startswith("*["):
            buf = [s]
            while not buf[-1].rstrip().endswith("]*") and i + 1 < n and lines[i + 1].strip():
                i += 1; buf.append(lines[i].strip())
            i += 1
            blocks += parse_quote(buf, None); continue
        if s.startswith(">"):
            q = []
            while i < n and lines[i].lstrip().startswith(">"):
                q.append(re.sub(r"^\s*>\s?", "", lines[i])); i += 1
            blocks += parse_quote(q, None); continue
        if s.startswith("|"):
            rows = []
            while i < n and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c) for c in cells): rows.append(cells)
                i += 1
            tb = []
            for r_i, r in enumerate(rows):
                tb.append([{"h": inline(c), "k": (classify("Verifikasi", c) if "⚠" in c or c.startswith("✓") else "")} for c in r])
            blocks.append({"t": "table", "rows": tb}); continue
        if re.match(r"(\d+\.|[-*])\s+", s):
            ordered = bool(re.match(r"\d+\.", s)); items = []
            while i < n and re.match(r"\s*(\d+\.|[-*])\s+", lines[i]):
                items.append(inline(re.sub(r"^\s*(\d+\.|[-*])\s+", "", lines[i]))); i += 1
            blocks.append({"t": "ol" if ordered else "ul", "items": items}); continue
        para = [s]; i += 1
        while i < n and lines[i].strip() and not re.match(r"(>|\||<!--|---$|(\d+\.|[-*])\s+)", lines[i].strip()):
            para.append(lines[i].strip()); i += 1
        blocks.append({"t": "p", "h": inline(" ".join(para))})
    return blocks

def parse_file(path):
    meta, body = parse_front(path.read_text(encoding="utf-8"))
    parts = re.split(r"^## ", body, flags=re.M)
    intro_lines = parts[0].splitlines()
    intro = [b for b in parse_body([l for l in intro_lines if not l.startswith("# ")]) if b["t"] in ("q", "p")]
    subs, ringkasan = [], []
    for p in parts[1:]:
        head, _, rest = p.partition("\n")
        blocks = parse_body(rest.splitlines())
        if head.strip().startswith("Catatan Verifikasi"):
            ringkasan = blocks; continue
        m = re.match(r"(\d+)\.\s*(.*)", head.strip())
        num, title = (int(m.group(1)), m.group(2)) if m else (len(subs) + 1, head.strip())
        subs.append({"n": num, "t": inline(title), "tp": plain(title), "b": blocks})
    stats = {k: 0 for k in ("ok", "part", "nosrc", "opin", "info")}
    for b in [x for s in subs for x in s["b"]] + ringkasan:
        if b["t"] == "note": stats[b["k"]] += 1
    jud = meta.get("judul", path.stem)
    m = re.search(r"bagian (\d+)", jud)
    mg = re.match(r"Tafsir asy-Sya'rawi\s*—\s*(.+?)(?:,\s*bagian|\s*\(|$)", jud)
    group = mg.group(1).strip() if mg else "Lainnya"
    label = ("Bagian %s" % m.group(1)) if m else group
    cak = meta.get("cakupan_ayat", "")
    short = re.split(r"\s+[\(（]", cak)[0] if cak else ""
    return {"id": path.stem.split("-")[0], "file": path.name, "group": group, "label": label,
            "short": short or group, "meta": {k: meta.get(k, "") for k in ("judul", "sumber", "halaman_sumber", "cakupan_ayat", "jenis_terjemah", "status")},
            "intro": intro, "subs": subs, "sum": ringkasan, "stats": stats}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--template", default=str(Path(__file__).with_name("template.html")))
    ap.add_argument("--only", nargs="*", help="nomor berkas, mis. 03 12")
    a = ap.parse_args()
    files = sorted((p for p in Path(a.src).glob("[0-9]*-*.md") if re.match(r"\d+-", p.name) and not DUP.search(p.name)),
                   key=lambda p: int(p.name.split("-")[0]))
    if a.only: files = [p for p in files if p.name.split("-")[0].lstrip("0") in [o.lstrip("0") for o in a.only]]
    data = [parse_file(p) for p in files]
    js = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    tpl = Path(a.template).read_text(encoding="utf-8")
    import hashlib, shutil
    ver = hashlib.sha1(js.encode()).hexdigest()[:10] + "-" + hashlib.sha1(tpl.encode()).hexdigest()[:6]
    tpl = tpl.replace("__VER__", ver)
    Path(a.out).write_text(tpl.replace("/*__DATA__*/[]", js), encoding="utf-8")
    pwa = Path(__file__).with_name("pwa")
    if pwa.is_dir():
        od = Path(a.out).resolve().parent
        for f in ("manifest.webmanifest", "icon-192.png", "icon-512.png", "icon-180.png"):
            shutil.copy(pwa / f, od / f)
        (od / "sw.js").write_text((pwa / "sw.js.tpl").read_text().replace("__VER__", ver))
    tot = {k: sum(d["stats"][k] for d in data) for k in data[0]["stats"]}
    print("bagian: %d | penanda: %s | ukuran: %.0f KB" % (len(data), tot, Path(a.out).stat().st_size / 1024))

if __name__ == "__main__":
    main()
