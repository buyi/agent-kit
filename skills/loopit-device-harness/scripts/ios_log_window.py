#!/usr/bin/env python3
"""Bounded, read-only iOS syslog capture; UI ownership stays with iphone-use."""

import argparse
import hashlib
import json
import os
import plistlib
import signal
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

_children = {}


class CaptureError(RuntimeError):
    def __init__(self, code, window):
        self.code = code
        self.window = str(window)
        super().__init__(f"{code}; inspect private capture metadata: {window}")


def timestamp():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def write_private(path, value):
    with path.open("x") as file:
        os.fchmod(file.fileno(), 0o600)
        json.dump(value, file, indent=2)
        file.write("\n")


def update_private(path, value):
    temporary = path.with_suffix(".tmp")
    write_private(temporary, value)
    temporary.replace(path)


def stop_child(child):
    if child.poll() is None:
        os.killpg(child.pid, signal.SIGTERM)
    try:
        child.wait(timeout=3)
    except subprocess.TimeoutExpired:
        os.killpg(child.pid, signal.SIGKILL)
        child.wait(timeout=3)
    _children.pop(child.pid, None)


def app_process(app_path, process):
    if app_path:
        with (Path(app_path) / "Info.plist").open("rb") as file:
            executable = plistlib.load(file).get("CFBundleExecutable")
        if not isinstance(executable, str) or not executable.strip() or any(c in executable for c in "/\x00\n\r|"):
            raise ValueError("App Info.plist must contain one valid CFBundleExecutable")
        if process and process != executable:
            raise ValueError("--process differs from the app's CFBundleExecutable")
        return executable
    return process


def stream_preflight(udid, directory, binary, timeout):
    """Prove transport independently of whether the target app has emitted yet."""
    output_path = directory / "preflight.syslog.txt"
    error_path = directory / "preflight.stderr.txt"
    args = [binary, "--udid", udid, "--no-colors", "--exit"]
    began = timestamp()
    with output_path.open("x") as output, error_path.open("x") as error:
        os.fchmod(output.fileno(), 0o600)
        os.fchmod(error.fileno(), 0o600)
        child = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=output, stderr=error, start_new_session=True)
    code = None
    try:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if child.poll() is not None:
                code = "syslog_preflight_exited"
                break
            # A process or a 'connected' banner alone is not a native log line.
            with output_path.open("rb") as output:
                sample = output.read(65536)
            if b"\n" in sample and b"]" in sample and b"<" in sample:
                break
            waiting = error_path.read_text(errors="replace").lower()
            if "waiting for device" in waiting or "not found" in waiting:
                code = "device_access_unavailable"
                break
            time.sleep(0.05)
        else:
            code = "syslog_preflight_no_data"
    finally:
        stop_child(child)
    return {"status": "blocked" if code else "ready", "errorCode": code,
            "startedAt": began, "finishedAt": timestamp(), "bytes": output_path.stat().st_size,
            "artifactPath": str(output_path), "stderrPath": str(error_path), "command": args}


