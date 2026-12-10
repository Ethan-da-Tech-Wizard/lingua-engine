#!/usr/bin/env python3
"""
Optional offline neural translation model installer using Argos Translate (MIT / CC0).

Downloads open-source CTranslate2 / OpenNMT translation packages for offline use.
Usage:
    python3 scripts/install_offline_models.py --pair en-hi
"""

from __future__ import annotations

import argparse
import sys


def install_pair(src: str, tgt: str) -> None:
    try:
        import argostranslate.package as pkg
    except ImportError:
        print(
            "argostranslate is not installed in this environment.\n"
            "Install it with: pip install argostranslate\n"
            "Then re-run this script to download offline neural models.",
            file=sys.stderr,
        )
        sys.exit(1)

    print("[argos] Updating open-source package index...")
    pkg.update_package_index()
    available = pkg.get_available_packages()

    for a, b in [(src, tgt), (tgt, src)]:
        matches = [p for p in available if p.from_code == a and p.to_code == b]
        if not matches:
            print(f"[warn] No Argos package found for {a} -> {b}")
            continue
        chosen = matches[0]
        print(f"[argos] Downloading & installing offline model: {a} -> {b} ({chosen}) ...")
        download_path = chosen.download()
        pkg.install_from_path(download_path)
        print(f"[argos] Installed {a} -> {b} for 100% offline use.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Install offline Argos Translate neural models.")
    parser.add_argument("--pair", default="en-hi", help="Language pair, e.g. en-hi, en-es")
    args = parser.parse_args()
    parts = args.pair.split("-")
    if len(parts) != 2:
        print("Invalid --pair format. Expected e.g. en-hi", file=sys.stderr)
        sys.exit(1)
    install_pair(parts[0], parts[1])


if __name__ == "__main__":
    main()
