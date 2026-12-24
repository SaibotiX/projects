#!/usr/bin/env python3
"""Keeps the official part of the Public Suffix List: python3 tools/trim_suffixes.py <public_suffix_list.dat>"""
import sys
from pathlib import Path

text = Path(sys.argv[1]).read_text("utf-8")
end = text.index("// ===END ICANN DOMAINS===")
(Path(__file__).resolve().parent.parent / "housemates" / "public_suffixes.dat").write_text(text[:end], "utf-8")
