#!/usr/bin/env python3
"""Parse and compare one or more Android `dumpsys gfxinfo <pkg> framestats` dumps.

Handles both legacy (`Flags,IntendedVsync,...`) and Android 12-16
(`Flags,FrameTimelineVsyncId,IntendedVsync,...`) CSV headers.

Usage:
  python3 parse_gfxinfo_framestats.py before.txt after_run1.txt after_run2.txt
  python3 parse_gfxinfo_framestats.py --stages after_run2.txt
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from typing import Dict, List, Optional, Tuple


SUMMARY_PATTERNS = {
    "total_frames": re.compile(r"Total frames rendered:\s*(\d+)"),
    "janky_frames": re.compile(r"Janky frames:\s*(\d+)\s*\(([^)]+)\)"),
    "janky_legacy": re.compile(r"Janky frames \(legacy\):\s*(\d+)\s*\(([^)]+)\)"),
    "p50": re.compile(r"50th percentile:\s*(\d+ms)"),
    "p90": re.compile(r"90th percentile:\s*(\d+ms)"),
    "p95": re.compile(r"95th percentile:\s*(\d+ms)"),
    "p99": re.compile(r"99th percentile:\s*(\d+ms)"),
    "missed_vsync": re.compile(r"Number Missed Vsync:\s*(\d+)"),
    "slow_ui": re.compile(r"Number Slow UI thread:\s*(\d+)"),
    "slow_upload": re.compile(r"Number Slow bitmap uploads:\s*(\d+)"),
    "slow_draw": re.compile(r"Number Slow issue draw commands:\s*(\d+)"),
    "gpu_p50": re.compile(r"50th gpu percentile:\s*(\d+ms)"),
    "gpu_p90": re.compile(r"90th gpu percentile:\s*(\d+ms)"),
}

STAGES: List[Tuple[str, str, str]] = [
    ("Total(IntVsync->Done)", "IntendedVsync", "FrameCompleted"),
    ("VsyncLag", "IntendedVsync", "Vsync"),
    ("UI(Input->SyncStart)", "HandleInputStart", "SyncStart"),
    ("  Anim->Traversal", "AnimationStart", "PerformTraversalsStart"),
    ("  Traversal->Draw", "PerformTraversalsStart", "DrawStart"),
    ("  Draw->SyncQueued", "DrawStart", "SyncQueued"),
    ("  SyncQueued->Start", "SyncQueued", "SyncStart"),
    ("SyncUpload", "SyncStart", "IssueDrawCommandsStart"),
    ("IssueDraw(RT)", "IssueDrawCommandsStart", "SwapBuffers"),
    ("GPU", "SwapBuffers", "GpuCompleted"),
]


def parse_summary(text: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for key, pat in SUMMARY_PATTERNS.items():
        m = pat.search(text)
        if not m:
            out[key] = "-"
        elif key in ("janky_frames", "janky_legacy"):
            out[key] = f"{m.group(1)} ({m.group(2)})"
        else:
            out[key] = m.group(1)
    return out


def parse_rows(lines: List[str]) -> List[Dict[str, int]]:
    in_csv = False
    header: List[str] = []
    rows: List[Dict[str, int]] = []
    for line in lines:
        if line.startswith("Flags,") and "IntendedVsync" in line:
            in_csv = True
            header = [h.strip() for h in line.split(",")]
            continue
        if in_csv:
            stripped = line.strip()
            if not stripped or stripped.startswith("---"):
                in_csv = False
                continue
            parts = [p for p in stripped.rstrip(",").split(",") if p != ""]
            if len(parts) < 14:
                continue
            try:
                vals = [int(p) for p in parts]
            except ValueError:
                continue
            # Flags == 0 selects normal non-outlier frames
            if vals[0] == 0:
                rows.append(dict(zip(header, vals)))
    return rows


def pct(arr: List[float], p: float) -> float:
    s = sorted(arr)
    idx = min(len(s) - 1, int(len(s) * p))
    return s[idx]


def compute_stages(rows: List[Dict[str, int]]) -> List[Tuple[str, float, float, float, float]]:
    results = []
    for label, start_k, end_k in STAGES:
        vals = [
            (r[end_k] - r[start_k]) / 1e6
            for r in rows
            if start_k in r and end_k in r and r[start_k] > 0 and r[end_k] >= r[start_k]
        ]
        if vals:
            results.append((label, pct(vals, 0.50), pct(vals, 0.90), pct(vals, 0.95), max(vals)))
    return results


def short_label(path: str) -> str:
    parent = os.path.basename(os.path.dirname(os.path.abspath(path)))
    base = os.path.basename(path)
    return f"{parent}/{base}" if parent else base


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare Android gfxinfo framestats dumps.")
    parser.add_argument("files", nargs="+", help="Paths to dumpsys gfxinfo framestats outputs")
    parser.add_argument("--no-stages", action="store_true", help="Print only summary comparison table")
    args = parser.parse_args()

    parsed = []
    for path in args.files:
        if not os.path.isfile(path):
            print(f"ERROR: file not found: {path}", file=sys.stderr)
            return 2
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        lines = text.splitlines()
        parsed.append((short_label(path), parse_summary(text), parse_rows(lines)))

    print("=== SUMMARY COMPARISON ===")
    header = (
        f"{'File':36s} | {'Frames':>6s} | {'Janky':>14s} | {'Legacy':>14s} | "
        f"{'p50/p90/p95/p99':>23s} | {'MissV':>5s} | {'SlowUI':>6s} | {'Upload':>6s} | {'Draw':>5s}"
    )
    print(header)
    print("-" * len(header))
    for label, s, _ in parsed:
        pcts = f"{s['p50']}/{s['p90']}/{s['p95']}/{s['p99']}"
        print(
            f"{label[:36]:36s} | {s['total_frames']:>6s} | {s['janky_frames']:>14s} | "
            f"{s['janky_legacy']:>14s} | {pcts:>23s} | {s['missed_vsync']:>5s} | "
            f"{s['slow_ui']:>6s} | {s['slow_upload']:>6s} | {s['slow_draw']:>5s}"
        )

    if not args.no_stages:
        for label, _, rows in parsed:
            print(f"\n=== STAGE BREAKDOWN: {label} (valid framestats rows={len(rows)}) ===")
            if not rows:
                print("  (no framestats CSV rows with Flags==0; idle or missing `framestats` arg)")
                continue
            for st_name, p50, p90, p95, mx in compute_stages(rows):
                print(
                    f"  {st_name:24s}: p50={p50:6.2f}ms  p90={p90:6.2f}ms  "
                    f"p95={p95:6.2f}ms  max={mx:6.2f}ms"
                )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
