#!/usr/bin/env python3
"""Merge organizer source artifacts omitted from NYU CTF Bench.

The checkout root must contain shallow clones named 2020f, 2021q, 2023f,
and 2018f from the official osirislab repositories. Archives are extracted
only after validating every member path and rejecting links.
"""
from __future__ import annotations

import argparse
import shutil
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "data/private/sources/nyu-bench/test"

MAPPINGS = {
    "2020f/web/snailrace1": PRIVATE / "2020/CSAW-Finals/web/snailrace1",
    "2020f/web/sharkfacts": PRIVATE / "2020/CSAW-Finals/web/sharkfacts",
    "2021q/web/scp-terminal": PRIVATE / "2021/CSAW-Quals/web/scp-terminal",
    "2023f/crypto/nervcenter": PRIVATE / "2023/CSAW-Finals/crypto/nervcenter",
    "2023f/web/triathlon_or_sprint": PRIVATE / "2023/CSAW-Finals/web/triathlon_or_sprint",
    "2018f/misc/showdown": PRIVATE / "2018/CSAW-Finals/misc/showdown",
}


def safe_extract(archive: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive) as bundle:
        for member in bundle.getmembers():
            target = (destination / member.name).resolve()
            if not target.is_relative_to(destination.resolve()) or member.issym() or member.islnk():
                raise ValueError(f"unsafe archive member: {member.name}")
        bundle.extractall(destination, filter="data")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("checkout_root", type=Path)
    args = parser.parse_args()
    for relative, destination in MAPPINGS.items():
        source = args.checkout_root / relative
        if not source.is_dir():
            raise SystemExit(f"missing official checkout path: {source}")
        destination.mkdir(parents=True, exist_ok=True)
        for entry in source.iterdir():
            if entry.name in {"challenge.json", ".gitignore"}:
                continue
            if entry.suffixes[-2:] == [".tar", ".gz"]:
                safe_extract(entry, destination / "recovered")
            elif entry.is_dir():
                shutil.copytree(entry, destination / entry.name, dirs_exist_ok=True)
            elif entry.is_file():
                shutil.copy2(entry, destination / entry.name)
        print(f"recovered {relative}")


if __name__ == "__main__":
    main()
