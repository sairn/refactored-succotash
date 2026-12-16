"""Cek pencocokan data/syarat_khusus.json ke formasi SSCASN (data/cpns_2026_part_*.json).

Logika pencocokan SAMA dengan resolveSyaratKhusus() di mobile_pwa/app.js:
  - entri dicari lewat nama instansi persis (field `ins`);
  - `umum` berlaku untuk semua formasi instansi itu;
  - tiap `aturan` dicek berurutan; kunci jab/jf/grp/lok/pend berisi daftar potongan teks
    (case-insensitive, cukup salah satu cocok), dan semua kunci yang diisi harus cocok;
  - kunci `id` = daftar ID formasi (harus sama persis); teks berawalan "=" harus sama persis, "^" = nilai kolom diawali teks itu;
  - "@NAKES" di daftar jab diganti daftar `kelompok.NAKES`;
  - nilai skalar menimpa, daftar (sertifikat/lain/fisik_lain) ditambahkan, null menghapus;
  - aturan yang menimpa `ipk` tanpa `ipk_ket` membuang `ipk_ket` umum.

Pakai:  python -I cek_syarat_khusus.py [--contoh N]
Laporan: jumlah formasi per instansi, tiap aturan kena berapa formasi (aturan 0 formasi =
kemungkinan salah ejaan), dan instansi di data SSCASN yang belum punya entri.
"""
import glob
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LIST_KEYS = ("sertifikat", "lain", "fisik_lain")
MATCH_KEYS = ("id", "jab", "jf", "grp", "lok", "pend")


def load_items():
    items = []
    for f in sorted(glob.glob(str(ROOT / "data" / "cpns_2026_part_*.json"))):
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        items += d["items"] if isinstance(d, dict) else d
    return items


def expand(terms, kelompok):
    out = []
    for t in terms:
        if t.startswith("@"):
            out += kelompok.get(t[1:], [])
        else:
            out.append(t)
    return [t.lower() for t in out]


def rule_matches(rule, item, kelompok):
    any_key = False
    for k in MATCH_KEYS:
        if k not in rule:
            continue
        any_key = True
        hay = str(item.get(k) or "").lower()
        if k == "id":
            hit = any(str(t).lower() == hay for t in rule["id"])
        else:
            hit = any(hay == t[1:] if t.startswith("=") else hay.startswith(t[1:]) if t.startswith("^") else t in hay
                      for t in expand(rule[k], kelompok))
        if not hit:
            return False
    return any_key


def resolve(entry, item, kelompok, hits=None):
    res = dict(entry.get("umum") or {})
    for i, rule in enumerate(entry.get("aturan") or []):
        if not rule_matches(rule, item, kelompok):
            continue
        if hits is not None:
            hits[i] += 1
        for k, v in rule.items():
            if k in MATCH_KEYS:
                continue
            if v is None:
                res.pop(k, None)
            elif k in LIST_KEYS:
                res[k] = list(res.get(k) or []) + list(v)
            else:
                res[k] = v
        if "ipk" in rule and "ipk_ket" not in rule:
            res.pop("ipk_ket", None)
    return res


def main():
    contoh = 0
    if "--contoh" in sys.argv:
        contoh = int(sys.argv[sys.argv.index("--contoh") + 1])
    data = json.loads((ROOT / "data" / "syarat_khusus.json").read_text(encoding="utf-8"))
    kelompok = data.get("kelompok") or {}
    items = load_items()
    by_ins = Counter(it["ins"] for it in items)
    entries = {e["ins"]: e for e in data["instansi"]}

    ok = True
    for name in sorted(set(by_ins) - set(entries)):
        ok = False
        print(f"BELUM ADA ENTRI: {name} ({by_ins[name]} formasi)")
    for name in sorted(set(entries) - set(by_ins)):
        ok = False
        print(f"PERINGATAN: entri '{name}' tidak cocok ke instansi mana pun di data SSCASN")

    for name, e in entries.items():
        n = by_ins.get(name, 0)
        if e.get("tanpa_pengumuman"):
            print(f"\n[{e.get('singkatan', name)}] {n} formasi - tanpa pengumuman syarat")
            continue
        rules = e.get("aturan") or []
        hits = Counter()
        samples = {}
        for it in items:
            if it["ins"] != name:
                continue
            before = dict(hits)
            resolve(e, it, kelompok, hits)
            for i in hits:
                if hits[i] != before.get(i, 0):
                    samples.setdefault(i, Counter())[it["jab"]] += 1
        print(f"\n[{e.get('singkatan', name)}] {n} formasi, {len(rules)} aturan")
        for i, rule in enumerate(rules):
            kunci = ", ".join(f"{k}={rule[k] if len(rule[k]) <= 6 else str(len(rule[k])) + ' nilai'}" for k in MATCH_KEYS if k in rule)
            flag = "" if hits[i] else "   <-- TIDAK KENA FORMASI APA PUN"
            if not hits[i]:
                ok = False
            print(f"  aturan {i + 1}: {hits[i]:5d} formasi  ({kunci}){flag}")
            if contoh and i in samples:
                top = ", ".join(f"{j} x{c}" for j, c in samples[i].most_common(contoh))
                print(f"      jabatan: {top}")
    print("\nSELESAI" + ("" if ok else " (ada peringatan, cek di atas)"))


if __name__ == "__main__":
    main()
