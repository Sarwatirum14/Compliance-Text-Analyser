"""Batch tool: compliance-scan contracts/ -o reports/"""
import argparse
import json
import sys
from pathlib import Path

from .analyse import DocumentError, analyse, read_document

SUFFIXES = {".pdf", ".txt", ".md"}


def collect(paths):
    for p in map(Path, paths):
        if p.is_dir():
            yield from sorted(f for f in p.rglob("*") if f.suffix.lower() in SUFFIXES)
        else:
            yield p


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="compliance-scan", description="Extract dates, entities and risk flags.")
    ap.add_argument("paths", nargs="+", help="files or folders (PDF, TXT, MD)")
    ap.add_argument("-o", "--out", type=Path, help="write one JSON report per document into this folder")
    ap.add_argument("--engine", choices=["auto", "llm", "rules"], default="auto")
    ap.add_argument("--fail-on", choices=["high", "medium", "low"], help="exit 2 if a risk this severe is found")
    a = ap.parse_args(argv)
    levels = ["low", "medium", "high"]
    failed, blocked, used = False, False, set()
    for path in collect(a.paths):
        try:
            r = analyse(read_document(path.name, path.read_bytes()), a.engine)
        except (DocumentError, OSError) as exc:
            print(f"ERROR  {path}: {exc}", file=sys.stderr)
            failed = True
            continue
        print(f"{path}  score {r['risk_score']:>3}  dates {len(r['dates'])}  "
              f"entities {len(r['entities'])}  risks {len(r['risks'])}  [{r['engine']}]")
        for x in r["risks"]:
            print(f"    {x['severity'].upper():<6} {x['category']}: \"{' '.join(x['quote'].split())[:90]}\"")
            blocked |= bool(a.fail_on) and levels.index(x["severity"]) >= levels.index(a.fail_on)
        if a.out:
            a.out.mkdir(parents=True, exist_ok=True)
            name = path.name + ".json"
            if name in used:                                # same file name in two folders
                name = f"{path.parent.name}_{name}"
            used.add(name)
            r.pop("text")
            (a.out / name).write_text(json.dumps(r, indent=2, ensure_ascii=False), encoding="utf-8")
    return 1 if failed else 2 if blocked else 0


if __name__ == "__main__":
    sys.exit(main())
