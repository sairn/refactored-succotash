"""
Gabungkan rekap data pelamar per formasi yang dirilis instansi (mis. dari Instagram
resmi KKP) ke data/pelamar_instansi.json, lalu cocokkan setiap baris rekap dengan
formasi di mirror SSCASN (data/cpns_2026_part_*.json) agar web bisa menyorot kartu
formasi yang tepat.

Pemakaian:
  python update_pelamar_instansi.py REKAP.json --key kkp --singkatan KKP \
      --data-per 2026-12-11 [--judul "Formasi Sepi KKP"] [--jenis formasi_sepi]

  --data-per  : tanggal data menurut sumber (tanggal posting), format YYYY-MM-DD.
  --jenis     : formasi_sepi  = sumber hanya memuat formasi dengan pelamar sangat sedikit/0
                semua_formasi = sumber memuat seluruh formasi instansi beserta pelamarnya
                per_jabatan   = rekap seluruh jabatan instansi (kebutuhan & pelamar_submit gabungan
                                semua unit; otomatis dipakai bila rekap berisi "daftar_jabatan")
                keterisian    = status per satker x jabatan (Optimal / Belum Optimal), otomatis
                                dipakai bila rekap berisi "daftar_keterisian"
                per_satker    = rekap seluruh satker instansi (gabungan semua jabatan di satker itu), otomatis
                                dipakai bila rekap berisi "daftar_satker"

Format REKAP.json mengikuti rekap manual: { metadata, ringkasan_unit,
ringkasan_kelompok, daftar_formasi:[{instansi, unit_organisasi, kelompok_jabatan,
jabatan, kebutuhan, pelamar_submit, lokasi_penempatan, catatan_penempatan}] }.

Baris per formasi boleh memuat "pendidikan": [...] (kualifikasi persis seperti sumber) untuk memilih formasi
yang tepat bila satu unit/prodi punya beberapa formasi berbeda kualifikasi (mis. poster dosen POLINES).

Daftar tanpa angka (mis. poster "Formasi Minim Peminat" Polri): metadata.tanpa_angka = true,
daftar_formasi berisi unit_organisasi = nama satker persis seperti segmen lok SSCASN + jabatan;
kebutuhan/pelamar_submit boleh null. Kebutuhan diisi dari kuota SSCASN, pelamar_submit tetap null.
Opsional "jenis_formasi" (UMUM, PENYANDANG DISABILITAS, ...) membatasi ke jenis formasi (jf) SSCASN itu
(mis. lampiran perpanjangan Kemenimipas yang membedakan formasi umum & disabilitas di lokasi yang sama).
metadata.perpanjangan_terbatas = {mulai, selesai, dasar, catatan} (YYYY-MM-DD): daftar ini satu-satunya formasi
instansi yang boleh dilamar pada masa perpanjangan; PWA memberi peringatan TMS pada formasi instansi itu yang
tidak ada di daftar selama mulai..selesai, dan label "dibuka pada perpanjangan" pada formasi di daftar.

Daftar tanpa angka per kualifikasi (mis. poster dosen Kemenag per kampus): baris boleh memuat
"pendidikan": [kualifikasi] (cocok bila salah satu kualifikasi ada di pend SSCASN; set yang sama persis
diutamakan), "prodi": [potongan nama prodi/lokasi] (awalan Magister/Doktor diabaikan bila perlu),
jabatan boleh kosong (= semua jabatan), dan "pelamar_submit" bila poster kampus itu mencantumkan angka.
"prodi_sscasn" (opsional) = ejaan di SSCASN bila berbeda dari "prodi", mis. salah ketik "Teknlogi"; hanya dipakai
untuk pencocokan, yang tampil di web tetap "prodi".
Baris tanpa jabatan & tanpa prodi dipecah per formasi SSCASN agar kursi tidak terhitung ganda.
metadata.sumber_unit = {satker: {sumber, sumber_url}} = akun resmi tiap satker (disalin ke entry);
opsional per satker: data_per, isi, via = nama media bila angka satker itu hanya didapat lewat media (web menulis
"... via <media>", bukan "resmi"), tgl_terbit: true = data_per memakai tanggal terbit artikel karena tanggal data
tidak disebut (web menulis "terbit", bukan "per");
metadata.label_unit / label_baris = sebutan di web (mis. "kampus" / "formasi").
metadata.label_angka = sebutan angka pelamar_submit di web bila sumber tidak menyebut "submit" (mis. "pelamar").

Format per jabatan (mis. Kementan): { metadata, daftar_jabatan:[{jabatan, kebutuhan, pelamar_submit}] }.
Setiap baris dicocokkan ke seluruh formasi SSCASN jabatan itu (lintas unit) lewat lnorm(jabatan),
dan disimpan bersama jumlah_formasi & kuota_sscasn tanpa array item_ids. Boleh hanya sebagian jabatan bila
instansi baru merilis angka jabatan tertentu (mis. Kejaksaan: Pranata Komputer Terampil).
Opsional per baris: "anggota": [jabatan SSCASN] bila sumber hanya merilis angka satu kelompok (mis. Tenaga
Kesehatan = 11 jabatan), dan "rasio" bila sumber hanya merilis rata-rata pelamar per kursi: pelamar_submit dihitung
rasio x kebutuhan (web menulisnya dengan tanda +-), sedangkan totalnya memakai metadata.total_submit yang resmi.
metadata.akhir = true (per jabatan maupun per formasi): angka akhir setelah pendaftaran ditutup. Selama rilis BKN per
instansi belum ada (TUNDA_UPDATE_INSTANSI di app.js), hanya rekap berpenanda ini yang tampil di web.

Format keterisian (mis. Kemenhut): { metadata, daftar_keterisian:[{unit_organisasi, satker,
jabatan, jenjang, status: optimal|belum_optimal|nol}] }. Formasi SSCASN dicocokkan lewat nama
satker (segmen ke-3 lok, atau segmen ke-2 untuk unit setingkat Pusat) + jabatan/jenjang; jabatan di
luar kelompok kehutanan masuk kolom "Jabatan Lainnya Non Bidang Kehutanan".
Opsional "daftar_lokasi":[{unit_organisasi, satker, unit_penempatan_1, unit_penempatan_2, status:
{"Jabatan|Jenjang": optimal|belum_optimal|nol}}] = status per unit penempatan (bidang/seksi; Kemenhut
sejak 17 Des 2026). Disimpan ringkas sebagai entry["lokasi"] = [indeks satker, unit 1, unit 2, string
status per kolom: O/B/- (nol)/. (kolom tidak ada)]; PWA memakai status lokasi yang cocok dengan segmen
lok formasi (setelah satker), fallback ke status satker. Ringkasan formasi/kuota dihitung per formasi.
metadata.basis menyatakan dasar status: "pelamar" (default; pelamar vs formasi) atau "ms"
(pelamar Memenuhi Syarat vs formasi, dipakai Kemenhut sejak data 14 Des 2026); label di PWA mengikutinya.
metadata.data_per_unit (opsional) = {unit_organisasi: "YYYY-MM-DD"} untuk unit yang tidak dimuat di berkas terbaru
dan statusnya disalin dari rekap sebelumnya; PWA menulis tanggal itu di kartu formasi unit tersebut.

Format per satker (mis. Kemendikdasmen): { metadata, daftar_satker:[{unit_organisasi, satker,
kebutuhan_umum, pelamar_umum, submit_umum, kebutuhan_disabilitas, pelamar_disabilitas, submit_disabilitas}] }
(kolom lain dari sumber boleh ikut, hanya diarsipkan). Formasi SSCASN dicocokkan lewat segmen lok TERDALAM yang
sama dengan nama satker, lalu dipisah jf UMUM / PENYANDANG DISABILITAS. metadata.alias_satker = {segmen lok
SSCASN: nama satker rekap} untuk segmen yang namanya berbeda. Disimpan sebagai entry["satker"] =
[nama, indeks unit, [kursi, pelamar, submit, jumlah formasi SSCASN] umum, [...] disabilitas (bila ada)].
Bila satu sel hanya berisi 1 formasi, angkanya berarti khusus formasi itu.

Format angka pelamar per sel (melengkapi entri keterisian yang sudah ada, --jenis angka_pelamar):
{ metadata:{data_per, sumber, sumber_url}, daftar_angka_pelamar:[{unit_organisasi, satker, jabatan,
jenjang, formasi, pelamar}] }. Disimpan sebagai entry["angka_pelamar"] tanpa mengubah status
keterisian; tetap dipertahankan (dipetakan ulang) saat status keterisian diperbarui.
--sebagian: rekap hanya memuat sebagian sel (mis. top-N satker dari paparan instansi). Sel itu menimpa
angka lama dengan elemen ke-5 = indeks angka_pelamar["pembaruan"] ({data_per, data_jam, sumber,
sumber_url}); sel lain tetap. Hanya masukkan sel yang angkanya total satker x jabatan (semua formasi
SSCASN sel itu), bukan subset baris formasi.

Snapshot lama instansi yang sama dipindah ringkasannya ke "riwayat" sehingga tren
antar-update tetap tercatat. Hanya memakai stdlib Python.
"""

