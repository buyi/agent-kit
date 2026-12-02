#!/usr/bin/env python3
"""Extract the final visible Android T8 and verify Pool handoff for this case."""

import argparse
import hashlib
import json
import re
from pathlib import Path


def extract(log_text, project_id, condition):
    if condition not in ("off", "on"):
        raise ValueError("unexpected condition")
    project = project_id.split("-", 1)[0]
    lines = log_text.splitlines()
    emit = []
    for line_number, line in enumerate(lines, 1):
        if "[timing] EMIT " not in line or "visibility=visible" not in line or "pos=0" not in line or f"proj={project}" not in line:
            continue
        webview = re.search(r"\bwv=([0-9a-f]+)\b", line)
        visual = re.search(r"\bvisualReady:(\d+)\b", line)
        if webview and visual:
            emit.append((line_number, webview.group(1), int(visual.group(1))))
    if len(emit) != 1:
        raise ValueError(f"expected one final visible T8, found {len(emit)}")
    emit_line, webview_id, visual_ready = emit[0]
    acquisitions = []
    for line_number, line in enumerate(lines[:emit_line], 1):
        if f"[acquire] owner=tag:0 game={project}" not in line:
            continue
        previous = re.search(rf"\bwv={re.escape(webview_id)}:O:owner=([\w:.-]+)", line)
        if previous:
            acquisitions.append((line_number, previous.group(1)))
    if len(acquisitions) != 1:
        raise ValueError(f"expected one matching Pool handoff, found {len(acquisitions)}")
    acquire_line, previous_owner = acquisitions[0]
    if condition == "on" and not previous_owner.startswith("preload:"):
        raise ValueError(f"enabled run did not take a preload slot: {previous_owner}")
    if condition == "off" and previous_owner.startswith("preload:"):
        raise ValueError("disabled run took a preload slot")
    return {"condition": condition, "projectPrefix": project, "webviewId": webview_id, "previousOwner": previous_owner, "visualReadyMs": visual_ready, "emitLine": emit_line, "acquireLine": acquire_line}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", required=True)
    parser.add_argument("--log", required=True)
    parser.add_argument("--condition", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    case = json.loads(Path(args.case).read_text())
    log_bytes = Path(args.log).read_bytes()
    result = extract(log_bytes.decode(errors="replace"), case["target"]["content"], args.condition)
    result["sourceSha256"] = hashlib.sha256(log_bytes).hexdigest()
    Path(args.out).write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
