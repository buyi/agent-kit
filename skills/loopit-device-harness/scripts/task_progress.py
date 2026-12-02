#!/usr/bin/env python3
"""Persist verification progress and adapt a bounded completion gate to Codex.

This script never executes a next action, starts an agent, or grants permission.
"""

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import shlex
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from verify import evaluate


MAX_BYTES = 2_000_000
TASK_SCHEMA = "loopit-device-task/1"
PLAN_SCHEMA = "loopit-device-task-plan/1"
STATUSES = {"pending", "running", "recoverable", "waiting"}


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def read_json(path):
    with Path(path).open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("JSON exceeds size limit")
    return json.loads(data)


def workspace(cwd):
    directory = Path(cwd).resolve(strict=True)
    if not directory.is_dir():
        raise ValueError("workspace must be a directory")
    return next((item for item in (directory, *directory.parents) if (item / ".git").exists()), directory)


def location(cwd, host, session_id):
    if host not in {"codex", "claude", "dsh", "grok", "other"} or not session_id or len(session_id) > 512:
        raise ValueError("host and agent session ID are required")
    root = workspace(cwd)
    return root / "artifacts/loopit-device-harness/task-state" / (digest([host, session_id]) + ".json")


def artifact(run_dir, relative):
    if not isinstance(relative, str) or not relative or Path(relative).is_absolute():
        raise ValueError("artifact paths must be relative to runDir")
    root = Path(run_dir).resolve(strict=True)
    path = (root / relative).resolve()
    if not path.is_relative_to(root):
        raise ValueError("artifact path escapes runDir")
    return path


def fingerprint(path):
    with Path(path).open("rb") as stream:
        result = hashlib.file_digest(stream, "sha256").hexdigest()
    return result


