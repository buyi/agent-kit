#!/usr/bin/env python3
"""Compile a mobile-ui-runtime ledger and explicit source observations into trace/2."""

import argparse
import json
from datetime import datetime
from pathlib import Path


def read_json(path):
    return json.loads(Path(path).read_text())


def instant(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def latest_action(actions, at):
    candidates = [item for item in actions if instant(item["at"]) <= instant(at)]
    return candidates[-1] if candidates else None


def compile_trace(case, manifest_path, condition, device_id, build_id, source_events, observations):
    manifest_path = Path(manifest_path)
    manifest = read_json(manifest_path)
    if case.get("schema") != "loopit-device-case/2":
        raise ValueError("case must use loopit-device-case/2")
    if condition not in case.get("conditions", []):
        raise ValueError("condition is not declared by case")
    if not device_id or not build_id:
        raise ValueError("device and build identity are required")
    session_id = manifest.get("context", {}).get("device_session_id")
    if not session_id or manifest.get("context", {}).get("status") != "completed":
        raise ValueError("a completed runtime session manifest is required")
    recorded_build = manifest["context"].get("build_id")
    if recorded_build is not None and recorded_build != build_id:
        raise ValueError("runtime build identity differs from requested build")
    events_path = Path(manifest["events_path"])
    events = [json.loads(line) for line in events_path.read_text().splitlines() if line.strip()]
    opened = [event for event in events if event.get("type") == "device_opened"]
    if len(opened) != 1:
        raise ValueError("expected exactly one device_opened event")
    opened_result = opened[0]["result"]
    if opened_result.get("session_id") != session_id or opened[0].get("device_id") != device_id:
        raise ValueError("runtime session or device identity differs from requested run")
    target = case["target"]
    if opened_result.get("platform") != target["platform"] or opened_result.get("app") != target["app"]:
        raise ValueError("runtime device target differs from case")
    run_start = next((event["at"] for event in events if event.get("type") == "run_started"), None)
    run_end = manifest.get("finished_at")
    if not run_start or not run_end:
        raise ValueError("runtime run bounds are missing")
    declared = {action["id"] for action in case["actions"]}
    trace_events = []
    actions = []
    for line_number, event in enumerate(events, 1):
        if event.get("type") != "ui_action":
            continue
        request, result = event["request"], event["result"]
        action_id = request.get("action_id")
        if not action_id:
            continue
        if action_id not in declared or any(item["id"] == action_id for item in actions):
            raise ValueError(f"unknown or duplicate action_id: {action_id}")
        outcome = "succeeded" if result.get("status") == "ok" else "uncertain" if result.get("status") == "indeterminate" else "rejected"
        action_at = event.get("dispatched_at") if outcome != "rejected" else event.get("requested_at")
        if not action_at or instant(action_at) > instant(event["at"]):
            raise ValueError(f"action {action_id} lacks a valid dispatch or request timestamp")
        receipt = {
            "kind": "action", "id": action_id,
            "receiptRef": f"runtime:{session_id}:event:{line_number}",
            "receiptArtifactPath": str(events_path),
            "outcome": outcome, "sessionId": session_id, "at": action_at,
        }
        actions.append(receipt)
        trace_events.append(receipt)
    for event in events:
        if event.get("type") != "ui_snapshot":
            continue
        snapshot_path = Path(event["snapshot_ref"])
        snapshot = read_json(snapshot_path)
        captured_at = snapshot.get("captured_at")
        if not captured_at:
            raise ValueError(f"snapshot {snapshot_path} lacks capture time")
        action = latest_action(actions, captured_at)
        if action is None:
            continue
        revision = snapshot["revision"]
        trace_events.append({
            "kind": "evidence", "source": "ui", "ref": f"snapshot:r{revision}",
            "actionId": action["id"], "sessionId": session_id,
            "at": captured_at, "collectedAt": event["at"], "artifactPath": str(snapshot_path),
        })
        if snapshot.get("screenshot_path"):
            trace_events.append({
                "kind": "evidence", "source": "screenshot", "ref": f"screenshot:r{revision}",
                "actionId": action["id"], "sessionId": session_id,
                "at": captured_at, "collectedAt": event["at"],
                "artifactPath": snapshot["screenshot_path"],
            })
    for item in source_events:
        if item.get("actionId") not in declared or item.get("source") not in {"log", "network", "analytics", "timing", "build"}:
            raise ValueError("external evidence has an undeclared action or source")
        if not item.get("ref") or not item.get("at"):
            raise ValueError("external evidence needs a ref and source event time")
        trace_events.append({"kind": "evidence", "sessionId": session_id, **item})
    review_times = []
    for item in observations:
        if not item.get("check") or not item.get("refs") or not item.get("at"):
            raise ValueError("observation needs check, refs, and review time")
        review_times.append(item["at"])
        trace_events.append({"kind": "observation", "sessionId": session_id, **item})
    collection_times = [item["collectedAt"] for item in source_events if item.get("collectedAt")]
    reviewed_at = max([run_end, *review_times, *collection_times], key=instant)
    return {
        "schema": "loopit-device-trace/2", "caseId": case["id"],
        "platform": target["platform"], "app": target["app"],
        "provider": opened_result["capabilities"]["provider"],
        "sessionId": session_id, "deviceId": device_id, "buildId": build_id,
        "condition": condition, "startedAt": run_start, "finishedAt": run_end,
        "reviewedAt": reviewed_at, "events": trace_events,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("case")
    parser.add_argument("manifest")
    parser.add_argument("--condition", required=True)
    parser.add_argument("--device-id", required=True)
    parser.add_argument("--build-id", required=True)
    parser.add_argument("--sources", help="JSON array of bounded external evidence receipts")
    parser.add_argument("--observations", help="JSON array of check observations")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    result = compile_trace(
        read_json(args.case), args.manifest, args.condition, args.device_id,
        args.build_id, read_json(args.sources) if args.sources else [],
        read_json(args.observations) if args.observations else [],
    )
    Path(args.out).write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({"trace": args.out, "actions": sum(e["kind"] == "action" for e in result["events"]), "evidence": sum(e["kind"] == "evidence" for e in result["events"])}))


if __name__ == "__main__":
    main()