import argparse
import glob
import json
import os
import re
import sys
from datetime import date

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT, "data")
OUT_PATH = os.path.join(DATA_DIR, "pelamar_instansi.json")

# Singkatan yang sering dipakai di poster instansi -> bentuk panjang di SSCASN
ABBREV = [
    (r"\bditjen\b", "direktorat jenderal"),
    (r"\bsetjen\b", "sekretariat jenderal"),
    (r"\bitjen\b", "inspektorat jenderal"),
    (r"\bppn\b", "pelabuhan perikanan nusantara"),
    (r"\bpps\b", "pelabuhan perikanan samudera"),
    (r"\bppp\b", "pelabuhan perikanan pantai"),
    (r"\bsdmao\b", "sumber daya manusia aparatur dan organisasi"),
]


def norm(text):
    s = re.sub(r"[^a-z0-9 ]", " ", str(text or "").lower())
    s = re.sub(r"\s+", " ", s).strip()
    for pat, rep in ABBREV:
        s = re.sub(pat, rep, s)
    return s


def load_mirror_items():
    items = []
    for path in sorted(glob.glob(os.path.join(DATA_DIR, "cpns_2026_part_*.json"))):
        with open(path, encoding="utf-8") as f:
            items.extend(json.load(f).get("items") or [])
    if not items:
        sys.exit("Mirror data/cpns_2026_part_*.json tidak ditemukan atau kosong.")
    return items


def match_row(row, ins_items):
    """Kembalikan (presisi, ids, kuota_sscasn) untuk satu baris rekap."""
    jab = norm(row.get("jabatan"))
    unit = norm(row.get("unit_organisasi"))
    cand = [it for it in ins_items if norm(it.get("jab")) == jab and unit in norm(it.get("lok"))]
    jf = norm(row.get("jenis_formasi"))
    if jf:
        cand = [it for it in cand if norm(it.get("jf")) == jf]
    # Opsional: "pendidikan" = daftar kualifikasi persis seperti di sumber (mis. ["S-2 Teknik Mesin"]),
    # untuk membedakan beberapa formasi di unit/prodi yang sama (poster dosen per prodi).
    pend = {norm(x) for x in row.get("pendidikan") or [] if norm(x)}
    if pend:
        cand = [it for it in cand if {norm(x) for x in str(it.get("pend") or "").split("|") if norm(x)} == pend]
    locs = [norm(x) for x in row.get("lokasi_penempatan") or [] if norm(x)]
    by_loc = [it for it in cand if any(l in norm(it.get("lok")) for l in locs)] if locs else []

    need = int(row.get("kebutuhan") or 0)
    if by_loc and sum(int(it.get("jml") or 0) for it in by_loc) == need:
        chosen, presisi = by_loc, "tepat"
    elif by_loc:
        chosen, presisi = by_loc, "jabatan"
    elif cand:
        chosen, presisi = cand, "jabatan"
    else:
        chosen, presisi = [], "tidak_ditemukan"
    kuota = sum(int(it.get("jml") or 0) for it in chosen)
    return presisi, [it["id"] for it in chosen], kuota


def match_row_satker(row, ins_items):
    """Untuk daftar tanpa angka (satker x jabatan): cocokkan jabatan + satu segmen lok yang sama persis
    dengan unit_organisasi (agar "POLDA PAPUA" tidak ikut menangkap "POLDA PAPUA BARAT")."""
    jab = norm(row.get("jabatan"))
    unit = norm(row.get("unit_organisasi"))
    jf = norm(row.get("jenis_formasi"))
    chosen = [
        it for it in ins_items
        if norm(it.get("jab")) == jab and unit in [norm(x) for x in str(it.get("lok") or "").split("|")]
        and (not jf or norm(it.get("jf")) == jf)
    ]
    kuota = sum(int(it.get("jml") or 0) for it in chosen)
    return ("tepat" if chosen else "tidak_ditemukan"), [it["id"] for it in chosen], kuota


