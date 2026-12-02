#!/usr/bin/env python3
"""Verify portable device evidence traces and compare A/B native metrics."""

import argparse
import hashlib
import json
import math
import statistics
from datetime import datetime
from pathlib import Path


def read(path):
    return json.loads(Path(path).read_text())


def stamp(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


def evaluate(case, trace):
    if case.get("schema") != "loopit-device-case/2" or trace.get("schema") != "loopit-device-trace/2":
        raise ValueError("unsupported schema")
    if trace.get("caseId") != case.get("id"):
        raise ValueError("case ID mismatch")
    if trace.get("condition") not in case.get("conditions", []):
        raise ValueError("undeclared condition")
    target = case["target"]
    if trace.get("platform") != target["platform"] or trace.get("app") != target["app"]:
        raise ValueError("target mismatch")
    action_ids = [action.get("id") for action in case.get("actions", [])]
    if not action_ids or any(not action_id for action_id in action_ids) or len(set(action_ids)) != len(action_ids):
        raise ValueError("case requires unique action IDs")
    if not case.get("checks") or any(check.get("afterAction") not in action_ids for check in case["checks"]):
        raise ValueError("each check requires a declared afterAction")
    for field in ("provider", "sessionId", "deviceId", "buildId"):
        if not trace.get(field):
            raise ValueError(f"missing {field}")
    start, end = stamp(trace["startedAt"]), stamp(trace["finishedAt"])
    if end < start:
        raise ValueError("negative run duration")
    review_end = stamp(trace.get("reviewedAt", trace["finishedAt"]))
    if review_end < end:
        raise ValueError("review predates capture")
    wall_ms = round((end - start) * 1000)
    tool_ms = trace.get("toolDurationMs")
    if tool_ms is not None and (not isinstance(tool_ms, (int, float)) or not math.isfinite(tool_ms) or tool_ms < 0 or tool_ms > wall_ms + 1):
        raise ValueError("invalid tool duration")
    actions = {}
    evidence = {}
    observations = {}
    problems = []
    for event in trace.get("events", []):
        at = stamp(event["at"])
        event_end = review_end if event.get("kind") == "observation" else end
        if event.get("sessionId") != trace["sessionId"] or not start <= at <= event_end:
            problems.append("foreign or out-of-window event")
            continue
        if event.get("kind") == "action":
            action_id = event.get("id")
            if action_id not in action_ids or action_id in actions or not event.get("receiptRef") or event.get("outcome") not in {"dispatched", "succeeded", "rejected", "uncertain"}:
                problems.append("invalid or duplicate action receipt")
                continue
            action = {"at": at, "receiptRef": event["receiptRef"], "outcome": event["outcome"]}
            if "receiptArtifactPath" in event:
                path = Path(event["receiptArtifactPath"])
                if not path.is_file():
                    problems.append(f"missing action receipt artifact: {action_id}")
                    continue
                action["receiptSha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
            actions[action_id] = action
        elif event.get("kind") == "evidence":
            ref = event.get("ref")
            if not ref or ref in evidence or event.get("source") not in {"ui", "screenshot", "log", "network", "analytics", "timing", "build"} or event.get("actionId") not in action_ids:
                problems.append("invalid or duplicate evidence")
                continue
            collected_at = stamp(event.get("collectedAt", event["at"]))
            if not at <= collected_at <= review_end:
                problems.append(f"invalid evidence collection time: {ref}")
                continue
            item = {"source": event["source"], "at": at, "collectedAt": collected_at, "ref": ref, "actionId": event["actionId"], "external": True}
            if "artifactPath" in event:
                path = Path(event["artifactPath"])
                if not path.is_file():
                    problems.append(f"missing artifact: {ref}")
                    continue
                item["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
                item["external"] = False
            evidence[ref] = item
        elif event.get("kind") == "observation":
            observations.setdefault(event.get("check"), []).append((event, at))
        else:
            problems.append("unknown event kind")
    for item in evidence.values():
        action = actions.get(item["actionId"])
        if action is None or item["at"] < action["at"]:
            problems.append(f"evidence without preceding action: {item['ref']}")
    results = []
    for check in case["checks"]:
        check_id = check["id"]
        action = actions.get(check["afterAction"])
        if action is None or action["outcome"] not in {"dispatched", "succeeded"}:
            results.append({"id": check_id, "status": "insufficient", "reason": "missing or unsuccessful action receipt"})
            continue
        candidates = observations.get(check_id, [])
        if len(candidates) != 1:
            results.append({"id": check_id, "status": "insufficient", "reason": "expected one observation"})
            continue
        observation, at = candidates[0]
        refs = observation.get("refs", [])
        cited = [evidence.get(ref) for ref in refs]
        if at < action["at"] or not refs or any(item is None or item["collectedAt"] > at or item["actionId"] != check["afterAction"] for item in cited):
            results.append({"id": check_id, "status": "insufficient", "reason": "missing or stale evidence"})
            continue
        sources = {item["source"] for item in cited}
        if not set(check["sources"]).issubset(sources):
            results.append({"id": check_id, "status": "insufficient", "reason": "required source missing"})
            continue
        expect = check["expect"]
        op = expect["op"]
        result = {"id": check_id, "afterAction": check["afterAction"], "actionReceiptRef": action["receiptRef"], "refs": refs, "sources": sorted(sources), "basis": "reviewer" if op == "review" else "numeric"}
        if op == "review":
            result["status"] = observation.get("outcome") if observation.get("outcome") in ("pass", "fail") else "insufficient"
        else:
            value = observation.get("value")
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
                result.update(status="insufficient", reason="non-numeric observation")
            else:
                result["value"] = value
                result["unit"] = expect.get("unit")
                result["status"] = "pass" if op == "number" or (op == "eq" and value == expect["value"]) or (op == "lte" and value <= expect["value"]) or (op == "gte" and value >= expect["value"]) else "fail"
                if "derivedField" in expect and result["status"] == "pass":
                    derived_path = Path(observation.get("derivedArtifactPath", ""))
                    if not derived_path.is_file():
                        result.update(status="insufficient", reason="missing derived artifact")
                    else:
                        derived_bytes = derived_path.read_bytes()
                        derived = json.loads(derived_bytes)
                        matching_log = any(item["source"] == "log" and item.get("sha256") == derived.get("sourceSha256") for item in cited)
                        if derived.get(expect["derivedField"]) != value or not matching_log:
                            result.update(status="fail", reason="derived value or source hash mismatch")
                        else:
                            result["derivedSha256"] = hashlib.sha256(derived_bytes).hexdigest()
        results.append(result)
    statuses = {item["status"] for item in results}
    status = "insufficient" if problems or "insufficient" in statuses else "fail" if "fail" in statuses else "pass"
    case_hash = hashlib.sha256(json.dumps(case, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {"schema": "loopit-device-report/2", "caseId": case["id"], "caseHash": case_hash, "target": target, "conditions": case["conditions"], "condition": trace["condition"], "provider": trace["provider"], "sessionId": trace["sessionId"], "deviceId": trace["deviceId"], "buildId": trace["buildId"], "status": status, "actions": [{"id": key, **{field: value[field] for field in ("receiptRef", "receiptSha256", "outcome") if field in value}} for key, value in actions.items()], "checks": results, "problems": problems, "wallDurationMs": wall_ms, "toolDurationMs": tool_ms, "harnessOverheadMs": wall_ms - tool_ms if tool_ms is not None else None, "reviewLagMs": round((review_end - end) * 1000), "evidence": [{k: v for k, v in item.items() if k != "at"} for item in evidence.values()]}


def compare(reports):
    if len(reports) < 2:
        raise ValueError("at least two reports needed")
    first = reports[0]
    for report in reports:
        if report.get("schema") != "loopit-device-report/2" or report["status"] != "pass":
            raise ValueError("all reports must pass")
        for key in ("caseId", "caseHash", "target", "conditions", "deviceId", "buildId"):
            if report[key] != first[key]:
                raise ValueError(f"incomparable {key}")
    groups = {}
    for report in reports:
        groups.setdefault(report["condition"], []).append(report)
    conditions = first["conditions"]
    if len(conditions) != 2 or set(groups) != set(conditions):
        raise ValueError("comparison requires both declared conditions")
    baseline_condition, candidate_condition = conditions
    metrics = {}
    ids = {check["id"] for report in reports for check in report["checks"] if check["basis"] == "numeric"}
    for check_id in sorted(ids):
        values = {}
        for condition in conditions:
            values[condition] = [next(check["value"] for check in report["checks"] if check["id"] == check_id and check["basis"] == "numeric") for report in groups[condition]]
        baseline, candidate = statistics.median(values[baseline_condition]), statistics.median(values[candidate_condition])
        metrics[check_id] = {"samples": values, "medianBaseline": baseline, "medianCandidate": candidate, "delta": candidate - baseline, "changePct": (candidate - baseline) / baseline * 100 if baseline else None}
    return {"schema": "loopit-device-comparison/2", "caseId": first["caseId"], "target": first["target"], "deviceId": first["deviceId"], "buildId": first["buildId"], "baseline": baseline_condition, "candidate": candidate_condition, "count": {key: len(value) for key, value in groups.items()}, "metrics": metrics, "harness": {key: {condition: [report[key] for report in groups[condition]] for condition in conditions} for key in ("wallDurationMs", "toolDurationMs", "harnessOverheadMs")}}


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("evaluate")
    one.add_argument("case")
    one.add_argument("trace")
    one.add_argument("--out", required=True)
    many = sub.add_parser("compare")
    many.add_argument("reports", nargs="+")
    many.add_argument("--out", required=True)
    args = parser.parse_args()
    result = evaluate(read(args.case), read(args.trace)) if args.command == "evaluate" else compare([read(path) for path in args.reports])
    Path(args.out).write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({"status": result.get("status", "ok"), "out": args.out, "metrics": result.get("metrics")}))


if __name__ == "__main__":
    main()
