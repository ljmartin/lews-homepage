#!/usr/bin/env python3
"""Fetch missing abstracts from Crossref. Resumable — re-run to continue."""

import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


def strip_jats(text: str) -> str:
    if not text:
        return ""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text)).strip()


def fetch_crossref(doi: str) -> tuple[str, str]:
    """Return (title, abstract) from Crossref, or ("", "")."""
    url = f"https://api.crossref.org/works/{doi}"
    req = urllib.request.Request(url)
    req.add_header("User-Agent", "lews-homepage/1.0 (mailto:lews@example.com)")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = json.loads(resp.read())
    except Exception as e:
        return "", f"ERROR:{e}"
    msg = body.get("message", {})
    title = (msg.get("title") or [""])[0] or ""
    abstract = strip_jats(msg.get("abstract") or "")
    return title, abstract


def save(data: list, path: Path) -> None:
    """Atomic-ish save: write to temp then rename."""
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    tmp.replace(path)


def main():
    if len(sys.argv) < 2:
        print(f"Usage: {sys.argv[0]} <labels.json> [output.json]")
        print("Re-run the same command to resume from where it left off.")
        sys.exit(1)

    input_path = Path(sys.argv[1])
    output_path = Path(sys.argv[2]) if len(sys.argv) > 2 else input_path.with_name(
        input_path.stem + "_enriched.json"
    )

    # Load from output if it exists (resume), otherwise from input
    if output_path.exists():
        data = json.loads(output_path.read_text())
        print(f"Resuming: {output_path} ({len(data)} papers)")
    else:
        data = json.loads(input_path.read_text())
        print(f"Starting fresh: {len(data)} papers from {input_path}")

    # Count current state
    total = len(data)
    with_abs = sum(1 for d in data if d.get("abstract"))
    missing = [(i, d) for i, d in enumerate(data) if not d.get("abstract") and d.get("doi")]
    print(f"  {with_abs} have abstracts, {len(missing)} missing")

    if not missing:
        print("All done!")
        return

    filled = 0
    errors = 0
    t0 = time.time()
    for idx, (i, d) in enumerate(missing, 1):
        doi = d["doi"]
        title, abstract = fetch_crossref(doi)

        if abstract and not abstract.startswith("ERROR:"):
            d["abstract"] = abstract
            if not d.get("title"):
                d["title"] = title
            filled += 1
            status = f"✓ {len(abstract.split())}w"
        else:
            errors += 1
            status = f"✗"

        elapsed = time.time() - t0
        rate = idx / elapsed if elapsed > 0 else 0
        eta = (len(missing) - idx) / rate if rate > 0 else 0
        print(
            f"  [{idx}/{len(missing)}] {doi} {status}  "
            f"({filled} ok, {errors} fail, {rate:.1f}/s, ETA {eta:.0f}s)",
            flush=True,
        )

        # Save after EVERY paper — disk is cheap, re-running is expensive
        if idx % 10 == 0:
            save(data, output_path)

        time.sleep(0.55)  # polite to Crossref public API

    # Final save
    save(data, output_path)

    final_with = sum(1 for d in data if d.get("abstract"))
    print(f"\nDone! {final_with}/{total} have abstracts ({filled} new, {errors} failed)")
    print(f"Output → {output_path}")


if __name__ == "__main__":
    main()
