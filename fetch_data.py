#!/usr/bin/env python3
"""Download the dictionary database published by Mo Co' Dit (FuoriFuoco APS) into data/."""
import gzip, json, re, urllib.request
from pathlib import Path

BASE = "https://mocodit.fuorifuocoaps.org/data/"
out = Path(__file__).resolve().parent / "data"
out.mkdir(exist_ok=True)
raw = urllib.request.urlopen(BASE + "manifest.json").read()
m = json.loads(raw)
name = m["database_file"]
if not re.fullmatch(r"dictionary-[a-f0-9]{64}\.sqlite\.gz", name):
    raise SystemExit(f"unexpected file name in manifest: {name!r}")
blob = urllib.request.urlopen(BASE + name).read()
db = gzip.decompress(blob)
if len(blob) != m["size_bytes"] or len(db) != m["uncompressed_size_bytes"]:
    raise SystemExit("incomplete download, try again")
(out / "manifest.json").write_bytes(raw)
(out / "dictionary.sqlite").write_bytes(db)
print(f"data/dictionary.sqlite: {m['entries']} entries, {m['pairs']} pairs")
