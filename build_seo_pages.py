#!/usr/bin/env python3
"""Bangun halaman landing statis (SEO) dari data mirror ke dist_pages/.

Aplikasi utama adalah SPA: semua isi dimuat lewat JavaScript sehingga hanya ada satu URL yang
bisa diindeks. Skrip ini membuat halaman HTML statis berisi data nyata (tanpa JS) untuk kueri
long-tail, mis. "formasi cpns 2026 s-1 informatika", "formasi cpns 2026 jawa barat",
"formasi cpns 2026 kementerian keuangan", lalu memperbarui sitemap.xml.

Hanya stdlib Python (sesuai aturan proyek: tanpa pip install).
Pemakaian: python build_seo_pages.py --dist dist_pages
"""
import argparse
import html
import json
import os
import re
import shutil
import sys
import unicodedata
from collections import defaultdict
from urllib.parse import quote

ROOT = os.path.dirname(os.path.abspath(__file__))
SITE = "https://formasicpns.my.id"
DATA_DIR = os.path.join(ROOT, "data")
LOC_INDEX = os.path.join(ROOT, "mobile_pwa", "location_index.json")
SKD_2024 = os.path.join(ROOT, "mobile_pwa", "skd_2024.json")
APP_JS = os.path.join(ROOT, "mobile_pwa", "app.js")

MIN_FORMASI_JURUSAN = 12   # jurusan dengan formasi lebih sedikit tidak dibuatkan halaman (thin content)
MAX_JURUSAN_PAGES = 500
MIN_FORMASI_JABATAN = 12   # idem untuk halaman per jabatan
TABLE_ROWS = 40
HOME_JURUSAN_LINKS = 36

SHORT_INS = {
    "Kementerian Kehutanan": "Kemenhut",
    "Kementerian Kesehatan": "Kemenkes",
    "Kementerian Imigrasi dan Pemasyarakatan": "Kemenimipas",
    "Kementerian Pendidikan Tinggi, Sains, dan Teknologi": "Kemdiktisaintek",
    "Badan Pusat Statistik": "BPS",
    "Kementerian Agama": "Kemenag",
    "Mahkamah Agung RI": "Mahkamah Agung",
    "Kementerian Pendidikan Dasar dan Menengah": "Kemendikdasmen",
    "Kementerian Pertanian": "Kementan",
    "Kementerian Kelautan dan Perikanan": "KKP",
    "Kementerian Keuangan": "Kemenkeu",
    "Kementerian Hukum": "Kemenkum",
    "Kementerian Hak Asasi Manusia": "KemenHAM",
    "Badan Pengawasan Keuangan dan Pembangunan": "BPKP",
    "Badan Pemeriksa Keuangan": "BPK",
    "Badan Gizi Nasional": "BGN",
    "Kementerian Koperasi": "Kemenkop",
    "Badan Siber dan Sandi Negara": "BSSN",
    "Kejaksaan Republik Indonesia": "Kejaksaan RI",
    "Kementerian Luar Negeri": "Kemlu",
    "Badan Intelijen Negara": "BIN",
    "Kepolisian Negara": "Polri",
    "Kementerian Kependudukan Dan Pembangunan Keluarga/Badan Kependudukan Dan Keluarga Berencana Nasional": "BKKBN",
}
SLUG_OVERRIDE = {
    "Kementerian Kependudukan Dan Pembangunan Keluarga/Badan Kependudukan Dan Keluarga Berencana Nasional": "bkkbn-kemendukbangga",
    "Kementerian Pendidikan Tinggi, Sains, dan Teknologi": "kemdiktisaintek",
}
SMALL_WORDS = {"dan", "di", "ke", "dari", "yang", "untuk", "pada", "atau", "dengan", "dalam"}
ROMAN = re.compile(r"^(?:I|II|III|IV|V|VI|VII|VIII|IX|X)$")
PREFIX_RE = re.compile(r"^(S-\d|D-[IV]+|SMA|SMK|SLTA|SLTP|SMP|PROFESI|SPESIALIS|SP-\d)\s+")
GENERIC = {"ILMU", "TEKNIK", "DAN", "STUDI", "PROGRAM", "JURUSAN"}


# ---------------------------------------------------------------- helpers
def esc(s):
    return html.escape(str(s), quote=True)


def slugify(text):
    t = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    t = re.sub(r"[^a-zA-Z0-9]+", "-", t.lower()).strip("-")
    return t or "x"


def title_case(text):
    out = []
    for i, w in enumerate(re.split(r"(\s+)", str(text).strip())):
        if not w or w.isspace():
            out.append(w)
            continue
        base = w.strip("(),.:;")
        low = w.lower()
        if i > 0 and low in SMALL_WORDS:
            out.append(low)
        elif ROMAN.match(base) or any(c.isdigit() for c in base):
            out.append(w.upper())
        elif len(base) <= 2 and base.isalpha():
            out.append(w.upper())
        elif "-" in w:
            out.append("-".join(p.capitalize() if len(p) > 2 else p.upper() for p in w.split("-")))
        else:
            out.append(w.capitalize())
    return "".join(out)


def jurusan_label(name):
    m = PREFIX_RE.match(name)
    if not m:
        return title_case(name)
    return m.group(1).upper() + " " + title_case(name[m.end():])


def rp(n):
    n = int(round(n))
    if n >= 1_000_000:
        v = f"{n / 1_000_000:.1f}".rstrip("0").rstrip(".").replace(".", ",")
        return f"Rp {v} Jt"
    return "Rp " + f"{n:,}".replace(",", ".")


def num(n):
    return f"{int(n):,}".replace(",", ".")


def norm_key(s):
    return re.sub(r"\s+", " ", str(s or "").strip()).upper()


def loc_hash(s):
    """Port locHashKey() dari app.js (FNV-1a + djb2 pada byte UTF-8)."""
    h1, h2 = 0x811C9DC5, 0x01000193
    for b in str(s).encode("utf-8"):
        h1 = ((h1 ^ b) * 0x01000193) & 0xFFFFFFFF
        h2 = ((h2 * 33) ^ b) & 0xFFFFFFFF
    return f"{h1:08x}{h2 & 0xFFFF:04x}"


def variant_key(name):
    up = name.upper().strip()
    m = PREFIX_RE.match(up)
    prefix = m.group(1) if m else ""
    prog = up[m.end():] if m else up
    words = {w for w in re.split(r"[^A-Z0-9]+", prog) if w and w not in GENERIC}
    return f"{prefix}|{' '.join(sorted(words))}" if words else ""


def parse_date(updated_at):
    months = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "mei": 5, "may": 5, "jun": 6, "jul": 7, "agu": 8,
              "aug": 8, "sep": 9, "okt": 10, "oct": 10, "nov": 11, "des": 12, "dec": 12}
    m = re.match(r"\s*(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", updated_at or "")
    if m and m.group(2)[:3].lower() in months:
        return f"{m.group(3)}-{months[m.group(2)[:3].lower()]:02d}-{int(m.group(1)):02d}"
    import datetime
    return datetime.date.today().isoformat()


# ---------------------------------------------------------------- data
def load_data():
    with open(os.path.join(DATA_DIR, "manifest.json"), encoding="utf-8") as f:
        manifest = json.load(f)
    items = []
    for part in manifest["parts"]:
        with open(os.path.join(DATA_DIR, part), encoding="utf-8") as f:
            items.extend(json.load(f)["items"])
    stats = {}
    try:
        with open(os.path.join(DATA_DIR, "bkn_stats.json"), encoding="utf-8") as f:
            sj = json.load(f)
        stats = {r["instansi"]: r for r in sj.get("items", [])}
        stats_updated = sj.get("updated_at", "")
    except (OSError, ValueError):
        stats_updated = ""
    with open(LOC_INDEX, encoding="utf-8") as f:
        loc = json.load(f)
    return manifest, items, stats, stats_updated, loc