@contextlib.contextmanager
def locked(path, create=False):
    if create:
        path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    if not path.parent.exists():
        raise FileNotFoundError(path)
    lock = path.with_suffix(".lock")
    fd = os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def save(path, state):
    if path.is_symlink():
        raise ValueError("state path must not be a symlink")
    state["updatedAt"] = now()
    fd, temporary = tempfile.mkstemp(prefix=".progress-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(state, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def load(path, cwd, host, session_id):
    if path.is_symlink():
        raise ValueError("state path must not be a symlink")
    state = read_json(path)
    if state.get("schema") != TASK_SCHEMA or state.get("binding") != {
        "host": host, "sessionId": session_id, "workspace": str(workspace(cwd))
    }:
        raise ValueError("task binding mismatch")
    return state


def initialize(plan, run_dir, cwd, host, session_id):
    if plan.get("schema") != PLAN_SCHEMA or not plan.get("taskId") or not plan.get("scope"):
        raise ValueError("plan requires schema, taskId and scope")
    run_dir = str(Path(run_dir).resolve(strict=True))
    steps = plan.get("steps")
    if not isinstance(steps, list) or not 1 <= len(steps) <= 200:
        raise ValueError("plan requires 1..200 steps")
    ids = [step["id"] for step in steps]
    if len(set(ids)) != len(ids) or any(not isinstance(item, str) or not item for item in ids):
        raise ValueError("step IDs must be unique strings")
    seen = set()
    for step in steps:
        if not isinstance(step.get("nextAction"), str) or not step["nextAction"].strip():
            raise ValueError("each step requires nextAction")
        if not set(step.get("dependsOn", [])).issubset(seen):
            raise ValueError("dependencies must name earlier steps")
        seen.add(step["id"])
        kind = step.get("kind")
        fields = {"command": [], "case": ["case", "trace", "report"], "artifact": ["path"]}.get(kind)
        if fields is None:
            raise ValueError("unsupported step kind")
        for field in fields:
            artifact(run_dir, step[field])
        if kind == "case":
            step["caseSha256"] = fingerprint(artifact(run_dir, step["case"]))
            accepted = step.get("acceptedStatuses", ["pass"])
            if not accepted or not set(accepted).issubset({"pass", "fail"}):
                raise ValueError("case accepts pass and/or fail; insufficient remains unfinished")
            if not step.get("buildId") or not step.get("deviceId"):
                raise ValueError("case step requires pinned buildId and deviceId")
    limits = {"maxContinuations": 12, "maxNoProgress": 3, **plan.get("limits", {})}
    if set(limits) != {"maxContinuations", "maxNoProgress"} or any(type(v) is not int or not 1 <= v <= 100 for v in limits.values()):
        raise ValueError("limits must be integers in 1..100")
    state = {"schema": TASK_SCHEMA, "taskId": plan["taskId"], "scope": plan["scope"],
             "binding": {"host": host, "sessionId": session_id, "workspace": str(workspace(cwd))},
             "runDir": run_dir, "createdAt": now(), "control": "active", "steps": steps,
             "progress": {}, "limits": limits,
             "gate": {"continuations": 0, "noProgress": 0, "fingerprint": None}}
    path = location(cwd, host, session_id)
    with locked(path, create=True):
        if path.exists():
            old = load(path, cwd, host, session_id)
            if assess(old)["decision"] != "complete":
                raise ValueError("session already has unfinished work; preserve its scope")
            archive = path.with_name(path.stem + "-" + digest([old["taskId"], old["createdAt"]]) + ".archive.json")
            if archive.exists():
                raise ValueError("task archive already exists")
            save(archive, old)
        save(path, state)
    return {"statePath": str(path), "taskId": state["taskId"]}


def step_by_id(state, step_id):
    return next(step for step in state["steps"] if step["id"] == step_id)


def record(state, step_id, source):
    """Register a sanitized tool-result JSON, retaining the source and its hash."""
    if step_by_id(state, step_id)["kind"] != "command":
        raise ValueError("record is for command steps")
    path = artifact(state["runDir"], source)
    if path.stat().st_mtime < datetime.fromisoformat(state["createdAt"]).timestamp():
        raise ValueError("command receipt predates task registration")
    data = read_json(path)
    codes = [data[key] for key in ("exit_code", "exitCode", "returncode") if key in data]
    if not codes or any(type(code) is not int for code in codes) or len(set(codes)) != 1:
        raise ValueError("source requires one unambiguous integer command exit code")
    state["progress"][step_id] = {"status": "completed" if codes[0] == 0 else "recoverable",
        "receipt": source, "sha256": fingerprint(path), "exitCode": codes[0], "recordedAt": now()}


def update(state, step_id, status, reason, next_action, evidence):
    step_by_id(state, step_id)
    if status not in STATUSES or not reason.strip() or not next_action.strip():
        raise ValueError("update requires a valid status, reason and next action")
    if status == "waiting" and evidence is None:
        raise ValueError("waiting requires evidence of missing input, permission or external dependency")
    progress = {"status": status, "reason": reason, "nextAction": next_action}
    if evidence:
        progress.update(evidence=evidence, sha256=fingerprint(artifact(state["runDir"], evidence)))
    state["progress"][step_id] = progress


def inspect_step(state, step):
    progress = state["progress"].get(step["id"], {})
    result = {"id": step["id"], "status": progress.get("status", "pending"),
              "nextAction": progress.get("nextAction", step["nextAction"])}
    try:
        if progress.get("evidence"):
            if fingerprint(artifact(state["runDir"], progress["evidence"])) != progress["sha256"]:
                raise ValueError("blocker evidence changed")
            result["evidenceHash"] = progress["sha256"]
        if step["kind"] == "command" and progress.get("receipt"):
            path = artifact(state["runDir"], progress["receipt"])
            if fingerprint(path) != progress["sha256"]:
                raise ValueError("command receipt changed")
            result.update(status="completed" if progress["exitCode"] == 0 else "recoverable",
                          evidenceHash=progress["sha256"], exitCode=progress["exitCode"])
        elif step["kind"] == "case":
            if fingerprint(artifact(state["runDir"], step["case"])) != step["caseSha256"]:
                raise ValueError("case definition changed since task registration")
            case, trace, report = [read_json(artifact(state["runDir"], step[key])) for key in ("case", "trace", "report")]
            for key in ("buildId", "deviceId"):
                if trace.get(key) != step[key]:
                    raise ValueError(f"case {key} mismatch")
            if datetime.fromisoformat(trace["startedAt"].replace("Z", "+00:00")) < datetime.fromisoformat(state["createdAt"]):
                raise ValueError("case trace predates task registration")
            expected = evaluate(case, trace)
            if expected != report:
                raise ValueError("stored report differs from current evidence evaluation")
            result.update(verdict=report["status"], evidenceHash=digest(report))
            if report["status"] in step.get("acceptedStatuses", ["pass"]) and not report["problems"]:
                result["status"] = "completed"
            elif result["status"] != "waiting":
                result["status"] = "recoverable"
        elif step["kind"] == "artifact":
            path = artifact(state["runDir"], step["path"])
            if not path.is_file() or path.stat().st_size == 0 or path.stat().st_mtime < datetime.fromisoformat(state["createdAt"]).timestamp():
                raise ValueError("missing, empty or old delivery artifact")
            result.update(status="completed", evidenceHash=fingerprint(path))
    except (OSError, ValueError, KeyError, TypeError) as error:
        result["issue"] = str(error)
        if result["status"] != "waiting" or not result.get("evidenceHash"):
            result["status"] = "pending"
    return result


def assess(state):
    results = []
    completed = set()
    for step in state["steps"]:
        result = inspect_step(state, step)
        dependencies = set(step.get("dependsOn", [])) - completed
        if dependencies:
            result.update(status="dependent", dependencies=sorted(dependencies))
        elif result["status"] == "completed":
            completed.add(step["id"])
        results.append(result)
    actionable = [r for r in results if r["status"] in {"pending", "running", "recoverable"}]
    decision = "paused" if state["control"] == "paused" else "complete" if len(completed) == len(results) else "continue" if actionable else "wait"
    return {"taskId": state["taskId"], "decision": decision, "steps": results,
            "next": actionable[0] if actionable else None}


def stop_decision(state):
    result = assess(state)
    if result["decision"] != "continue":
        return result
    signature = digest([{k: v for k, v in r.items() if k not in {"nextAction", "issue"}} for r in result["steps"]])
    gate = state["gate"]
    gate["noProgress"] = gate["noProgress"] + 1 if signature == gate["fingerprint"] else 0
    gate["fingerprint"] = signature
    if gate["continuations"] >= state["limits"]["maxContinuations"] or gate["noProgress"] >= state["limits"]["maxNoProgress"]:
        result["decision"] = "limit"
    else:
        gate["continuations"] += 1
    return result


def hook(event):
    """Codex's wire format is intentionally isolated from the progress evaluator."""
    if not isinstance(event, dict):
        raise ValueError("hook input must be an object")
    name = event.get("hook_event_name")
    if name not in {"Stop", "SessionStart", "Interrupt"}:
        return {}
    cwd, session = event.get("cwd"), event.get("session_id")
    if not cwd or not session:
        return {}
    path = location(cwd, "codex", session)
    if not path.exists():
        return {}
    with locked(path):
        state = load(path, cwd, "codex", session)
        if name == "Interrupt":
            state["control"] = "paused"
            state["interruptedAt"] = now()
            save(path, state)
            return {}
        result = stop_decision(state) if name == "Stop" else assess(state)
        state["lastCheck"] = {"at": now(), "decision": result["decision"]}
        save(path, state)
    summary = f"Verification task {state['taskId']}: {result['decision']}. State: {path}. "
    if result["decision"] == "paused":
        summary += "The user interrupted or paused this task. Do not resume without an explicit user request. "
    if result["next"]:
        item = result["next"]
        summary += f"Unfinished step {item['id']} ({item['status']}). Next: {item['nextAction']}. "
    summary += "Inspect actual receipts before repeating an uncertain action. Stay within existing authorization; preserve failures and continue independent work."
    if name == "SessionStart":
        return {"hookSpecificOutput": {"hookEventName": name, "additionalContext": summary}}
    if result["decision"] == "continue":
        return {"decision": "block", "reason": summary}
    if result["decision"] in {"wait", "limit"}:
        return {"systemMessage": summary + " Task remains unfinished; report missing dependencies or the continuation limit."}
    return {}


def config(script_path):
    command = f"{shlex.quote(sys.executable)} {shlex.quote(str(Path(script_path).resolve()))} hook"
    return {"hooks": {event: [{"hooks": [{"type": "command", "command": command,
        "timeout": 3 if event == "Interrupt" else 15}]}] for event in ("SessionStart", "Stop", "Interrupt")}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("hook")
    sub.add_parser("hooks-config")
    for name in ("init", "record", "update", "check", "pause", "resume"):
        p = sub.add_parser(name)
        p.add_argument("--cwd", default=os.getcwd())
        p.add_argument("--host", default="codex")
        p.add_argument("--session-id", default=os.environ.get("CODEX_THREAD_ID"))
        if name == "init":
            p.add_argument("--plan", required=True)
            p.add_argument("--run-dir", required=True)
        elif name in {"record", "update"}:
            p.add_argument("--step", required=True)
            if name == "record":
                p.add_argument("--source", required=True)
            else:
                p.add_argument("--status", choices=sorted(STATUSES), required=True)
                p.add_argument("--reason", required=True)
                p.add_argument("--next-action", required=True)
                p.add_argument("--evidence")
    args = parser.parse_args()
    try:
        if args.command == "hook":
            raw = sys.stdin.buffer.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise ValueError("hook input exceeds size limit")
            result = hook(json.loads(raw))
        elif args.command == "hooks-config":
            result = config(__file__)
        elif args.command == "init":
            result = initialize(read_json(args.plan), args.run_dir, args.cwd, args.host, args.session_id)
        else:
            path = location(args.cwd, args.host, args.session_id)
            with locked(path):
                state = load(path, args.cwd, args.host, args.session_id)
                if args.command == "record":
                    record(state, args.step, args.source)
                elif args.command == "update":
                    update(state, args.step, args.status, args.reason, args.next_action, args.evidence)
                elif args.command in {"pause", "resume"}:
                    state["control"] = "paused" if args.command == "pause" else "active"
                    if args.command == "resume":
                        state["gate"] = {"continuations": 0, "noProgress": 0, "fingerprint": None}
                result = assess(state)
                save(path, state)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (OSError, ValueError, KeyError, TypeError, StopIteration) as error:
        if args.command == "hook":
            print(json.dumps({"systemMessage": "Verification completion gate unavailable: " + str(error) + ". Do not infer task completion."}))
            return 0
        parser.exit(1, f"task progress: {error}\n")


if __name__ == "__main__":
    sys.exit(main())
