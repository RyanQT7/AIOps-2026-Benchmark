#!/usr/bin/env python3
"""Extract one data asset, optionally checking its public manifest entry."""
import argparse
import csv
from pathlib import Path, PurePosixPath
import shutil
import stat
from zipfile import ZipFile


def extract(asset, destination, manifest):
    if manifest:
        with manifest.open(newline="", encoding="utf-8") as source:
            matches = [row for row in csv.DictReader(source) if row["archive"] == asset.name]
        if len(matches) != 1 or int(matches[0]["archive_bytes"]) != asset.stat().st_size:
            raise ValueError("Asset name or size differs from the manifest")
    destination = destination.resolve()
    with ZipFile(asset) as archive:
        entries = []
        names = set()
        for item in archive.infolist():
            relative = PurePosixPath(item.filename)
            mode = stat.S_IFMT(item.external_attr >> 16)
            if (relative.is_absolute() or ".." in relative.parts or "\\" in item.filename
                    or ":" in item.filename or relative.suffix != ".csv" or item.is_dir()
                    or mode not in (0, stat.S_IFREG) or relative in names):
                raise ValueError(f"Unexpected archive entry {item.filename!r}")
            names.add(relative)
            target = destination.joinpath(*relative.parts)
            if target.resolve() != target or target.exists():
                raise FileExistsError(target)
            entries.append((item, target))
        if manifest and len(entries) != int(matches[0]["file_count"]):
            raise ValueError("Asset member count differs from the manifest")
        for item, target in entries:
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(item) as source:
                output = target.open("xb")
                try:
                    with output:
                        shutil.copyfileobj(source, output, 2**20)
                except BaseException:
                    target.unlink(missing_ok=True)
                    raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("asset", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args()
    extract(args.asset, args.output, args.manifest)