def enrich(items, loc):
    provinces, cities, lmap = loc["provinces"], loc["cities"], loc["map"]
    resolved = 0
    for it in items:
        it["jurs"] = list(dict.fromkeys(p.strip() for p in it["pend"].split("|") if p.strip()))
        parts = [p.strip() for p in it["lok"].split("|")]
        it["unit"] = parts[1] if len(parts) > 1 and parts[1] else parts[0]
        entry = lmap.get(loc_hash(f"{norm_key(it['ins'])}||{norm_key(it['lok'])}"))
        it["prov"], it["city"] = None, None
        if entry:
            scope, city_idx, prov_idx = entry[0], entry[1], entry[2]
            if scope == 1 and 0 <= city_idx < len(cities):
                it["city"] = cities[city_idx][1]
                prov_idx = cities[city_idx][2]
            if scope in (1, 2) and 0 <= prov_idx < len(provinces):
                it["prov"] = provinces[prov_idx][1]
                resolved += 1
    return resolved


def aggregate_rows(items, limit):
    """Gabungkan per (instansi, jabatan): total kuota, jumlah lokasi, rentang gaji & usia."""
    g = {}
    for it in items:
        k = (it["ins"], it["jab"])
        r = g.setdefault(k, {"ins": it["ins"], "jab": it["jab"], "kuota": 0, "n": 0, "units": set(),
                             "gmin": it["gmin"], "gmax": it["gmax"], "umin": it["umin"], "umax": it["umax"]})
        r["kuota"] += it["jml"]
        r["n"] += 1
        r["units"].add(it["unit"])
        r["gmin"] = min(r["gmin"], it["gmin"])
        r["gmax"] = max(r["gmax"], it["gmax"])
        r["umin"] = min(r["umin"], it["umin"])
        r["umax"] = max(r["umax"], it["umax"])
    rows = sorted(g.values(), key=lambda r: (-r["kuota"], r["jab"]))
    return rows[:limit], len(g)


def summarize(items):
    gm = [i["gmin"] for i in items if i["gmin"] > 0]
    gx = [i["gmax"] for i in items if i["gmax"] > 0]
    return {
        "formasi": len(items),
        "kuota": sum(i["jml"] for i in items),
        "instansi": len({i["ins"] for i in items}),
        "jabatan": len({(i["ins"], i["jab"]) for i in items}),
        "gmin": min(gm) if gm else 0,
        "gmax": max(gx) if gx else 0,
        "umax": max((i["umax"] for i in items), default=0),
    }


# ---------------------------------------------------------------- html
CSS = """
:root{--bg:#f7f5f0;--surface:#fff;--ink:#141a18;--muted:#5b645f;--line:#dcd6c9;--primary:#0f5c52;--primary-ink:#0c4b43;--soft:#e5f1ef}
@media (prefers-color-scheme:dark){:root{--bg:#101614;--surface:#18201d;--ink:#eef2ef;--muted:#9fb0a8;--line:#2c3733;--primary:#2dd4bf;--primary-ink:#5eead4;--soft:#13352f}}
*{box-sizing:border-box}body{margin:0;font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;background:var(--bg);color:var(--ink);line-height:1.55}
a{color:var(--primary-ink)}header.top{background:var(--surface);border-bottom:1px solid var(--line)}
.wrap{max-width:980px;margin:0 auto;padding:0 16px}.top .wrap{display:flex;align-items:center;justify-content:space-between;gap:12px;min-height:56px}
.brand{font-weight:800;text-decoration:none;color:var(--ink)}.nav a{margin-left:14px;font-weight:600;font-size:.9rem;text-decoration:none}
nav.crumbs{font-size:.8rem;color:var(--muted);padding:14px 0 0}nav.crumbs a{color:var(--muted)}
h1{font-size:clamp(1.35rem,3.6vw,1.85rem);line-height:1.2;margin:10px 0 8px;letter-spacing:-.02em}
h2{font-size:1.1rem;margin:28px 0 10px}.lead{color:var(--muted);margin:0 0 16px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:16px 0}
.stat{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:12px 14px}.stat b{display:block;font-size:1.3rem}.stat span{font-size:.78rem;color:var(--muted)}
.cta{display:inline-flex;align-items:center;justify-content:center;text-align:center;min-height:48px;padding:10px 20px;border-radius:10px;background:var(--primary);color:#fff;font-weight:800;text-decoration:none;margin:6px 0}
@media (prefers-color-scheme:dark){.cta{color:#06201b}}
.tablewrap{overflow-x:auto;border:1px solid var(--line);border-radius:10px;background:var(--surface)}
table{border-collapse:collapse;width:100%;font-size:.86rem;min-width:620px}th,td{padding:9px 12px;text-align:left;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:.74rem;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);background:var(--soft)}td.n,th.n{text-align:right;white-space:nowrap}tr:last-child td{border-bottom:0}
.chips{display:flex;flex-wrap:wrap;gap:8px;padding:0;margin:0;list-style:none}.chips a,.chips .chip{display:inline-flex;align-items:center;min-height:44px;padding:0 14px;border:1px solid var(--line);border-radius:999px;background:var(--surface);text-decoration:none;font-size:.85rem;font-weight:600}
.chips small{color:var(--muted);font-weight:500;margin-left:6px}.note{font-size:.8rem;color:var(--muted);margin-top:22px}
.flinks{margin:0 0 10px;line-height:2.2}.flinks a{font-weight:600}
.pro{display:inline-flex;align-items:center;min-height:44px;padding:0 16px;border-radius:10px;border:1px solid var(--primary);font-weight:800;text-decoration:none;margin:6px 0}
footer{margin-top:40px;padding:20px 0 36px;border-top:1px solid var(--line);font-size:.8rem;color:var(--muted)}
"""


def clip(text, limit):
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(",.;:") + "…"


def make_title(label, kuota):
    full = f"Formasi CPNS 2026 {label} ({num(kuota)} Kuota)"
    return full if len(full) <= 68 else f"Formasi CPNS 2026 {label}"


def page(title, desc, path, h1, body, crumbs, date_mod, extra_ld=None):
    url = SITE + path
    desc = clip(desc, 158)
    crumb_ld = {
        "@context": "https://schema.org", "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": n, **({"item": SITE + p} if p else {})}
            for i, (n, p) in enumerate(crumbs)
        ],
    }
    crumb_html = " › ".join(f'<a href="{esc(p)}">{esc(n)}</a>' if p else esc(n) for n, p in crumbs)
    lds = [crumb_ld] + ([extra_ld] if extra_ld else [])
    ld_html = "\n".join(f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False)}</script>' for x in lds)
    return f"""<!DOCTYPE html>
<html lang="id">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<script>if(location.hostname.toLowerCase()==="cpns-radar-2026.pages.dev")location.replace("https://formasicpns.my.id"+location.pathname+location.search+location.hash);</script>
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="robots" content="index, follow, max-snippet:-1, max-image-preview:large">
<link rel="canonical" href="{esc(url)}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="CPNS Radar 2026">
<meta property="og:locale" content="id_ID">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(url)}">
<meta property="og:image" content="{SITE}/og-image.png">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" type="image/svg+xml" href="/icon.svg">
{ld_html}
<style>{CSS}</style>
</head>
<body>
<header class="top"><div class="wrap"><a class="brand" href="/">CPNS Radar 2026</a>
<nav class="nav" aria-label="Navigasi"><a href="/formasi/">Semua Formasi</a><a href="/">Cari Formasi</a></nav></div></header>
<main class="wrap">
<nav class="crumbs" aria-label="Breadcrumb">{crumb_html}</nav>
<h1>{esc(h1)}</h1>
{body}
</main>
<script>document.querySelectorAll('a.brand,nav.crumbs a[href="/"]').forEach(function(a){{a.addEventListener("click",function(){{try{{sessionStorage.setItem("cpns_fresh_home","1")}}catch(e){{}}}})}})</script>
<footer><div class="wrap"><p class="flinks"><a href="/formasi/">Semua formasi</a> · <a href="/formasi/jadwal/">Jadwal CPNS 2026</a> · <a href="/formasi/sepi-pelamar/">Instansi sepi pelamar</a> · <a href="/formasi/nilai-skd-2024/">Nilai SKD 2024</a> · <a href="/tentang/">Tentang &amp; metodologi</a></p>Data publik SSCASN BKN, diperbarui {esc(date_mod)}. CPNS Radar 2026 bukan situs resmi pemerintah; selalu pastikan persyaratan di <a href="https://sscasn.bkn.go.id" rel="noopener">sscasn.bkn.go.id</a>.</div></footer>
</body>
</html>
"""