def cnorm(text):
    return re.sub(r"[^a-z0-9]", "", str(text or "").lower())


def pend_set(it):
    return {cnorm(x) for x in str(it.get("pend") or "").split("|") if cnorm(x)}


def match_row_kualifikasi(row, ins_items):
    """Daftar tanpa angka per kualifikasi (dosen Kemenag): satker (segmen lok persis) + jabatan (opsional)
    + kualifikasi pendidikan + potongan nama prodi (opsional)."""
    unit = cnorm(row.get("unit_organisasi"))
    jab = norm(row.get("jabatan"))
    jf = norm(row.get("jenis_formasi"))
    want = {cnorm(x) for x in row.get("pendidikan") or [] if cnorm(x)}
    cand = [
        it for it in ins_items
        if unit in [cnorm(x) for x in str(it.get("lok") or "").split("|")]
        and (not jab or norm(it.get("jab")) == jab)
        and (not jf or norm(it.get("jf")) == jf)
        and pend_set(it) & want
    ]
    prodi = [p for p in row.get("prodi_sscasn") or row.get("prodi") or [] if cnorm(p)]
    if prodi and cand:
        by = [it for it in cand if any(cnorm(p) in cnorm(it.get("lok")) for p in prodi)]
        if not by:
            short = [cnorm(re.sub(r"^(magister|doktor)\s+", "", p, flags=re.I)) for p in prodi]
            by = [it for it in cand if any(h in cnorm(it.get("lok")) for h in short)]
        cand = by
    same = [it for it in cand if pend_set(it) == want]
    if same and len(want) > 1:
        cand = same
    elif same and len(cand) > len(same) and prodi:
        cand = same
    kuota = sum(int(it.get("jml") or 0) for it in cand)
    return ("tepat" if cand else "tidak_ditemukan"), [it["id"] for it in cand], kuota


def expand_kualifikasi_rows(rows, ins_items):
    """Baris yang hanya berisi kualifikasi (tanpa jabatan & prodi) dipecah per formasi SSCASN, dan
    kualifikasi yang menunjuk formasi sama digabung, agar kursi tidak terhitung ganda."""
    out, groups = [], {}
    by_id = {it["id"]: it for it in ins_items}
    for r in rows:
        if not r.get("pendidikan") or r.get("jabatan") or r.get("prodi"):
            out.append(r)
            continue
        _, ids, _ = match_row_kualifikasi(r, ins_items)
        if not ids:
            out.append(r)
            continue
        for i in ids:
            key = (r["unit_organisasi"], i)
            if key not in groups:
                it = by_id[i]
                segs = [x.strip() for x in str(it.get("lok") or "").split("|")]
                prodi = re.sub(r"^Program Studi\s+", "", segs[-1])
                prodi = re.sub(r"\s+(Fakultas .*|Pascasarjana)$", "", prodi).strip() or segs[-1]
                groups[key] = {**r, "jabatan": it["jab"], "pendidikan": [], "prodi": [prodi], "_id": i}
                out.append(groups[key])
            groups[key]["pendidikan"] += [p for p in r["pendidikan"] if p not in groups[key]["pendidikan"]]
    return out


JAB_FAMILIES = [
    "Polisi Kehutanan",
    "Manggala Agni",
    "Penyuluh Kehutanan",
    "Pengendali Ekosistem Hutan",
    "Pelatih dan Perawat Satwa Liar",
]
JENJANG = ["Ahli Pertama", "Terampil", "Pemula"]
LAINNYA = "Jabatan Lainnya Non Bidang Kehutanan"


def classify_jabatan(jab):
    j = norm(jab)
    for fam in JAB_FAMILIES:
        if j.startswith(norm(fam)):
            rest = j[len(norm(fam)):].strip()
            jen = next((x for x in JENJANG if rest == norm(x)), "")
            return fam, jen
    return LAINNYA, ""


def build_keterisian(cells, ins_items):
    """Kelompokkan formasi SSCASN per (satker, jabatan, jenjang) lalu tempel status dari rekap."""
    status = {}
    satker_names = set()
    for c in cells:
        status[(norm(c["satker"]), c["jabatan"], c.get("jenjang") or "")] = c
        satker_names.add(norm(c["satker"]))

    groups, unmatched = {}, []
    for it in ins_items:
        seg = [x.strip() for x in str(it.get("lok") or "").split("|")]
        sat = next((norm(x) for x in seg[2:3] + seg[1:2] if norm(x) in satker_names), None)
        if not sat:
            unmatched.append(it)
            continue
        fam, jen = classify_jabatan(it.get("jab"))
        groups.setdefault((sat, fam, jen), []).append(it)

    rows, issues = [], {"satker_tidak_ada": len(unmatched), "formasi_tapi_status_nol": 0, "kolom_tidak_ada": 0}
    used = set()
    for key, its in groups.items():
        c = status.get(key)
        if not c:
            issues["kolom_tidak_ada"] += len(its)
            continue
        used.add(key)
        if c["status"] == "nol":
            issues["formasi_tapi_status_nol"] += len(its)
        rows.append({**c, "item_ids": [i["id"] for i in its], "kuota_sscasn": sum(int(i.get("jml") or 0) for i in its)})
    for key, c in status.items():
        if key not in used and c["status"] != "nol":
            rows.append({**c, "item_ids": [], "kuota_sscasn": 0})
    order = {"belum_optimal": 0, "optimal": 1, "nol": 2}
    rows.sort(key=lambda r: (r["unit_organisasi"], r["satker"], order[r["status"]]))
    return rows, issues, unmatched