def start(udid, directory, process=None, binary="idevicesyslog", app_path=None, readiness_timeout=5):
    if not udid or not directory:
        raise ValueError("UDID and output directory are required")
    if not 0 < readiness_timeout <= 30:
        raise ValueError("readiness timeout must be greater than 0 and at most 30 seconds")
    process = app_process(app_path, process)
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False, mode=0o700)
    log_path = directory / "syslog.txt"
    error_path = directory / "syslog.stderr.txt"
    args = [binary, "--udid", udid, "--no-colors", "--exit"]
    if process:
        args.extend(["--process", process])
    meta = directory / "window.json"
    record = {"schema": "loopit-ios-log-window/1", "udid": udid, "process": process,
              "processSource": "CFBundleExecutable" if app_path else "explicit" if process else "unfiltered",
              "appPath": str(app_path) if app_path else None, "status": "starting", "requestedAt": timestamp(),
              "command": args, "artifactPath": str(log_path), "stderrPath": str(error_path)}
    write_private(meta, record)
    child = None
    try:
        preflight = stream_preflight(udid, directory, binary, readiness_timeout)
        record["preflight"] = preflight
        if preflight["status"] != "ready":
            raise CaptureError(preflight["errorCode"], meta)
        with log_path.open("x") as output, error_path.open("x") as error:
            os.fchmod(output.fileno(), 0o600)
            os.fchmod(error.fileno(), 0o600)
            child = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=output, stderr=error, start_new_session=True)
            _children[child.pid] = child
        record.update({"pid": child.pid, "startedAt": timestamp()})
        time.sleep(0.2)
        if child.poll() is not None:
            raise CaptureError("syslog_capture_exited", meta)
        if "waiting for device" in error_path.read_text(errors="replace").lower():
            raise CaptureError("device_access_unavailable", meta)
        record.update({"status": "ready", "readyAt": timestamp()})
        update_private(meta, record)
        return {"status": "ready", "window": str(meta), "startedAt": record["startedAt"],
                "readyAt": record["readyAt"], "pid": child.pid, "process": process,
                "preflightBytes": preflight["bytes"]}
    except Exception as error:
        if child is not None:
            stop_child(child)
        record.update({"status": "blocked", "finishedAt": timestamp(),
                       "errorCode": error.code if isinstance(error, CaptureError) else "syslog_start_failed",
                       "hint": "Check device connection and host USB access. Enumeration/UI availability does not prove syslog access. Use this same entry point with platform-approved host execution; do not change device trust/security or auto-elevate."})
        update_private(meta, record)
        if isinstance(error, CaptureError):
            raise
        raise CaptureError(record["errorCode"], meta) from error


def collect(meta_path):
    meta_path = Path(meta_path)
    record = json.loads(meta_path.read_text())
    if record.get("schema") != "loopit-ios-log-window/1" or record.get("finishedAt"):
        raise ValueError("window is invalid or already collected")
    pid = record["pid"]
    command = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True, check=False).stdout.strip()
    expected = record["command"]
    if not command or expected[0] not in command or record["udid"] not in command:
        raise RuntimeError("capture process identity is uncertain; inspect before recovery")
    os.killpg(pid, signal.SIGTERM)
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        child = _children.get(pid)
        if child is not None and child.poll() is not None:
            _children.pop(pid, None)
            break
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            break
        time.sleep(0.05)
    else:
        raise RuntimeError("capture process did not stop; inspect before retrying")
    data = Path(record["artifactPath"]).read_bytes()
    waiting = "waiting for device" in Path(record["stderrPath"]).read_text(errors="replace").lower()
    status = "insufficient" if not data or waiting else "collected"
    record.update({"status": status, "finishedAt": timestamp(), "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)})
    if status == "insufficient":
        record["errorCode"] = "device_access_unavailable" if waiting else "no_matching_app_logs"
    update_private(meta_path, record)
    return {"status": status, "errorCode": record.get("errorCode"), "window": str(meta_path), "artifactPath": record["artifactPath"],
            "startedAt": record["startedAt"], "finishedAt": record["finishedAt"],
            "sha256": record["sha256"], "bytes": record["bytes"]}


def main():
    parser = argparse.ArgumentParser()
    command = parser.add_subparsers(dest="command", required=True)
    open_parser = command.add_parser("start")
    open_parser.add_argument("--udid", required=True)
    open_parser.add_argument("--out-dir", required=True)
    open_parser.add_argument("--process")
    open_parser.add_argument("--app-path", help="Built .app directory; resolve CFBundleExecutable instead of guessing a project name")
    open_parser.add_argument("--binary", default="idevicesyslog")
    open_parser.add_argument("--readiness-timeout", type=float, default=5)
    close_parser = command.add_parser("collect")
    close_parser.add_argument("window")
    args = parser.parse_args()
    try:
        result = start(args.udid, args.out_dir, args.process, args.binary, args.app_path, args.readiness_timeout) if args.command == "start" else collect(args.window)
    except CaptureError as error:
        print(json.dumps({"status": "blocked", "errorCode": error.code, "window": error.window}))
        raise SystemExit(2)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