def stats_html(s, extra=None):
    cells = [(num(s["kuota"]), "Total kebutuhan (kuota)"), (num(s["formasi"]), "Formasi jabatan")]
    if s["instansi"] > 1:
        cells.append((num(s["instansi"]), "Instansi membuka"))
    if s["gmax"]:
        cells.append((f"{rp(s['gmin'])} – {rp(s['gmax'])}", "Estimasi gaji/bulan"))
    cells += extra or []
    return '<div class="stats">' + "".join(f'<div class="stat"><b>{esc(a)}</b><span>{esc(b)}</span></div>' for a, b in cells) + "</div>"


def table_html(rows, total_groups, show_ins=True, jab_link=None):
    if not rows:
        return ""
    head = "<tr><th>Jabatan</th>" + ("<th>Instansi</th>" if show_ins else "") + '<th class="n">Kuota</th><th class="n">Lokasi</th><th>Gaji / bulan</th><th>Usia</th></tr>'
    body = []
    for r in rows:
        gaji = f"{rp(r['gmin'])} – {rp(r['gmax'])}" if r["gmax"] else "-"
        body.append(
            f"<tr><td>{jab_cell(r['jab'], jab_link)}</td>"
            + (f"<td>{esc(SHORT_INS.get(r['ins'], r['ins']))}</td>" if show_ins else "")
            + f'<td class="n">{num(r["kuota"])}</td><td class="n">{num(len(r["units"]))}</td>'
            f"<td>{esc(gaji)}</td><td>{r['umin']}–{r['umax']} thn</td></tr>"
        )
    more = f'<p class="note">Menampilkan {len(rows)} dari {num(total_groups)} jabatan, diurutkan dari kuota terbanyak. Gunakan pencarian untuk daftar lengkap dan filter lokasi/usia.</p>' if total_groups > len(rows) else ""
    return f'<div class="tablewrap"><table>{head}{"".join(body)}</table></div>{more}'


def jab_cell(jab, jab_link):
    href = jab_link(jab) if jab_link else None
    return f'<a href="{esc(href)}">{esc(title_case(jab))}</a>' if href else esc(title_case(jab))


def simple_table(head, rows, num_cols=()):
    th = "".join(f'<th class="n">{esc(h)}</th>' if i in num_cols else f"<th>{esc(h)}</th>" for i, h in enumerate(head))
    trs = "".join("<tr>" + "".join(f'<td class="n">{c}</td>' if i in num_cols else f"<td>{c}</td>" for i, c in enumerate(r)) + "</tr>" for r in rows)
    return f'<div class="tablewrap"><table><tr>{th}</tr>{trs}</table></div>'


def base_jabatan(jab):
    n = norm_key(jab)
    return n.split(" - ")[0].strip() if " - " in n else n


def load_schedule():
    """Ambil CPNS_SCHEDULE_2026 dari app.js agar jadwal di halaman statis selalu sama dengan aplikasi."""
    try:
        with open(APP_JS, encoding="utf-8") as f:
            src = f.read()
    except OSError:
        return []
    m = re.search(r"const CPNS_SCHEDULE_2026 = \[(.*?)\];", src, re.S)
    if not m:
        return []
    return [dict(zip(("name", "start", "end", "label"), t)) for t in re.findall(
        r'name:\s*"([^"]+)",\s*start:\s*"([^"]+)",\s*end:\s*"([^"]+)",\s*label:\s*"([^"]+)"', m.group(1))]


def chips_html(links):
    if not links:
        return ""
    def chip(t, h, c):
        inner = f"{esc(t)}{f'<small>{esc(c)}</small>' if c else ''}"
        return f'<li><a href="{esc(h)}">{inner}</a></li>' if h else f'<li><span class="chip">{inner}</span></li>'
    return '<ul class="chips">' + "".join(chip(t, h, c) for t, h, c in links) + "</ul>"


def write(dist, path, content):
    out = os.path.join(dist, path.strip("/").replace("/", os.sep), "index.html") if path != "/" else os.path.join(dist, "index.html")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


