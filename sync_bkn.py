"""
Script Mirror & Kompresi Data Formasi CPNS 2026 SSCASN BKN
Menarik data penuh (>50 MB) dari server BKN, menyaring khusus CPNS 2026,
menghilangkan field redundan/UUID agar ukuran file menyusut drastis (~3-8 MB),
serta memecah otomatis menjadi beberapa bagian jika sangat besar agar 100% aman
diambil oleh Google Apps Script (limit 50 MB) dan Web App.
"""

import gzip
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone, timedelta

EVENT_API_URL = "https://api-rekrutmen.bkn.go.id/portal/api/event"
SPF_API_BASE = "https://api-rekrutmen.bkn.go.id/portal/api/spf"
DEFAULT_CASN_EVENT_ID = "01a1f6d0-b9de-7098-8ffc-ea929f5ad285"
CHUNK_SIZE = 10000  # Maksimal 10.000 item CPNS per file JSON agar sangat ringan (<10 MB)

def clean_html(text):
    if not text:
        return ""
    text = re.sub(r"<[^>]*>", " ", str(text))
    text = re.sub(r"[\r\n\t]+", " ", text)
    return re.sub(r"\s{2,}", " ", text).strip()

def fetch_json_url(url, max_retries=3):
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Accept-Encoding": "gzip, deflate",
        "Referer": "https://sscasn.bkn.go.id/",
        "Origin": "https://sscasn.bkn.go.id"
    }
    for attempt in range(1, max_retries + 1):
        try:
            print(f"Percobaan ke-{attempt} mengambil data dari {url}...")
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=120) as resp:
                raw_bytes = resp.read()
                encoding = (resp.headers.get("Content-Encoding") or "").lower()
                if "gzip" in encoding:
                    raw_bytes = gzip.decompress(raw_bytes)
                text = raw_bytes.decode("utf-8")
                return json.loads(text)
        except Exception as e:
            print(f"Percobaan {attempt} gagal: {e}")
            if attempt < max_retries:
                time.sleep(5 * attempt)
            else:
                raise

def get_casn_event_id():
    try:
        ev_payload = fetch_json_url(EVENT_API_URL, max_retries=2)
        for ev in ev_payload.get("data") or []:
            nama = str(ev.get("nama_event", "")).lower()
            if "casn nasional" in nama or "cpns" in nama:
                eid = ev.get("event_id")
                if eid:
                    print(f"Event CPNS ditemukan: {ev.get('nama_event')} ({eid})")
                    return eid
    except Exception as e:
        print(f"Gagal membaca /portal/api/event ({e}), memakai default event_id.")
    return DEFAULT_CASN_EVENT_ID

def fetch_bkn_data():
    event_id = get_casn_event_id()
    target_url = f"{SPF_API_BASE}/{event_id}"
    return fetch_json_url(target_url, max_retries=3)

def main():
    soft_fail = "--soft-fail" in sys.argv
    print("Mengambil data dari SSCASN BKN...")
    try:
        payload = fetch_bkn_data()
    except Exception as e:
        print(f"Server BKN sedang tidak tersedia / error: {e}")
        if soft_fail:
            print("Mode --soft-fail aktif: Data lama di repository tetap dipertahankan.")
            sys.exit(0)
        sys.exit(1)

    all_items = payload.get("data", [])
    print(f"Total seluruh item mentah dari BKN: {len(all_items)}")

    # Filter khusus CPNS 2026
    cpns_items = [
        item for item in all_items
        if item.get("jenis_pengadaan") == "CPNS" or "CASN Nasional" in str(item.get("nama_event", ""))
    ]
    print(f"Total item khusus CPNS 2026: {len(cpns_items)}")

    # Deduplikasi persyaratan agar file super ringkas
    syarat_map = {}
    syarat_list = []

    def get_syarat_id(text):
        if text not in syarat_map:
            idx = len(syarat_list)
            syarat_map[text] = idx
            syarat_list.append(text)
        return syarat_map[text]

    compact_items = []
    for item in cpns_items:
        req_ids = []
        for p in item.get("persyaratan") or []:
            nama_syarat = clean_html(p.get("nama", ""))
            if nama_syarat:
                req_ids.append(get_syarat_id(nama_syarat))

        compact_items.append({
            "id": item.get("id", ""),
            "ins": item.get("instansi", ""),
            "jab": item.get("nama_jabatan", ""),
            "jf": item.get("jenis_formasi", ""),
            "jml": item.get("jumlah") or 0,
            "grp": item.get("group_pendidikan") or "",
            "pend": item.get("nama_pendidikan") or "",
            "lok": item.get("lokasi_formasi") or "",
            "umin": item.get("usia_min"),
            "umax": item.get("usia_max"),
            "gmin": item.get("penghasilan_min") or 0,
            "gmax": item.get("penghasilan_max") or 0,
            "req": req_ids
        })

    wib = timezone(timedelta(hours=7))
    updated_at = datetime.now(wib).strftime("%d %b %Y %H:%M:%S WIB")

    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
    os.makedirs(out_dir, exist_ok=True)

    # Pecah per chunk (misal 10.000 item per file) agar tidak pernah mendekati batas 50 MB Apps Script
    total_chunks = max(1, (len(compact_items) + CHUNK_SIZE - 1) // CHUNK_SIZE)
    chunk_files = []

    for i in range(total_chunks):
        chunk_data = compact_items[i * CHUNK_SIZE : (i + 1) * CHUNK_SIZE]
        chunk_filename = f"cpns_2026_part_{i + 1}.json"
        chunk_path = os.path.join(out_dir, chunk_filename)
        with open(chunk_path, "w", encoding="utf-8") as f:
            json.dump({
                "part": i + 1,
                "total_parts": total_chunks,
                "items": chunk_data
            }, f, ensure_ascii=False, separators=(",", ":"))
        size_mb = os.path.getsize(chunk_path) / (1024 * 1024)
        print(f"Menyimpan {chunk_filename}: {len(chunk_data)} item ({size_mb:.2f} MB)")
        chunk_files.append(chunk_filename)

    # Simpan file manifest & kamus persyaratan
    manifest_path = os.path.join(out_dir, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump({
            "updated_at": updated_at,
            "total_raw_items": len(all_items),
            "total_cpns_items": len(compact_items),
            "total_parts": total_chunks,
            "parts": chunk_files,
            "syarat_dict": syarat_list
        }, f, ensure_ascii=False, separators=(",", ":"))

    print(f"Selesai! Manifest disimpan di {manifest_path} (Update: {updated_at})")

if __name__ == "__main__":
    main()