def summarize(entry):
    rows = entry.get("formasi") or []
    if entry.get("jenis") in ("keterisian", "per_satker"):
        return {"data_per": entry.get("data_per"), **(entry.get("ringkasan") or {})}
    return {
        "data_per": entry.get("data_per"),
        "jumlah_jabatan": len(rows),
        "total_kebutuhan": sum(int(r.get("kebutuhan") or 0) for r in rows),
        "total_pelamar_submit": entry["ringkasan"]["total_pelamar_submit"] if entry.get("dari_rasio")
        else sum(int(r.get("pelamar_submit") or 0) for r in rows),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rekap")
    ap.add_argument("--key", required=True, help="id pendek instansi, mis. kkp")
    ap.add_argument("--singkatan", required=True)
    ap.add_argument("--data-per", required=True, help="YYYY-MM-DD (tanggal posting sumber)")
    ap.add_argument("--judul", default="")
    ap.add_argument("--sebagian", action="store_true", help="angka_pelamar: timpa sebagian sel saja (lihat docstring)")
    ap.add_argument("--jenis", default="formasi_sepi", choices=["formasi_sepi", "semua_formasi", "per_jabatan", "keterisian", "angka_pelamar", "per_satker"])
    ap.add_argument("--data-jam", default="", help="jam data menurut sumber, mis. '20.00 WIB'")
    args = ap.parse_args()

    date.fromisoformat(args.data_per)  # validasi format tanggal

    with open(args.rekap, encoding="utf-8") as f:
        rekap = json.load(f)
    meta = rekap.get("metadata") or {}
    if rekap.get("daftar_angka_pelamar"):
        return main_angka_pelamar(args, rekap, meta)
    if rekap.get("daftar_keterisian"):
        return main_keterisian(args, rekap, meta)
    if rekap.get("daftar_jabatan"):
        return main_per_jabatan(args, rekap, meta)
    if rekap.get("daftar_satker"):
        return main_per_satker(args, rekap, meta)
    rows = rekap.get("daftar_formasi") or []
    if not rows:
        sys.exit("daftar_formasi kosong di file rekap.")

    tanpa_angka = bool(meta.get("tanpa_angka"))
    errors = []
    for i, r in enumerate(rows, 1):
        for k in ("unit_organisasi",) if (tanpa_angka and r.get("pendidikan")) else ("jabatan", "unit_organisasi"):
            if not str(r.get(k) or "").strip():
                errors.append(f"baris {i}: '{k}' kosong")
        for k in () if tanpa_angka else ("kebutuhan", "pelamar_submit"):
            v = r.get(k)
            if not isinstance(v, int) or v < 0:
                errors.append(f"baris {i}: '{k}' harus bilangan bulat >= 0 (sekarang {v!r})")
    if errors:
        sys.exit("Rekap tidak valid:\n  " + "\n  ".join(errors))

    instansi = str(rows[0].get("instansi") or "").strip()
    items = load_mirror_items()
    ins_items = [it for it in items if it.get("ins") == instansi]
    if not ins_items:
        sys.exit(f"Instansi '{instansi}' tidak ditemukan di mirror SSCASN. Samakan nama dengan kolom 'ins'.")

    total_need = sum(r.get("kebutuhan") or 0 for r in rows)
    if not tanpa_angka and meta.get("total_kebutuhan") not in (None, total_need):
        print(f"PERINGATAN: metadata.total_kebutuhan={meta['total_kebutuhan']} tetapi jumlah baris={total_need}")

    formasi = []
    per_kualifikasi = tanpa_angka and any(r.get("pendidikan") for r in rows)
    if per_kualifikasi:
        rows = expand_kualifikasi_rows(rows, ins_items)
    print(f"Pencocokan {len(rows)} baris rekap dengan {len(ins_items)} formasi SSCASN {instansi}:")
    for i, r in enumerate(rows, 1):
        if r.get("_id"):
            it = next(x for x in ins_items if x["id"] == r["_id"])
            presisi, ids, kuota = "tepat", [it["id"]], int(it.get("jml") or 0)
        else:
            presisi, ids, kuota = (
                match_row_kualifikasi if per_kualifikasi else match_row_satker if tanpa_angka else match_row
            )(r, ins_items)
        # Daftar tanpa angka: kebutuhan diambil dari kuota SSCASN, pelamar tidak diketahui (null)
        # kecuali poster satker itu mencantumkan angka pelamar.
        need = kuota if tanpa_angka else r["kebutuhan"]
        if tanpa_angka and isinstance(r.get("kebutuhan"), int) and r["kebutuhan"] != kuota:
            print(f"  PERINGATAN baris {i}: kuota SSCASN {kuota} != poster {r['kebutuhan']}")
        pel = r.get("pelamar_submit")
        formasi.append({
            "unit_organisasi": r["unit_organisasi"],
            "kelompok_jabatan": r.get("kelompok_jabatan") or "",
            "jabatan": r["jabatan"],
            "kebutuhan": need,
            "pelamar_submit": (pel if isinstance(pel, int) else None) if tanpa_angka else r["pelamar_submit"],
            **({"pendidikan": r["pendidikan"]} if r.get("pendidikan") else {}),
            **({"prodi": r["prodi"]} if r.get("prodi") else {}),
            "lokasi_penempatan": r.get("lokasi_penempatan") or [],
            "catatan_penempatan": r.get("catatan_penempatan") or "",
            "presisi": presisi,
            "item_ids": ids,
            "kuota_sscasn": kuota,
        })
        print(f"  {i:>2}. {presisi:<16} {len(ids):>2} formasi / {kuota:>3} kuota (rekap {need!s:>3})  {r['jabatan']} | {r['unit_organisasi']}")

    entry = {
        "key": args.key,
        "instansi": instansi,
        "singkatan": args.singkatan,
        "judul": args.judul or f"Formasi Sepi {args.singkatan}",
        "jenis": args.jenis,
        "data_per": args.data_per,
        "direkap": date.today().isoformat(),
        "sumber": meta.get("sumber") or "",
        "sumber_url": meta.get("sumber_url") or "",
        "portal_resmi": meta.get("portal_resmi") or "",
        "status_pelamar": meta.get("status_pelamar") or "",
        # true = sumber hanya daftar satker x jabatan tanpa jumlah pelamar (mis. poster "minim peminat" Polri)
        "tanpa_angka": tanpa_angka,
        **({"sumber_unit": meta["sumber_unit"]} if meta.get("sumber_unit") else {}),
        **({"label_unit": meta["label_unit"]} if meta.get("label_unit") else {}),
        **({"label_baris": meta["label_baris"]} if meta.get("label_baris") else {}),
        **({"label_angka": meta["label_angka"]} if meta.get("label_angka") else {}),
        **({"catatan": meta["catatan"]} if meta.get("catatan") else {}),
        **({"akhir": True} if meta.get("akhir") else {}),
        **({"perpanjangan_terbatas": meta["perpanjangan_terbatas"]} if meta.get("perpanjangan_terbatas") else {}),
        "ringkasan_unit": rekap.get("ringkasan_unit") or [],
        "ringkasan_kelompok": rekap.get("ringkasan_kelompok") or [],
        "formasi": formasi,
    }
    save_entry(args, entry)
    tepat = sum(1 for x in formasi if x["presisi"] == "tepat")
    print(f"({tepat}/{len(formasi)} baris cocok tepat sampai lokasi)")


def save_entry(args, entry):
    if os.path.exists(OUT_PATH):
        with open(OUT_PATH, encoding="utf-8") as f:
            store = json.load(f)
    else:
        store = {"schema": 1, "instansi": []}
    old = next((e for e in store["instansi"] if e.get("key") == args.key), None)
    riwayat = list(old.get("riwayat") or []) if old else []
    if old and old.get("data_per") != entry["data_per"]:
        riwayat.append(summarize(old))
    entry["riwayat"] = riwayat
    store["instansi"] = [e for e in store["instansi"] if e.get("key") != args.key] + [entry]
    store["updated_at"] = date.today().isoformat()
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(store, f, ensure_ascii=False, separators=(",", ":"))
    print(f"Tersimpan: {OUT_PATH} ({os.path.getsize(OUT_PATH):,} byte)")


def main_per_jabatan(args, rekap, meta):
    """Rekap pelamar submit per jabatan (gabungan seluruh unit), cocokkan lewat lnorm(jabatan)."""
    rows = [dict(r) for r in rekap["daftar_jabatan"]]
    errors, seen = [], set()
    for i, r in enumerate(rows, 1):
        jab = str(r.get("jabatan") or "").strip()
        if not jab:
            errors.append(f"baris {i}: 'jabatan' kosong")
        for nama in [jab, *(r.get("anggota") or [])]:
            key = lnorm(nama)
            if key and key in seen:
                errors.append(f"baris {i}: duplikat jabatan '{nama}'")
            seen.add(key)
        if "rasio" in r:
            if not isinstance(r["rasio"], (int, float)) or isinstance(r["rasio"], bool) or r["rasio"] <= 0:
                errors.append(f"baris {i}: 'rasio' harus angka > 0 (sekarang {r['rasio']!r})")
            elif isinstance(r.get("kebutuhan"), int):
                r["pelamar_submit"] = round(r["rasio"] * r["kebutuhan"])
        for k in ("kebutuhan", "pelamar_submit"):
            v = r.get(k)
            if not isinstance(v, int) or isinstance(v, bool) or v < 0:
                errors.append(f"baris {i}: '{k}' harus bilangan bulat >= 0 (sekarang {v!r})")
    dari_rasio = any("rasio" in r for r in rows)
    if dari_rasio and not errors:
        # rasio sumber dibulatkan 1 desimal: total resmi harus masih di dalam rentang pembulatannya
        lo, hi = (sum((r["rasio"] + d) * r["kebutuhan"] if "rasio" in r else r["pelamar_submit"] for r in rows) for d in (-0.05, 0.05))
        if not isinstance(meta.get("total_submit"), int) or not lo <= meta["total_submit"] <= hi:
            errors.append(f"metadata.total_submit {meta.get('total_submit')!r} tidak cocok dengan rasio x kebutuhan ({lo:.0f}-{hi:.0f})")
    if errors:
        sys.exit("Rekap per_jabatan tidak valid:\n  " + "\n  ".join(errors))

    instansi = str(meta.get("instansi") or "").strip()
    ins_items = [it for it in load_mirror_items() if it.get("ins") == instansi]
    if not ins_items:
        sys.exit(f"Instansi '{instansi}' tidak ditemukan di mirror SSCASN.")

    by_jab = {}
    for it in ins_items:
        by_jab.setdefault(lnorm(it.get("jab")), []).append(it)

    formasi, unmatched, kuota_diffs, matched_keys = [], [], [], set()
    for r in rows:
        jab = str(r["jabatan"]).strip()
        its = []
        for nama in r.get("anggota") or [jab]:
            k = lnorm(nama)
            its += by_jab.get(k) or []
            if k in by_jab:
                matched_keys.add(k)
            else:
                unmatched.append(nama)
        kuota = sum(int(it.get("jml") or 0) for it in its)
        if its and kuota != r["kebutuhan"]:
            kuota_diffs.append((jab, r["kebutuhan"], kuota, len(its)))
        row_out = {
            "jabatan": jab,
            **({"anggota": r["anggota"]} if r.get("anggota") else {}),
            "kebutuhan": r["kebutuhan"],
            "pelamar_submit": r["pelamar_submit"],
            **({"rasio": r["rasio"]} if "rasio" in r else {}),
            "jumlah_formasi": len(its),
            "kuota_sscasn": kuota,
        }
        for opt in ("data_per", "data_jam", "sumber_url"):
            if r.get(opt):
                row_out[opt] = str(r[opt]).strip()
        formasi.append(row_out)

    unmatched_mirror = [(k, len(v), sum(int(x.get("jml") or 0) for x in v)) for k, v in by_jab.items() if k not in matched_keys]
    formasi.sort(key=lambda r: (r["pelamar_submit"] / r["kebutuhan"] if r["kebutuhan"] else 999999, r["pelamar_submit"], r["jabatan"].lower()))

    ringkasan = {
        "jumlah_jabatan": len(formasi),
        "total_formasi": sum(r["jumlah_formasi"] for r in formasi),
        "total_kebutuhan": sum(r["kebutuhan"] for r in formasi),
        "total_pelamar_submit": meta["total_submit"] if dari_rasio else sum(r["pelamar_submit"] for r in formasi),
        "belum_penuh": sum(1 for r in formasi if r["pelamar_submit"] < r["kebutuhan"]),
    }
    n_nama = sum(len(r.get("anggota") or [r["jabatan"]]) for r in rows)
    print(f"{instansi}: {len(matched_keys)}/{n_nama} jabatan cocok, {ringkasan['total_formasi']} formasi, "
          f"{ringkasan['total_kebutuhan']:,} kebutuhan, {ringkasan['total_pelamar_submit']:,} submit")
    print(f"  belum penuh: {ringkasan['belum_penuh']}; unmatched rekap: {len(unmatched)}; "
          f"kuota beda: {len(kuota_diffs)}; unmatched mirror: {len(unmatched_mirror)}")
    for j in unmatched[:5]:
        print(f"    rekap tidak ada di mirror: {j}")
    for d in kuota_diffs[:5]:
        print(f"    beda kuota: {d[0]} (rekap {d[1]} vs SSCASN {d[2]} / {d[3]} formasi)")
    for m in unmatched_mirror[:5]:
        print(f"    mirror tidak ada di rekap: {m[0]} ({m[1]} formasi, {m[2]} kuota)")

    entry = {
        "key": args.key,
        "instansi": instansi,
        "singkatan": args.singkatan,
        "judul": args.judul or f"Statistik Pelamar per Jabatan {args.singkatan}",
        "jenis": "per_jabatan",
        "data_per": args.data_per,
        "data_jam": args.data_jam or str(meta.get("data_jam") or ""),
        "direkap": date.today().isoformat(),
        "sumber": meta.get("sumber") or "",
        "sumber_url": meta.get("sumber_url") or "",
        "portal_resmi": meta.get("portal_resmi") or "",
        "status_pelamar": meta.get("status_pelamar") or "",
        **({"catatan": meta["catatan"]} if meta.get("catatan") else {}),
        **({"akhir": True} if meta.get("akhir") else {}),
        **({"dari_rasio": True} if dari_rasio else {}),
        "ringkasan": ringkasan,
        "formasi": formasi,
    }
    save_entry(args, entry)


SATKER_JF = {"UMUM": "umum", "PENYANDANG DISABILITAS": "disabilitas"}


def main_per_satker(args, rekap, meta):
    """Rekap pelamar & submit per satker x jenis formasi (gabungan semua jabatan di satker itu)."""
    rows = rekap["daftar_satker"]
    errors, s_idx = [], {}
    for i, r in enumerate(rows):
        name = str(r.get("satker") or "").strip()
        if not name or not str(r.get("unit_organisasi") or "").strip():
            errors.append(f"baris {i + 1}: 'satker'/'unit_organisasi' kosong")
        if norm(name) in s_idx:
            errors.append(f"baris {i + 1}: duplikat satker '{name}'")
        s_idx[norm(name)] = i
        for jf in SATKER_JF.values():
            v = [r.get(f"{k}_{jf}") for k in ("kebutuhan", "pelamar", "submit")]
            if any(not isinstance(x, int) or isinstance(x, bool) or x < 0 for x in v):
                errors.append(f"baris {i + 1}: angka {jf} harus bilangan bulat >= 0 (sekarang {v!r})")
            elif v[2] > v[1]:
                errors.append(f"baris {i + 1}: submit {jf} {v[2]} > pelamar {v[1]}")
    alias_in = {norm(k): norm(v) for k, v in (meta.get("alias_satker") or {}).items()}
    errors += [f"alias_satker: '{v}' tidak ada di daftar_satker" for v in alias_in.values() if v not in s_idx]
    for k, v in (meta.get("total") or {}).items():
        got = sum(int(r.get(k) or 0) for r in rows)
        if got != v:
            errors.append(f"total {k}: metadata {v} != jumlah baris {got}")
    if errors:
        sys.exit("Rekap per_satker tidak valid:\n  " + "\n  ".join(errors))

    instansi = str(meta.get("instansi") or "").strip()
    ins_items = [it for it in load_mirror_items() if it.get("ins") == instansi]
    if not ins_items:
        sys.exit(f"Instansi '{instansi}' tidak ditemukan di mirror SSCASN.")

    sel, alias, unmatched = {}, {}, []
    for it in ins_items:
        jf, hit = SATKER_JF.get(it.get("jf")), None
        for seg in reversed(str(it.get("lok") or "").split("|")):
            n = norm(seg)
            hit = s_idx.get(alias_in.get(n, n))
            if hit is not None:
                if lnorm(seg) != lnorm(rows[hit]["satker"]):
                    alias[lnorm(seg)] = hit
                break
        if jf is None or hit is None:
            unmatched.append(it)
            continue
        c = sel.setdefault((hit, jf), [0, 0])
        c[0] += 1
        c[1] += int(it.get("jml") or 0)

    units = list(dict.fromkeys(r["unit_organisasi"] for r in rows))
    satker, beda, tunggal, di_bawah = [], [], 0, [0, 0]
    for i, r in enumerate(rows):
        out = [r["satker"], units.index(r["unit_organisasi"])]
        for jf in SATKER_JF.values():
            keb, pel, sub = (r[f"{k}_{jf}"] for k in ("kebutuhan", "pelamar", "submit"))
            nf, kuota = sel.get((i, jf), (0, 0))
            if kuota != keb:
                beda.append((r["satker"], jf, keb, kuota))
            if nf == 1:
                tunggal += 1
            if sub < keb:
                di_bawah[0] += 1
                di_bawah[1] += keb
            if jf == "umum" or keb or pel:
                out.append([keb, pel, sub, nf])
        satker.append(out)

    tot = lambda k: sum(r[f"{k}_{jf}"] for r in rows for jf in SATKER_JF.values())
    ringkasan = {
        "jumlah_satker": len(rows),
        "total_formasi": sum(c[0] for c in sel.values()),
        "total_kebutuhan": tot("kebutuhan"),
        "total_pelamar": tot("pelamar"),
        "total_pelamar_submit": tot("submit"),
    }
    print(f"{instansi}: {len(rows)} satker, {ringkasan['total_formasi']}/{len(ins_items)} formasi SSCASN cocok, "
          f"{ringkasan['total_kebutuhan']:,} kursi, {ringkasan['total_pelamar']:,} pelamar, {ringkasan['total_pelamar_submit']:,} submit")
    print(f"  sel berisi 1 formasi (angka khusus formasi itu): {tunggal}; sel submit < kursi: {di_bawah[0]} ({di_bawah[1]} kursi)")
    print(f"  kuota beda dengan SSCASN: {len(beda)}; formasi tidak cocok: {len(unmatched)}; alias segmen: {alias}")
    for b in beda[:5]:
        print(f"    beda kuota: {b[0]} {b[1]} (rekap {b[2]} vs SSCASN {b[3]})")
    for it in unmatched[:5]:
        print(f"    tidak cocok: {it.get('jab')} | {it.get('jf')} | {it.get('lok')}")

    save_entry(args, {
        "key": args.key,
        "instansi": instansi,
        "singkatan": args.singkatan,
        "judul": args.judul or f"Pelamar per Satuan Kerja {args.singkatan}",
        "jenis": "per_satker",
        "data_per": args.data_per,
        "data_jam": args.data_jam,
        "direkap": date.today().isoformat(),
        "sumber": meta.get("sumber") or "",
        "sumber_url": meta.get("sumber_url") or "",
        "portal_resmi": meta.get("portal_resmi") or "",
        "status_pelamar": meta.get("status_pelamar") or "",
        **({"catatan": meta["catatan"]} if meta.get("catatan") else {}),
        "ringkasan": ringkasan,
        "unit": units,
        "satker": satker,
        **({"alias": alias} if alias else {}),
    })


def main_keterisian(args, rekap, meta):
    cells = rekap["daftar_keterisian"]
    bad = [c for c in cells if c.get("status") not in ("optimal", "belum_optimal", "nol") or not c.get("satker")]
    if bad:
        sys.exit(f"{len(bad)} sel keterisian tidak valid, contoh: {bad[0]}")
    instansi = str(meta.get("instansi") or "").strip()
    ins_items = [it for it in load_mirror_items() if it.get("ins") == instansi]
    if not ins_items:
        sys.exit(f"Instansi '{instansi}' tidak ditemukan di mirror SSCASN.")

    rows, issues, unmatched = build_keterisian(cells, ins_items)
    matched_ids = sum(len(r["item_ids"]) for r in rows)
    by_status = {}
    for r in rows:
        b = by_status.setdefault(r["status"], [0, 0, 0])
        b[0] += 1
        b[1] += len(r["item_ids"])
        b[2] += r["kuota_sscasn"]
    print(f"{instansi}: {len(ins_items)} formasi SSCASN, {matched_ids} tercocokkan ke sel rekap")
    for st, (n, ni, kq) in sorted(by_status.items()):
        print(f"  {st:<14} {n:>4} sel  {ni:>5} formasi  {kq:>6} kuota")
    print(f"  catatan: {issues}")
    for it in unmatched[:5]:
        print(f"  satker tidak ditemukan: {it.get('jab')} | {it.get('lok')}")

    # Format ringkas: web mencocokkan formasi sendiri (nama satker + jabatan), jadi id formasi
    # tidak perlu dikirim. sel = [indeks satker, indeks kolom, "B" (belum optimal) | "O" (optimal)].
    units = sorted({r["unit_organisasi"] for r in rows})
    satkers = sorted({(r["satker"], r["unit_organisasi"]) for r in rows})
    kolom = []
    for fam in JAB_FAMILIES + [LAINNYA]:
        for jen in ["Pemula", "Terampil", "Ahli Pertama", ""]:
            if any(r["jabatan"] == fam and (r.get("jenjang") or "") == jen for r in rows):
                kolom.append([fam, jen])
    s_idx = {name: i for i, (name, _) in enumerate(satkers)}
    k_idx = {(f, j): i for i, (f, j) in enumerate(kolom)}
    sel = [
        [s_idx[r["satker"]], k_idx[(r["jabatan"], r.get("jenjang") or "")], "B" if r["status"] == "belum_optimal" else "O"]
        for r in rows
        if r["status"] != "nol"
    ]
    ringkasan = {
        st: {"sel": v[0], "formasi": v[1], "kuota": v[2]}
        for st, v in by_status.items()
        if st != "nol"
    }
    lokasi = build_lokasi(rekap.get("daftar_lokasi") or [], satkers, kolom, sel, ins_items, ringkasan)

    per_unit = meta.get("data_per_unit") or {}
    for u, tgl in per_unit.items():
        date.fromisoformat(tgl)
        if u not in units:
            sys.exit(f"data_per_unit: unit organisasi '{u}' tidak ada di rekap.")

    entry = {
        "key": args.key,
        "instansi": instansi,
        "singkatan": args.singkatan,
        "judul": args.judul or f"Keterisian Formasi {args.singkatan}",
        "jenis": "keterisian",
        "data_per": args.data_per,
        "data_jam": args.data_jam,
        "direkap": date.today().isoformat(),
        "sumber": meta.get("sumber") or "",
        "sumber_url": meta.get("sumber_url") or "",
        "keterangan_status": meta.get("keterangan_status") or {},
        # dasar hitungan status: "pelamar" (pelamar vs formasi) atau "ms" (pelamar Memenuhi Syarat vs formasi)
        "basis": meta.get("basis") or "pelamar",
        **({"data_per_unit": per_unit} if per_unit else {}),
        "ringkasan": ringkasan,
        "unit": units,
        "satker": [[name, units.index(unit)] for name, unit in satkers],
        "kolom": kolom,
        "sel": sel,
    }
    if lokasi:
        entry["lokasi"] = lokasi
    old = load_entry(args.key)
    if old and old.get("angka_pelamar"):
        entry["angka_pelamar"] = remap_angka(old, entry)
    save_entry(args, entry)


def lnorm(text):
    """Normalisasi sama dengan liveNorm() di app.js (huruf kecil + spasi tunggal)."""
    return re.sub(r"\s+", " ", str(text or "").lower()).strip()


def build_lokasi(lok_rows, satkers, kolom, sel, ins_items, ringkasan):
    """Status per unit penempatan -> entry["lokasi"]; hitung ulang ringkasan formasi/kuota per formasi."""
    if not lok_rows:
        return None
    code = {"optimal": "O", "belum_optimal": "B", "nol": "-"}
    s_idx = {norm(name): i for i, (name, _) in enumerate(satkers)}
    lokasi, lk, missing = [], {}, 0
    for r in lok_rows:
        si = s_idx.get(norm(r["satker"]))
        if si is None:
            missing += 1
            continue
        st = "".join(code.get((r.get("status") or {}).get(f"{f}|{j}"), ".") for f, j in kolom)
        l1, l2 = r["unit_penempatan_1"], r.get("unit_penempatan_2") or ""
        lokasi.append([si, l1, l2, st])
        lk[(si, lnorm(l1), lnorm(l2))] = st
    cell = {(c[0], c[1]): c[2] for c in sel}
    k_idx = {(f, j): i for i, (f, j) in enumerate(kolom)}
    agg, presisi = {}, {"lokasi": 0, "satker": 0}
    for it in ins_items:
        seg = [x.strip() for x in str(it.get("lok") or "").split("|")]
        pos = next((p for p in (2, 1) if len(seg) > p and norm(seg[p]) in s_idx), None)
        if pos is None:
            continue
        si = s_idx[norm(seg[pos])]
        ki = k_idx.get(classify_jabatan(it.get("jab")))
        if ki is None:
            continue
        l1 = lnorm(seg[pos + 1]) if len(seg) > pos + 1 else ""
        l2 = lnorm(seg[pos + 2]) if len(seg) > pos + 2 else ""
        st = lk.get((si, l1, l2)) or lk.get((si, l1, ""))
        ch = st[ki] if st else ""
        if ch in ("O", "B"):
            presisi["lokasi"] += 1
        else:
            ch = cell.get((si, ki))
            if not ch:
                continue
            presisi["satker"] += 1
        b = agg.setdefault("belum_optimal" if ch == "B" else "optimal", [0, 0])
        b[0] += 1
        b[1] += int(it.get("jml") or 0)
    for st, (nf, kq) in agg.items():
        ringkasan.setdefault(st, {"sel": 0})
        ringkasan[st].update({"formasi": nf, "kuota": kq})
    print(f"  lokasi: {len(lokasi)} unit penempatan; formasi berstatus lokasi {presisi['lokasi']}, fallback satker {presisi['satker']}; satker tak dikenal {missing}")
    for st, (nf, kq) in sorted(agg.items()):
        print(f"    per formasi {st:<14} {nf:>5} formasi  {kq:>6} kuota")
    return lokasi


def load_entry(key):
    if not os.path.exists(OUT_PATH):
        return None
    with open(OUT_PATH, encoding="utf-8") as f:
        store = json.load(f)
    return next((e for e in store["instansi"] if e.get("key") == key), None)


def remap_angka(old, entry):
    """Petakan ulang indeks angka_pelamar dari entri lama ke urutan satker/kolom entri baru."""
    ap = dict(old["angka_pelamar"])
    s_new = {norm(s[0]): i for i, s in enumerate(entry["satker"])}
    k_new = {(k[0], k[1]): i for i, k in enumerate(entry["kolom"])}
    sel = []
    for si, ki, *rest in ap["sel"]:
        a = s_new.get(norm(old["satker"][si][0]))
        b = k_new.get(tuple(old["kolom"][ki]))
        if a is not None and b is not None:
            sel.append([a, b, *rest])
    if len(sel) != len(ap["sel"]):
        print(f"PERINGATAN: {len(ap['sel']) - len(sel)} sel angka_pelamar lama tidak bisa dipetakan ulang")
    ap["sel"] = sel
    return ap


def main_angka_pelamar(args, rekap, meta):
    """Tempel angka formasi & pelamar per (satker, jabatan, jenjang) ke entri keterisian yang ada."""
    entry = load_entry(args.key)
    if not entry or entry.get("jenis") != "keterisian":
        sys.exit(f"Entri keterisian '{args.key}' belum ada. Masukkan dulu rekap status keterisiannya.")
    cells = rekap["daftar_angka_pelamar"]
    bad = [c for c in cells if not c.get("satker") or not isinstance(c.get("formasi"), int) or not isinstance(c.get("pelamar"), int)]
    if bad:
        sys.exit(f"{len(bad)} sel angka pelamar tidak valid, contoh: {bad[0]}")

    s_idx = {norm(s[0]): i for i, s in enumerate(entry["satker"])}
    k_idx = {(k[0], k[1]): i for i, k in enumerate(entry["kolom"])}
    ins_items = [it for it in load_mirror_items() if it.get("ins") == entry["instansi"]]
    kuota = {}
    for it in ins_items:
        seg = [x.strip() for x in str(it.get("lok") or "").split("|")]
        sat = next((s_idx[norm(x)] for x in seg[2:3] + seg[1:2] if norm(x) in s_idx), None)
        if sat is None:
            continue
        fam, jen = classify_jabatan(it.get("jab"))
        kuota[(sat, fam, jen)] = kuota.get((sat, fam, jen), 0) + int(it.get("jml") or 0)

    sel, missing, beda = [], [], []
    for c in cells:
        f, p = c["formasi"], c["pelamar"]
        if f == 0 and p == 0:
            continue
        si = s_idx.get(norm(c["satker"]))
        ki = k_idx.get((c["jabatan"], c.get("jenjang") or ""))
        if si is None or ki is None:
            missing.append(c)
            continue
        if kuota.get((si, c["jabatan"], c.get("jenjang") or ""), 0) != f:
            beda.append((c["satker"], c["jabatan"], c.get("jenjang"), f, kuota.get((si, c["jabatan"], c.get("jenjang") or ""), 0)))
        sel.append([si, ki, f, p])
    tot_f = sum(x[2] for x in sel)
    tot_p = sum(x[3] for x in sel)
    print(f"{entry['instansi']}: {len(sel)} sel angka pelamar, {tot_f:,} formasi, {tot_p:,} pelamar")
    print(f"  sel tidak ditemukan di entri: {len(missing)}; formasi beda dengan kuota SSCASN: {len(beda)}")
    for c in missing[:5]:
        print(f"    tidak ditemukan: {c}")
    for b in beda[:5]:
        print(f"    beda kuota: {b}")

    if args.sebagian:
        ap = entry.get("angka_pelamar")
        if not ap:
            sys.exit("--sebagian butuh angka_pelamar lengkap yang sudah ada.")
        upd = [u for u in ap.get("pembaruan") or [] if u.get("data_per") != args.data_per]
        # buang penanda pembaruan lama bertanggal sama (dijalankan ulang), lalu indeks ulang
        old_idx = {i: upd.index(u) for i, u in enumerate(ap.get("pembaruan") or []) if u in upd}
        idx = len(upd)
        upd.append({"data_per": args.data_per, "data_jam": args.data_jam, "direkap": date.today().isoformat(),
                    "sumber": meta.get("sumber") or "", "sumber_url": meta.get("sumber_url") or ""})
        baru = {(x[0], x[1]): x for x in sel}
        out, diganti = [], 0
        for c in ap["sel"]:
            c = list(c[:4]) + ([old_idx[c[4]]] if len(c) > 4 and c[4] in old_idx else [])
            x = baru.pop((c[0], c[1]), None)
            if x:
                if x[3] < c[3]:
                    print(f"    PERINGATAN pelamar turun: {entry['satker'][c[0]][0]} / {entry['kolom'][c[1]]}: {c[3]} -> {x[3]}")
                c, diganti = [c[0], c[1], x[2], x[3], idx], diganti + 1
            out.append(c)
        out += [[*x, idx] for x in baru.values()]
        print(f"  sebagian: {diganti} sel ditimpa, {len(out) - len(ap['sel'])} sel baru; total sel {len(out)}")
        ap = dict(ap, pembaruan=upd, sel=out)
        entry["angka_pelamar"] = ap
    else:
        entry["angka_pelamar"] = {
            "data_per": args.data_per,
            "data_jam": args.data_jam,
            "direkap": date.today().isoformat(),
            "sumber": meta.get("sumber") or "",
            "sumber_url": meta.get("sumber_url") or "",
            "total_formasi": tot_f,
            "total_pelamar": tot_p,
            "sel": sel,
        }
    with open(OUT_PATH, encoding="utf-8") as f:
        store = json.load(f)
    store["instansi"] = [entry if e.get("key") == args.key else e for e in store["instansi"]]
    store["updated_at"] = date.today().isoformat()
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(store, f, ensure_ascii=False, separators=(",", ":"))
    print(f"Tersimpan: {OUT_PATH} ({os.path.getsize(OUT_PATH):,} byte)")


if __name__ == "__main__":
    main()