# ---------------------------------------------------------------- build
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dist", default=os.path.join(ROOT, "dist_pages"))
    args = ap.parse_args()
    dist = os.path.abspath(args.dist)
    if not os.path.isfile(os.path.join(dist, "index.html")):
        sys.exit(f"dist belum dibangun: {dist}/index.html tidak ada (jalankan deploy_cloudflare.ps1)")

    manifest, items, stats, stats_updated, loc = load_data()
    resolved = enrich(items, loc)
    date_mod = parse_date(manifest.get("updated_at", ""))
    print(f"{len(items)} formasi, {resolved} punya provinsi ({resolved * 100 // len(items)}%)")

    total = summarize(items)
    urls = [("/", "1.0", "daily"), ("/formasi/", "0.9", "daily")]

    # ---- group
    by_ins, by_prov, by_jur = defaultdict(list), defaultdict(list), defaultdict(list)
    for it in items:
        by_ins[it["ins"]].append(it)
        if it["prov"]:
            by_prov[it["prov"]].append(it)
        for j in it["jurs"]:
            by_jur[j].append(it)

    ins_slugs = {n: SLUG_OVERRIDE.get(n) or slugify(n) for n in by_ins}
    prov_slugs = {n: slugify(n) for n in by_prov}
    jur_names = [n for n, v in sorted(by_jur.items(), key=lambda kv: -sum(i["jml"] for i in kv[1]))
                 if len(v) >= MIN_FORMASI_JURUSAN][:MAX_JURUSAN_PAGES]
    jur_slugs, used = {}, set()
    for n in jur_names:
        s = slugify(n)
        while s in used:
            s += "-2"
        used.add(s)
        jur_slugs[n] = s

    ins_path = lambda n: f"/formasi/instansi/{ins_slugs[n]}/"
    prov_path = lambda n: f"/formasi/provinsi/{prov_slugs[n]}/"
    jur_path = lambda n: f"/formasi/jurusan/{jur_slugs[n]}/"
    app_link = lambda **kw: "/?" + "&".join(f"{k}={quote(str(v))}" for k, v in kw.items())

    # ---- jabatan (dikelompokkan per nama dasar, tanpa spesialisasi " - ...")
    by_jab = defaultdict(list)
    for it in items:
        by_jab[base_jabatan(it["jab"])].append(it)
    jab_names = [n for n, v in sorted(by_jab.items(), key=lambda kv: -sum(i["jml"] for i in kv[1]))
                 if len(v) >= MIN_FORMASI_JABATAN]
    jab_slugs, used = {}, set()
    for n in jab_names:
        sl = slugify(n)
        while sl in used:
            sl += "-2"
        used.add(sl)
        jab_slugs[n] = sl
    jab_path = lambda n: f"/formasi/jabatan/{jab_slugs[n]}/"
    jab_link = lambda jab: jab_path(base_jabatan(jab)) if base_jabatan(jab) in jab_slugs else None

    # ---- rangkuman SKD 2024 per instansi (hanya agregat; rincian per jabatan tetap fitur PRO di aplikasi)
    skd_sum = {}
    try:
        with open(SKD_2024, encoding="utf-8") as f:
            skd_raw = json.load(f).get("by_ins_jab", {})
    except (OSError, ValueError):
        skd_raw = {}
    skd_group = defaultdict(list)
    for k, v in skd_raw.items():
        skd_group[k.split("||")[0]].append(v)
    for name in by_ins:
        rows_ = skd_group.get(norm_key(name))
        if not rows_:
            continue
        meds = sorted(r["med_low"] for r in rows_)
        skd_sum[name] = {
            "nj": len(rows_), "f": sum(r["f"] for r in rows_), "pl": sum(r["pl"] for r in rows_),
            "low": min(r["min_low"] for r in rows_), "tight": max(r["max_low"] for r in rows_),
            "med": meds[len(meds) // 2] if len(meds) % 2 else round((meds[len(meds) // 2 - 1] + meds[len(meds) // 2]) / 2),
            "top": max(r["max_top"] for r in rows_),
            "b1": sum(1 for m in meds if m < 350), "b2": sum(1 for m in meds if 350 <= m < 400), "b3": sum(1 for m in meds if m >= 400),
            "eks": sorted({r["eks"] for r in rows_ if r.get("eks")}),
        }
    skd_path = lambda n: f"/formasi/nilai-skd-2024/{ins_slugs[n]}/"

    # ---- instansi
    for name, its in by_ins.items():
        s = summarize(its)
        short = SHORT_INS.get(name, name)
        rows, ng = aggregate_rows(its, TABLE_ROWS)
        st = stats.get(name)
        extra = []
        if st:
            extra.append((num(st["pelamar"]), "Pelamar terdaftar (BKN)"))
        jens = defaultdict(int)
        for i in its:
            for g in i["grp"].split("|"):
                jens[g.strip()] += i["jml"]
        top_prov = sorted(((p, sum(i["jml"] for i in v if i["ins"] == name)) for p, v in by_prov.items()), key=lambda x: -x[1])
        top_prov = [(p, k) for p, k in top_prov if k > 0][:12]
        top_jur = defaultdict(int)
        for i in its:
            for j in i["jurs"]:
                if j in jur_slugs:
                    top_jur[j] += i["jml"]
        jur_links = [(jurusan_label(j), jur_path(j), f"{num(k)} kuota") for j, k in sorted(top_jur.items(), key=lambda x: -x[1])[:16]]
        jenjang_txt = ", ".join(f"{g} ({num(k)})" for g, k in sorted(jens.items(), key=lambda x: -x[1])[:4] if g)
        intro = (f"{name} membuka {num(s['formasi'])} formasi dengan total kebutuhan {num(s['kuota'])} pegawai pada seleksi CPNS 2026"
                 f" untuk {num(s['jabatan'])} jabatan berbeda.")
        if jenjang_txt:
            intro += f" Kebutuhan terbanyak menurut jenjang pendidikan: {jenjang_txt}."
        if st and st.get("submit"):
            intro += f" Per {stats_updated or 'data terakhir'}, tercatat {num(st['pelamar'])} pelamar dan {num(st['submit'])} sudah submit di instansi ini."
        title = make_title(short, s["kuota"])
        desc = (f"Daftar formasi CPNS 2026 {name}: {num(s['formasi'])} formasi, {num(s['kuota'])} kuota, "
                f"gaji {rp(s['gmin'])}–{rp(s['gmax'])}. Cek jabatan, jurusan, dan lokasi penempatan.")
        body = (f'<p class="lead">{esc(intro)}</p>{stats_html(s, extra)}'
                f'<a class="cta" href="{esc(app_link(instansi=name))}">Cari formasi {esc(short)} sesuai jurusan Anda →</a>'
                f"<h2>Jabatan dengan kuota terbanyak di {esc(short)}</h2>{table_html(rows, ng, show_ins=False, jab_link=jab_link)}")
        if jur_links:
            body += f"<h2>Jurusan yang paling banyak dibutuhkan</h2>{chips_html(jur_links)}"
        sk = skd_sum.get(name)
        if sk:
            body += (f"<h2>Acuan nilai SKD 2024 {esc(short)}</h2><p>Pada seleksi CPNS 2024, nilai SKD terendah yang lolos ke tahap berikutnya "
                     f"di instansi ini berkisar <b>{sk['low']}–{sk['tight']}</b> tergantung jabatan, dengan median batas lolos <b>{sk['med']}</b>. "
                     f'<a href="{skd_path(name)}">Lihat rangkuman nilai SKD 2024 {esc(short)} →</a></p>')
        if top_prov:
            body += f"<h2>Sebaran penempatan {esc(short)} per provinsi</h2>" + chips_html(
                [(p, prov_path(p), f"{num(k)} kuota") for p, k in top_prov])
        path = ins_path(name)
        write(dist, path, page(title, desc, path, f"Formasi CPNS 2026 {name}", body,
                               [("Beranda", "/"), ("Formasi CPNS 2026", "/formasi/"), (short, None)], date_mod))
        urls.append((path, "0.8", "daily"))

    # ---- provinsi
    for name, its in by_prov.items():
        s = summarize(its)
        rows, ng = aggregate_rows(its, TABLE_ROWS)
        ins_k = defaultdict(int)
        city_k = defaultdict(int)
        jur_k = defaultdict(int)
        for i in its:
            ins_k[i["ins"]] += i["jml"]
            if i["city"]:
                city_k[i["city"]] += i["jml"]
            for j in i["jurs"]:
                if j in jur_slugs:
                    jur_k[j] += i["jml"]
        top_ins = sorted(ins_k.items(), key=lambda x: -x[1])[:12]
        top_city = sorted(city_k.items(), key=lambda x: -x[1])[:10]
        intro = (f"Di wilayah {name}, seleksi CPNS 2026 membuka {num(s['formasi'])} formasi dengan total kebutuhan {num(s['kuota'])} pegawai "
                 f"dari {num(s['instansi'])} instansi pusat")
        if top_ins:
            intro += f"; terbanyak dari {SHORT_INS.get(top_ins[0][0], top_ins[0][0])} ({num(top_ins[0][1])} kuota)"
        intro += "."
        title = make_title(name, s["kuota"])
        desc = (f"Formasi CPNS 2026 penempatan {name}: {num(s['formasi'])} formasi, {num(s['kuota'])} kuota dari "
                f"{num(s['instansi'])} instansi. Lihat jabatan, jurusan, dan gaji per formasi.")
        body = (f'<p class="lead">{esc(intro)}</p>{stats_html(s)}'
                f'<a class="cta" href="{esc(app_link(lokasi=name))}">Cari formasi di {esc(name)} sesuai jurusan Anda →</a>'
                f"<h2>Jabatan dengan kuota terbanyak di {esc(name)}</h2>{table_html(rows, ng, jab_link=jab_link)}"
                f"<h2>Instansi dengan kebutuhan terbanyak di {esc(name)}</h2>"
                + chips_html([(SHORT_INS.get(n, n), ins_path(n), f"{num(k)} kuota") for n, k in top_ins]))
        if top_city:
            body += "<h2>Kabupaten/kota dengan penempatan terbanyak</h2>" + chips_html([(c, "", f"{num(k)} kuota") for c, k in top_city])
        jl = [(jurusan_label(j), jur_path(j), f"{num(k)} kuota") for j, k in sorted(jur_k.items(), key=lambda x: -x[1])[:16]]
        if jl:
            body += f"<h2>Jurusan yang paling banyak dibutuhkan di {esc(name)}</h2>{chips_html(jl)}"
        path = prov_path(name)
        write(dist, path, page(title, desc, path, f"Formasi CPNS 2026 {name}", body,
                               [("Beranda", "/"), ("Formasi CPNS 2026", "/formasi/"), (name, None)], date_mod))
        urls.append((path, "0.8", "daily"))

    # ---- jurusan
    vgroups = defaultdict(list)
    for n in by_jur:
        k = variant_key(n)
        if k:
            vgroups[k].append(n)
    for name in jur_names:
        its = by_jur[name]
        s = summarize(its)
        label = jurusan_label(name)
        rows, ng = aggregate_rows(its, TABLE_ROWS)
        ins_k = defaultdict(int)
        prov_k = defaultdict(int)
        for i in its:
            ins_k[i["ins"]] += i["jml"]
            if i["prov"]:
                prov_k[i["prov"]] += i["jml"]
        top_ins = sorted(ins_k.items(), key=lambda x: -x[1])[:12]
        top_prov = sorted(prov_k.items(), key=lambda x: -x[1])[:10]
        similar = [(jurusan_label(o), jur_path(o), f"{num(sum(i['jml'] for i in by_jur[o]))} kuota")
                   for o in sorted(vgroups.get(variant_key(name), []), key=lambda o: -len(by_jur[o]))
                   if o != name and o in jur_slugs][:6]
        intro = (f"Lulusan {label} bisa melamar {num(s['formasi'])} formasi CPNS 2026 dengan total kebutuhan {num(s['kuota'])} pegawai "
                 f"di {num(s['instansi'])} instansi.")
        if top_ins:
            intro += f" Instansi dengan kuota terbanyak untuk jurusan ini: {SHORT_INS.get(top_ins[0][0], top_ins[0][0])} ({num(top_ins[0][1])})."
        title = make_title(label, s["kuota"])
        desc = (f"Formasi CPNS 2026 untuk lulusan {label}: {num(s['formasi'])} formasi, {num(s['kuota'])} kuota di "
                f"{num(s['instansi'])} instansi. Cek jabatan, gaji, batas usia, dan lokasi penempatan.")
        body = (f'<p class="lead">{esc(intro)}</p>{stats_html(s)}'
                f'<a class="cta" href="{esc(app_link(jurusan=name))}">Cek peluang {esc(label)} sesuai lokasi dan usia Anda →</a>'
                f"<h2>Jabatan yang menerima {esc(label)}</h2>{table_html(rows, ng, jab_link=jab_link)}"
                f"<h2>Instansi yang membuka formasi untuk {esc(label)}</h2>"
                + chips_html([(SHORT_INS.get(n, n), ins_path(n), f"{num(k)} kuota") for n, k in top_ins]))
        if top_prov:
            body += f"<h2>Provinsi dengan formasi {esc(label)} terbanyak</h2>" + chips_html(
                [(p, prov_path(p), f"{num(k)} kuota") for p, k in top_prov])
        if similar:
            body += ("<h2>Nama jurusan yang mirip</h2><p class=\"lead\">Formasi hanya menerima nama program studi yang tertulis persis di ijazah. "
                     "Periksa juga nama berikut yang sering dianggap sama:</p>" + chips_html(similar))
        path = jur_path(name)
        write(dist, path, page(title, desc, path, f"Formasi CPNS 2026 untuk {label}", body,
                               [("Beranda", "/"), ("Formasi CPNS 2026", "/formasi/"), (label, None)], date_mod))
        urls.append((path, "0.7", "daily"))

    # ---- jabatan
    for name in jab_names:
        its = by_jab[name]
        s = summarize(its)
        label = title_case(name)
        rows, ng = aggregate_rows(its, TABLE_ROWS)
        ins_k, prov_k, jur_k, jens = defaultdict(int), defaultdict(int), defaultdict(int), defaultdict(int)
        for i in its:
            ins_k[i["ins"]] += i["jml"]
            if i["prov"]:
                prov_k[i["prov"]] += i["jml"]
            for j in i["jurs"]:
                if j in jur_slugs:
                    jur_k[j] += i["jml"]
            for g in i["grp"].split("|"):
                if g.strip():
                    jens[g.strip()] += i["jml"]
        top_ins = sorted(ins_k.items(), key=lambda x: -x[1])[:12]
        intro = (f"Jabatan {label} dibuka di {num(s['instansi'])} instansi pada seleksi CPNS 2026, dengan {num(s['formasi'])} formasi "
                 f"dan total kebutuhan {num(s['kuota'])} pegawai.")
        if s["gmax"]:
            intro += f" Estimasi gaji per bulan {rp(s['gmin'])}–{rp(s['gmax'])}."
        jt = ", ".join(f"{g} ({num(k)})" for g, k in sorted(jens.items(), key=lambda x: -x[1])[:4])
        if jt:
            intro += f" Kebutuhan menurut jenjang pendidikan: {jt}."
        title = make_title(label, s["kuota"])
        desc = (f"Formasi CPNS 2026 jabatan {label}: {num(s['formasi'])} formasi, {num(s['kuota'])} kuota di {num(s['instansi'])} instansi"
                + (f", gaji {rp(s['gmin'])}–{rp(s['gmax'])}" if s["gmax"] else "") + ". Cek syarat jurusan dan lokasi penempatan.")
        body = (f'<p class="lead">{esc(intro)}</p>{stats_html(s)}'
                f'<a class="cta" href="{esc(app_link(q=label))}">Cek formasi {esc(label)} sesuai jurusan dan lokasi Anda →</a>'
                f"<h2>Formasi {esc(label)} per instansi</h2>{table_html(rows, ng)}"
                f"<h2>Instansi yang membuka jabatan {esc(label)}</h2>"
                + chips_html([(SHORT_INS.get(n, n), ins_path(n), f"{num(k)} kuota") for n, k in top_ins]))
        jl = [(jurusan_label(j), jur_path(j), f"{num(k)} kuota") for j, k in sorted(jur_k.items(), key=lambda x: -x[1])[:16]]
        if jl:
            body += f"<h2>Jurusan yang diterima untuk {esc(label)}</h2>{chips_html(jl)}"
        tp = sorted(prov_k.items(), key=lambda x: -x[1])[:10]
        if tp:
            body += f"<h2>Provinsi penempatan {esc(label)} terbanyak</h2>" + chips_html([(pv, prov_path(pv), f"{num(k)} kuota") for pv, k in tp])
        path = jab_path(name)
        write(dist, path, page(title, desc, path, f"Formasi CPNS 2026 Jabatan {label}", body,
                               [("Beranda", "/"), ("Formasi CPNS 2026", "/formasi/"), (label, None)], date_mod))
        urls.append((path, "0.7", "daily"))

    # ---- instansi paling sepi pelamar (statistik BKN per instansi)
    stat_date = parse_date(stats_updated) if stats_updated else date_mod
    sepi = []
    for name, its in by_ins.items():
        st = stats.get(name)
        kuota = sum(i["jml"] for i in its)
        if st and kuota:
            sepi.append((name, kuota, st["pelamar"], st.get("submit", 0)))
    if sepi:
        sepi.sort(key=lambda r: r[2] / r[1])
        ratio = lambda a, b: f"{a / b:,.1f}".replace(",", "#").replace(".", ",").replace("#", ".")
        rows_html = [[str(i + 1), f'<a href="{ins_path(n)}">{esc(SHORT_INS.get(n, n))}</a>', num(k), num(pl), num(sb),
                      f"<b>{ratio(pl, k)}</b>", ratio(sb, k)] for i, (n, k, pl, sb) in enumerate(sepi)]
        top3 = ", ".join(f"{SHORT_INS.get(n, n)} ({ratio(pl, k)} pelamar per kursi)" for n, k, pl, _ in sepi[:3])
        date_txt = stats_updated.split(" ")[0:3]
        date_txt = " ".join(date_txt) if stats_updated else date_mod
        body = (f'<p class="lead">Per {esc(stats_updated or date_mod)}, instansi dengan pelamar paling sedikit dibandingkan kuotanya adalah {esc(top3)}. '
                "Tabel di bawah mengurutkan seluruh instansi CPNS 2026 dari yang paling sepi pelamar.</p>"
                '<a class="cta" href="/?tab=pelamar">Lihat radar &amp; tren pelamar lengkap di aplikasi →</a>'
                "<h2>Peringkat instansi berdasarkan pelamar per kursi</h2>"
                + simple_table(["#", "Instansi", "Kuota", "Pelamar", "Sudah submit", "Pelamar / kursi", "Submit / kursi"], rows_html, num_cols=(0, 2, 3, 4, 5, 6))
                + "<h2>Cara membaca tabel ini</h2><ul>"
                "<li><b>Pelamar / kursi</b> = jumlah pelamar terdaftar di instansi dibagi total kuota instansi. Makin kecil, makin sepi.</li>"
                "<li>Pelamar yang <b>belum submit</b> masih bisa berpindah instansi, jadi angka submit lebih stabil daripada angka pelamar.</li>"
                "<li>BKN hanya merilis statistik per instansi, bukan per formasi. Di dalam instansi yang ramai tetap bisa ada formasi yang sepi, dan sebaliknya. "
                "Bandingkan juga jumlah jurusan yang diterima dan syarat tambahan di aplikasi.</li></ul>")
        path = "/formasi/sepi-pelamar/"
        write(dist, path, page(f"Instansi CPNS 2026 Paling Sepi Pelamar (Update {date_txt})",
                               f"Peringkat {len(sepi)} instansi CPNS 2026 dari yang paling sepi pelamar per kursi, data BKN per {stats_updated or date_mod}. "
                               f"Terendah: {SHORT_INS.get(sepi[0][0], sepi[0][0])}.",
                               path, "Instansi CPNS 2026 Paling Sepi Pelamar", body,
                               [("Beranda", "/"), ("Formasi CPNS 2026", "/formasi/"), ("Sepi pelamar", None)], stat_date))
        urls.append((path, "0.8", "hourly"))

    # ---- nilai SKD 2024 (rangkuman per instansi)
    if skd_sum:
        pro_note = ('<p>Rincian nilai per jabatan dan per lokasi, termasuk perbandingan dengan skor tryout Anda, tersedia di '
                    '<a href="/?claim=pro">CPNS Radar PRO</a>.</p>')
        for name, sk in skd_sum.items():
            short = SHORT_INS.get(name, name)
            eks = (f" Data 2024 diambil dari {', '.join(sk['eks'])} (nama instansi saat itu)." if sk["eks"] else "")
            intro = (f"Rangkuman nilai SKD CPNS 2024 {name}: dari {num(sk['pl'])} peserta yang lolos ke tahap berikutnya (kode P/L) di "
                     f"{num(sk['nj'])} jabatan, nilai terendah yang masih lolos berkisar {sk['low']}–{sk['tight']} tergantung jabatan, "
                     f"dengan median batas lolos {sk['med']}. Nilai tertinggi yang tercatat {sk['top']}.{eks}")
            cells = [(str(sk["low"]), "Batas lolos terendah"), (str(sk["med"]), "Median batas lolos"),
                     (str(sk["tight"]), "Batas lolos tertinggi"), (str(sk["top"]), "Nilai tertinggi P/L")]
            stats_box = '<div class="stats">' + "".join(f'<div class="stat"><b>{esc(a)}</b><span>{esc(b)}</span></div>' for a, b in cells) + "</div>"
            dist_tbl = simple_table(["Median batas lolos jabatan", "Jumlah jabatan"],
                                    [["di bawah 350 (relatif longgar)", num(sk["b1"])], ["350–399 (ketat)", num(sk["b2"])], ["400 ke atas (sangat ketat)", num(sk["b3"])]],
                                    num_cols=(1,))
            body = (f'<p class="lead">{esc(intro)}</p>{stats_box}'
                    f'<a class="cta" href="{esc(app_link(instansi=name))}">Lihat formasi {esc(short)} 2026 →</a>'
                    f"<h2>Sebaran tingkat kesulitan per jabatan</h2>{dist_tbl}"
                    "<h2>Cara memakai angka ini</h2><ul>"
                    "<li><b>Batas lolos</b> adalah nilai SKD terendah peserta yang lolos ke SKB pada sebuah jabatan. Targetkan skor tryout di atas median, bukan hanya di atas ambang batas.</li>"
                    "<li>Ambang batas SKD 2024 adalah TWK 65, TIU 80, dan TKP 166 (total 311). Lolos ambang batas belum tentu lolos ke SKB karena peserta diperingkat per formasi.</li>"
                    "<li>Formasi dan jumlah pelamar 2026 berbeda dari 2024, jadi gunakan sebagai gambaran persaingan, bukan jaminan.</li></ul>"
                    + pro_note
                    + f'<p><a href="{ins_path(name)}">Formasi CPNS 2026 {esc(short)}</a> · <a href="/formasi/nilai-skd-2024/">Nilai SKD 2024 instansi lain</a></p>')
            path = skd_path(name)
            write(dist, path, page(f"Nilai SKD CPNS 2024 {short}: Batas Lolos & Median",
                                   f"Nilai lolos SKD CPNS 2024 {name}: batas terendah {sk['low']}, median {sk['med']}, tertinggi {sk['top']} dari "
                                   f"{num(sk['pl'])} peserta P/L. Acuan target skor SKD CPNS 2026.",
                                   path, f"Nilai SKD CPNS 2024 {name}", body,
                                   [("Beranda", "/"), ("Nilai SKD 2024", "/formasi/nilai-skd-2024/"), (short, None)], date_mod))
            urls.append((path, "0.7", "weekly"))
        skd_rows = [[f'<a href="{skd_path(n)}">{esc(SHORT_INS.get(n, n))}</a>' + (f"<br><small>data 2024: {esc(', '.join(sk['eks']))}</small>" if sk["eks"] else ""), num(sk["nj"]), num(sk["pl"]), str(sk["low"]), f"<b>{sk['med']}</b>", str(sk["tight"])]
                    for n, sk in sorted(skd_sum.items(), key=lambda kv: -kv[1]["med"])]
        missing = sorted(SHORT_INS.get(n, n) for n in by_ins if n not in skd_sum)
        body = ('<p class="lead">Berapa nilai SKD yang dibutuhkan untuk lolos CPNS? Halaman ini merangkum nilai peserta yang lolos ke SKB (kode P/L) '
                "pada seleksi CPNS 2024, per instansi yang kembali membuka formasi di 2026. Diurutkan dari median batas lolos tertinggi.</p>"
                '<div class="stats"><div class="stat"><b>65</b><span>Ambang batas TWK 2024</span></div><div class="stat"><b>80</b><span>Ambang batas TIU 2024</span></div>'
                '<div class="stat"><b>166</b><span>Ambang batas TKP 2024</span></div><div class="stat"><b>311</b><span>Total ambang batas</span></div></div>'
                "<h2>Nilai lolos SKD 2024 per instansi</h2>"
                + simple_table(["Instansi", "Jabatan berdata", "Peserta P/L", "Batas terendah", "Median batas", "Batas tertinggi"], skd_rows, num_cols=(1, 2, 3, 4, 5))
                + ("<p class=\"note\">Belum ada arsip nilai SKD 2024 untuk: " + esc(", ".join(missing)) + ".</p>" if missing else "")
                + pro_note)
        write(dist, "/formasi/nilai-skd-2024/", page(
            "Nilai SKD CPNS 2024 per Instansi: Batas Lolos & Passing Grade",
            f"Rangkuman nilai lolos SKD CPNS 2024 untuk {len(skd_sum)} instansi: batas lolos terendah, median, dan tertinggi. Ambang batas TWK 65, TIU 80, TKP 166.",
            "/formasi/nilai-skd-2024/", "Nilai SKD CPNS 2024 per Instansi", body,
            [("Beranda", "/"), ("Nilai SKD 2024", None)], date_mod))
        urls.append(("/formasi/nilai-skd-2024/", "0.8", "weekly"))

    # ---- jadwal (diambil dari CPNS_SCHEDULE_2026 di app.js)
    schedule = load_schedule()
    if schedule:
        import datetime
        today = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=7)).date().isoformat()
        def status(st_):
            if today > st_["end"]:
                return "Selesai"
            if today >= st_["start"]:
                return "<b>Sedang berjalan</b>"
            return "Akan datang"
        nxt = next((x for x in schedule if x["start"] > today), None)
        now_ = [x["name"] for x in schedule if x["start"] <= today <= x["end"]]
        lead = "Jadwal lengkap seleksi CPNS 2026 dari pengumuman, pendaftaran SSCASN, seleksi administrasi, SKD, SKB, hingga usul NIP."
        if now_:
            lead += f" Tahap yang sedang berjalan: {', '.join(now_)}."
        if nxt:
            lead += f" Tahap berikutnya: {nxt['name']} ({nxt['label']})."
        body = (f'<p class="lead">{esc(lead)}</p>'
                + simple_table(["Tahapan", "Tanggal", "Status"], [[esc(x["name"]), esc(x["label"]), status(x)] for x in schedule])
                + '<p class="note">Jadwal dapat berubah sewaktu-waktu. Selalu pastikan di pengumuman resmi '
                  '<a href="https://sscasn.bkn.go.id" rel="noopener">sscasn.bkn.go.id</a> dan situs instansi tujuan.</p>'
                + '<a class="cta" href="/?tab=jadwal">Buka linimasa interaktif →</a>'
                + '<h2>Persiapan berikutnya</h2><ul><li>Cek <a href="/formasi/nilai-skd-2024/">nilai lolos SKD 2024 per instansi</a> untuk menentukan target skor.</li>'
                  '<li>Pantau <a href="/formasi/sepi-pelamar/">instansi yang paling sepi pelamar</a>.</li>'
                  '<li>Latihan soal SKD di <a href="/tryout/">tryout CPNS Radar</a>.</li></ul>')
        write(dist, "/formasi/jadwal/", page(
            "Jadwal CPNS 2026 Lengkap: Pendaftaran, SKD, SKB hingga NIP",
            f"Jadwal seleksi CPNS 2026: pendaftaran {schedule[1]['label'] if len(schedule) > 1 else ''}, tahapan administrasi, sanggah, SKD, SKB, sampai usul NIP. Lengkap dengan status terbaru.",
            "/formasi/jadwal/", "Jadwal Seleksi CPNS 2026", body,
            [("Beranda", "/"), ("Jadwal CPNS 2026", None)], date_mod))
        urls.append(("/formasi/jadwal/", "0.8", "daily"))

    # ---- tentang & metodologi
    about = (
        '<p class="lead">CPNS Radar 2026 adalah alat bantu independen untuk mencari dan membandingkan formasi CPNS 2026 berdasarkan jurusan, '
        "lokasi, usia, dan tingkat persaingan. Dikelola oleh @dataupdatee. Situs ini <b>tidak berafiliasi</b> dengan BKN maupun instansi pemerintah mana pun.</p>"
        "<h2>Sumber data</h2><ul>"
        f"<li><b>Formasi CPNS 2026</b>: API publik SSCASN BKN, ditarik otomatis beberapa kali sehari. Saat ini {num(total['formasi'])} formasi, {num(total['kuota'])} kuota, {num(total['instansi'])} instansi.</li>"
        "<li><b>Statistik pelamar</b>: jumlah pelamar dan yang sudah submit per instansi yang dipublikasikan BKN.</li>"
        "<li><b>Rekap resmi instansi</b>: rekap pelamar per formasi yang dipublikasikan instansi (misalnya KKP dan Kemenhut), bila tersedia.</li>"
        "<li><b>Arsip CPNS 2024</b>: rekapitulasi resmi hasil SKD 2024 (peserta berkode P/L) dan rasio pelamar per kursi 2024 untuk jabatan yang sama.</li></ul>"
        "<h2>Cara membaca angka</h2>"
        "<h3>Skor Keterbukaan (12–99)</h3><p>Mengukur seberapa terbuka formasi secara struktur, dari dua hal: jumlah jurusan yang diterima (makin sedikit, makin tinggi skornya) "
        "dan jumlah kuota (makin banyak, makin tinggi). Rumusnya: 0,78 × 100 / (1 + 0,22 × (jumlah jurusan − 1)) + min(25, 7 × log₂(kuota + 1)), dibatasi 12–99.</p>"
        "<p><b>Batasan:</b> skor ini belum memperhitungkan jumlah pelamar, daya tarik lokasi, atau syarat tambahan. Diuji pada 2.503 formasi 2026 yang punya data 2024, "
        "hubungannya dengan rasio pelamar per kursi 2024 tergolong lemah. Pakai sebagai saringan awal, lalu cek data pelamar dan nilai SKD 2024.</p>"
        "<h3>Pelamar per kursi</h3><p>Jumlah pelamar instansi dibagi total kuota instansi. BKN hanya merilis angka per instansi, jadi ini rata-rata seluruh formasi di instansi tersebut. "
        'Lihat <a href="/formasi/sepi-pelamar/">peringkat instansi paling sepi pelamar</a>.</p>'
        "<h3>Nilai SKD 2024</h3><p>Nilai terendah peserta yang lolos ke SKB pada jabatan yang sama di seleksi 2024. "
        'Lihat <a href="/formasi/nilai-skd-2024/">rangkuman per instansi</a>.</p>'
        "<h2>Kontak</h2><p>Pertanyaan, koreksi data, atau kendala akses PRO: "
        '<a href="https://wa.me/6281334667342" rel="noopener">WhatsApp admin CPNS Radar</a>.</p>'
        "<p class=\"note\">Keputusan akhir kelulusan ditentukan oleh panitia seleksi. Selalu pastikan persyaratan di pengumuman resmi instansi dan sscasn.bkn.go.id.</p>")
    write(dist, "/tentang/", page(
        "Tentang CPNS Radar 2026: Sumber Data & Metodologi",
        "Siapa pengelola CPNS Radar 2026, dari mana datanya, dan cara membaca Skor Keterbukaan, pelamar per kursi, serta nilai SKD 2024.",
        "/tentang/", "Tentang CPNS Radar 2026", about,
        [("Beranda", "/"), ("Tentang", None)], date_mod,
        extra_ld={"@context": "https://schema.org", "@type": "AboutPage", "name": "Tentang CPNS Radar 2026", "url": SITE + "/tentang/",
                  "publisher": {"@type": "Organization", "name": "CPNS Radar 2026 (@dataupdatee)", "url": SITE}}))
    urls.append(("/tentang/", "0.5", "monthly"))

    # ---- hub /formasi/
    ins_sorted = sorted(by_ins.items(), key=lambda kv: -sum(i["jml"] for i in kv[1]))
    prov_sorted = sorted(by_prov.items(), key=lambda kv: -sum(i["jml"] for i in kv[1]))
    hub_ins = chips_html([(SHORT_INS.get(n, n), ins_path(n), f"{num(sum(i['jml'] for i in v))} kuota") for n, v in ins_sorted])
    hub_prov = chips_html([(n, prov_path(n), f"{num(sum(i['jml'] for i in v))} kuota") for n, v in prov_sorted])
    hub_jur = chips_html([(jurusan_label(n), jur_path(n), f"{num(sum(i['jml'] for i in by_jur[n]))} kuota") for n in jur_names])
    hub_jab = chips_html([(title_case(n), jab_path(n), f"{num(sum(i['jml'] for i in by_jab[n]))} kuota") for n in jab_names])
    guides = chips_html([("Jadwal CPNS 2026", "/formasi/jadwal/", ""), ("Instansi paling sepi pelamar", "/formasi/sepi-pelamar/", ""),
                         ("Nilai SKD 2024 per instansi", "/formasi/nilai-skd-2024/", ""), ("Tentang & metodologi", "/tentang/", "")])
    hub_body = (f'<p class="lead">Seleksi CPNS 2026 membuka {num(total["formasi"])} formasi dengan total kebutuhan {num(total["kuota"])} pegawai '
                f"dari {num(total['instansi'])} instansi pusat. Pilih instansi, provinsi, atau jurusan Anda untuk melihat daftar formasinya.</p>"
                f'{stats_html(total)}<a class="cta" href="/">Cari formasi sesuai jurusan, lokasi, dan usia →</a>'
                f"<h2>Panduan CPNS 2026</h2>{guides}"
                f"<h2>Formasi CPNS 2026 per instansi</h2>{hub_ins}"
                f"<h2>Formasi CPNS 2026 per provinsi</h2>{hub_prov}"
                f"<h2>Formasi CPNS 2026 per jabatan</h2>{hub_jab}"
                f"<h2>Formasi CPNS 2026 per jurusan</h2>{hub_jur}")
    write(dist, "/formasi/", page(
        f"Formasi CPNS 2026: {num(total['formasi'])} Formasi per Instansi, Jabatan & Jurusan",
        f"Daftar lengkap formasi CPNS 2026 dari {num(total['instansi'])} instansi: {num(total['kuota'])} kuota. Telusuri per instansi, provinsi, atau jurusan pendidikan.",
        "/formasi/", "Formasi CPNS 2026 per Instansi, Provinsi, Jabatan, dan Jurusan", hub_body,
        [("Beranda", "/"), ("Formasi CPNS 2026", None)], date_mod))

    # ---- tautan internal di beranda (di-inject ke dist/index.html)
    home_links = (
        '<nav class="seo-nav dash-header-card" aria-label="Jelajahi formasi CPNS 2026" style="margin-top:18px">'
        '<h2 style="font-size:.95rem;margin:0 0 8px">Jelajahi formasi CPNS 2026</h2>'
        '<p style="margin:0 0 10px;font-size:.84rem;line-height:1.9"><a href="/formasi/jadwal/">Jadwal CPNS 2026</a> • '
        '<a href="/formasi/sepi-pelamar/">Instansi paling sepi pelamar</a> • <a href="/formasi/nilai-skd-2024/">Nilai SKD 2024 per instansi</a> • '
        '<a href="/tentang/">Tentang &amp; metodologi</a></p>'
        '<p style="margin:0 0 6px;font-size:.8rem;font-weight:700">Per instansi</p><p style="margin:0 0 10px;font-size:.84rem;line-height:1.9">'
        + " • ".join(f'<a href="{ins_path(n)}">{esc(SHORT_INS.get(n, n))}</a>' for n, _ in ins_sorted)
        + '</p><p style="margin:0 0 6px;font-size:.8rem;font-weight:700">Per provinsi</p><p style="margin:0 0 10px;font-size:.84rem;line-height:1.9">'
        + " • ".join(f'<a href="{prov_path(n)}">{esc(n)}</a>' for n, _ in prov_sorted)
        + '</p><p style="margin:0 0 6px;font-size:.8rem;font-weight:700">Per jabatan</p><p style="margin:0 0 10px;font-size:.84rem;line-height:1.9">'
        + " • ".join(f'<a href="{jab_path(n)}">{esc(title_case(n))}</a>' for n in jab_names[:24])
        + '</p><p style="margin:0 0 6px;font-size:.8rem;font-weight:700">Per jurusan</p><p style="margin:0;font-size:.84rem;line-height:1.9">'
        + " • ".join(f'<a href="{jur_path(n)}">{esc(jurusan_label(n))}</a>' for n in jur_names[:HOME_JURUSAN_LINKS])
        + ' • <a href="/formasi/">Lihat semua</a></p></nav>'
    )
    idx_path = os.path.join(dist, "index.html")
    with open(idx_path, encoding="utf-8") as f:
        idx = f.read()
    marker = re.compile(r"<!--SEO-LINKS-->(?:.*?<!--/SEO-LINKS-->)?", re.S)
    if not marker.search(idx):
        sys.exit("penanda <!--SEO-LINKS--> tidak ada di index.html")
    block = f"<!--SEO-LINKS-->{home_links}<!--/SEO-LINKS-->"
    with open(idx_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(marker.sub(lambda _m: block, idx, count=1))

    # ---- sitemap, robots, 404, redirects
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for p, pr, cf in urls:
        sm.append(f"  <url><loc>{SITE}{p}</loc><lastmod>{date_mod}</lastmod><changefreq>{cf}</changefreq><priority>{pr}</priority></url>")
    sm.append("</urlset>")
    with open(os.path.join(dist, "sitemap.xml"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(sm) + "\n")

    # 404 asli: tanpa file ini Cloudflare Pages memakai mode SPA dan membalas 200 untuk URL apa pun (soft-404).
    nf = page("Halaman tidak ditemukan | CPNS Radar 2026", "Halaman yang Anda cari tidak ditemukan.", "/404.html",
              "Halaman tidak ditemukan",
              '<p class="lead">Alamat yang Anda buka tidak ada. Coba cari formasi dari beranda atau telusuri per instansi, provinsi, dan jurusan.</p>'
              '<a class="cta" href="/">Cari formasi CPNS 2026</a> <a class="cta" href="/formasi/" style="margin-left:8px">Semua formasi</a>',
              [("Beranda", "/"), ("404", None)], date_mod)
    nf = nf.replace('<meta name="robots" content="index, follow, max-snippet:-1, max-image-preview:large">', '<meta name="robots" content="noindex">')
    nf = re.sub(r'<link rel="canonical"[^>]*>\n', "", nf)
    with open(os.path.join(dist, "404.html"), "w", encoding="utf-8", newline="\n") as f:
        f.write(nf)
    # link lama berbasis path (/bandingkan?id=...): alihkan ke beranda; query ?id= ikut terbawa dan app.js membuka tab Bandingkan
    with open(os.path.join(dist, "_redirects"), "w", encoding="utf-8", newline="\n") as f:
        f.write("/bandingkan / 302\n")

    print(f"selesai: {len(urls)} URL (instansi {len(by_ins)}, provinsi {len(by_prov)}, jurusan {len(jur_names)}, jabatan {len(jab_names)}, "
          f"skd {len(skd_sum)}, jadwal {len(schedule)} tahap); sitemap lastmod {date_mod}")


if __name__ == "__main__":
    main()
