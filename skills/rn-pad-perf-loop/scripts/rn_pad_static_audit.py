#!/usr/bin/env python3
"""Static scanner for common React Native / Expo Pad & iPad performance hazards.

Scans TS/TSX/JS/Kotlin/Swift files under a repo root and reports high-signal
candidates grouped by category:
  1. raw_blurhash: BlurHash literal missing `blurhash:/` scheme
  2. module_top_dimensions: `Dimensions.get("window"|"screen")` outside components
  3. unguarded_scroll_spring: `withSpring(0)` inside scroll handlers without guard
  4. animated_loop_sites: `Animated.loop(` / `withRepeat(` sites to audit active/cleanup
  5. native_android_choreographer_predraw: `postFrameCallback` / `addOnPreDrawListener`
  6. native_ios_observer_array: `removeObserver(...)` passed plural/array variable
  7. oversized_screen_ratio: `SCREEN_W * 0.x` or `/ 2` cover sizing candidates

Usage:
  python3 rn_pad_static_audit.py /path/to/rn-repo [--max-per-cat 30]
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from collections import defaultdict
from typing import Dict, List, Tuple

SKIP_DIRS = {
    "node_modules",
    ".git",
    "build",
    "dist",
    ".expo",
    "Pods",
    ".gradle",
    "__tests__",
    "__mocks__",
    "coverage",
    "android/app/build",
    "ios/build",
}

TS_EXTS = (".ts", ".tsx", ".js", ".jsx")
KT_EXTS = (".kt", ".java")
SWIFT_EXTS = (".swift", ".m", ".mm")

PAT_BLURHASH_PROP = re.compile(r"""(?:blurhash\s*[:=]\s*["']|PLACEHOLDER\s*=\s*["'])([A-Za-z0-9#$%*+,\-.:;=?@\[\]^_{|}~]{20,})["']""")
PAT_DIM_GET = re.compile(r"""Dimensions\.get\(\s*["'](window|screen)["']\s*\)""")
PAT_SCROLL_SPRING = re.compile(r"""\.value\s*=\s*withSpring\(\s*0\s*\)""")
PAT_ANIM_LOOP = re.compile(r"""\b(?:Animated\.loop|withRepeat)\s*\(""")
PAT_KT_PREDRAW_CHOREO = re.compile(r"""\b(?:addOnPreDrawListener|postFrameCallback)\s*\(""")
PAT_SWIFT_REMOVE_ARRAY = re.compile(r"""removeObserver\(\s*[A-Za-z_][A-Za-z0-9_]*Observers\b""")
PAT_COVER_RATIO = re.compile(r"""(?:COVER_WIDTH|IMAGE_WIDTH|BANNER_WIDTH|HERO_WIDTH)\s*=\s*.*(?:SCREEN_W|SCREEN_WIDTH)""")


def should_skip_dir(rel_dir: str) -> bool:
    parts = set(rel_dir.split(os.sep))
    if parts & SKIP_DIRS:
        return True
    for s in SKIP_DIRS:
        if "/" in s and s in rel_dir.replace(os.sep, "/"):
            return True
    return False


def is_test_file(name: str) -> bool:
    return (
        ".test." in name
        or ".spec." in name
        or name.endswith("Test.kt")
        or name.endswith("Tests.swift")
    )


def scan_repo(root: str) -> Dict[str, List[Tuple[str, int, str]]]:
    findings: Dict[str, List[Tuple[str, int, str]]] = defaultdict(list)

    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = os.path.relpath(dirpath, root)
        if rel_dir != "." and should_skip_dir(rel_dir):
            dirnames[:] = []
            continue
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]

        for fname in filenames:
            if is_test_file(fname):
                continue
            ext = os.path.splitext(fname)[1]
            if ext not in TS_EXTS + KT_EXTS + SWIFT_EXTS:
                continue
            fpath = os.path.join(dirpath, fname)
            rel_path = os.path.relpath(fpath, root)
            try:
                with open(fpath, "r", encoding="utf-8", errors="ignore") as fh:
                    lines = fh.readlines()
            except OSError:
                continue

            if ext in TS_EXTS:
                for idx, line in enumerate(lines, 1):
                    stripped = line.strip()
                    if stripped.startswith("//") or stripped.startswith("*"):
                        continue
                    m = PAT_BLURHASH_PROP.search(line)
                    if m and not m.group(1).startswith("blurhash:/") and not m.group(1).startswith("http"):
                        findings["1_raw_blurhash"].append((rel_path, idx, stripped[:110]))
                    if PAT_DIM_GET.search(line) and (line.startswith("const ") or line.startswith("export const ") or line.startswith("let ")):
                        findings["2_module_top_dimensions"].append((rel_path, idx, stripped[:110]))
                    if PAT_SCROLL_SPRING.search(line):
                        findings["3_scroll_withSpring_zero"].append((rel_path, idx, stripped[:110]))
                    if PAT_ANIM_LOOP.search(line):
                        findings["4_animated_loop_or_withRepeat"].append((rel_path, idx, stripped[:110]))
                    if PAT_COVER_RATIO.search(line):
                        findings["7_static_screen_cover_width"].append((rel_path, idx, stripped[:110]))
            elif ext in KT_EXTS:
                for idx, line in enumerate(lines, 1):
                    stripped = line.strip()
                    if stripped.startswith("//") or stripped.startswith("*"):
                        continue
                    if PAT_KT_PREDRAW_CHOREO.search(line):
                        findings["5_android_predraw_or_choreographer"].append((rel_path, idx, stripped[:110]))
            elif ext in SWIFT_EXTS:
                for idx, line in enumerate(lines, 1):
                    stripped = line.strip()
                    if stripped.startswith("//") or stripped.startswith("*"):
                        continue
                    if PAT_SWIFT_REMOVE_ARRAY.search(line):
                        findings["6_ios_removeObserver_plural"].append((rel_path, idx, stripped[:110]))

    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description="Static RN Pad/iPad performance hazard scanner.")
    parser.add_argument("repo_root", help="Path to React Native / Expo repository root")
    parser.add_argument("--max-per-cat", type=int, default=25, help="Max hits printed per category")
    args = parser.parse_args()

    root = os.path.abspath(args.repo_root)
    if not os.path.isdir(root):
        print(f"ERROR: directory not found: {root}", file=sys.stderr)
        return 2

    findings = scan_repo(root)
    print(f"RN Pad/iPad Static Audit — {root}\n")
    total = 0
    for cat in sorted(findings.keys()):
        items = findings[cat]
        total += len(items)
        print(f"=== {cat} ({len(items)} hits) ===")
        for rel_path, line_no, snippet in items[: args.max_per_cat]:
            print(f"  {rel_path}:{line_no}  {snippet}")
        if len(items) > args.max_per_cat:
            print(f"  ... ({len(items) - args.max_per_cat} more; use --max-per-cat to expand)")
        print()

    if total == 0:
        print("No hits found across all 7 hazard categories.")
    else:
        print(f"Total candidate hits: {total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
