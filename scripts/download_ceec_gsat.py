#!/usr/bin/env python3
"""Download all CEEC GSAT exams and answers since 108 Curriculum (111-115)."""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "data" / "ceec_gsat"
OUT_DIR.mkdir(parents=True, exist_ok=True)

BASE_URL = "https://www.ceec.edu.tw"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}


def fetch_page(url: str, retries: int = 3) -> str:
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=15) as resp:
                return resp.read().decode("utf-8", errors="ignore")
        except Exception as e:
            if attempt == retries - 1:
                raise
            time.sleep(1 + attempt)
    return ""


def download_file(url: str, dest: Path, retries: int = 3) -> bool:
    if dest.exists() and dest.stat().st_size > 500:
        return True
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = resp.read()
                # Check for error html
                if data.startswith(b"\r\n\r\n\r\n<!DOCTYPE html") or len(data) < 200:
                    time.sleep(1)
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
                return True
        except Exception as e:
            if attempt == retries - 1:
                print(f"Error downloading {url} -> {dest}: {e}")
                return False
            time.sleep(1 + attempt)
    return False


def collect_exam_catalog() -> dict:
    catalog = {}
    for p in range(1, 5):
        url = f"{BASE_URL}/xmfile?xsmsid=0J052424829869345634&page={p}"
        html = fetch_page(url)
        rows = re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.DOTALL)
        for r in rows:
            text = " ".join(re.sub(r"<[^>]+>", " ", r).split())
            m = re.search(r"(\d{3})學年度學科能力測驗[－\-]([^\s]+)", text)
            if not m:
                continue
            year_str, subject = m.group(1), m.group(2)
            year = int(year_str)
            if not (111 <= year <= 115):
                continue
            key = f"{year}_{subject}"
            if key not in catalog:
                catalog[key] = {
                    "year": year,
                    "subject": subject,
                    "files": {},
                }
            links = re.findall(r"<a[^>]+href=[\"\']([^\"\']+)[\"\'][^>]*>(.*?)</a>", r, re.DOTALL)
            for h, t in links:
                name = re.sub(r"<[^>]+>", "", t).strip()
                full_link = h if h.startswith("http") else BASE_URL + h
                ext = h.split(".")[-1].lower()
                catalog[key]["files"][f"{name}_{ext}"] = full_link
    return catalog


def main():
    print("Collecting CEEC exam index...")
    catalog = collect_exam_catalog()
    catalog_path = OUT_DIR / "ceec_index.json"
    catalog_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Found {len(catalog)} exam subjects. Downloading files...")

    total_downloaded = 0
    total_failed = 0
    for key, info in sorted(catalog.items()):
        exam_dir = OUT_DIR / key
        exam_dir.mkdir(parents=True, exist_ok=True)
        print(f"[{key}]")
        for fname, f_url in info["files"].items():
            ext = fname.split("_")[-1]
            target_name = f"{fname.rsplit('_', 1)[0]}.{ext}"
            target_file = exam_dir / target_name
            ok = download_file(f_url, target_file)
            if ok:
                total_downloaded += 1
                print(f"  OK: {target_name} ({target_file.stat().st_size} bytes)")
            else:
                total_failed += 1
                print(f"  FAIL: {target_name} ({f_url})")

    print(f"Download complete: {total_downloaded} succeeded, {total_failed} failed.")


if __name__ == "__main__":
    main()
