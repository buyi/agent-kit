#!/usr/bin/env python3
"""Cooperative whole-case reservation shared by Loopit device controllers."""

import argparse
import hashlib
import json
import os
import secrets
import tempfile
from datetime import datetime, timezone
from pathlib import Path


def timestamp():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def paths(platform, device_id, root=None):
    if platform not in ("android", "ios") or not device_id or "/" in device_id or "\\" in device_id:
        raise ValueError("explicit platform and device ID are required")
    key = f"{platform}:{device_id}"
    digest = hashlib.sha256(key.encode()).hexdigest()
    temp = Path(root or tempfile.gettempdir())
    user = os.getuid() if hasattr(os, "getuid") else "user"
    return temp / f"mobile-ui-session-reservations-v1-{user}" / digest, temp / f"mobile-ui-operation-locks-{user}" / digest


def owner(directory):
    return json.loads((directory / "owner.json").read_text())


def bind(platform, device_id, run_id, root=None):
    if not run_id:
        raise ValueError("run ID is required")
    directory, operation_directory = paths(platform, device_id, root)
    directory.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    directory.mkdir(mode=0o700)
    try:
        if operation_directory.exists():
            raise RuntimeError("device has an in-flight or abandoned operation lease")
        token = secrets.token_hex(24)
        record = {"platform": platform, "deviceId": device_id, "runId": run_id, "token": token, "boundAt": timestamp()}
        with (directory / "owner.json").open("x") as file:
            os.fchmod(file.fileno(), 0o600)
            json.dump(record, file)
            file.write("\n")
        return record
    except BaseException:
        if (directory / "owner.json").exists():
            (directory / "owner.json").unlink()
        directory.rmdir()
        raise


def release(platform, device_id, token, root=None):
    directory, operation_directory = paths(platform, device_id, root)
    record = owner(directory)
    if not token or not secrets.compare_digest(record["token"], token):
        raise ValueError("reservation token mismatch")
    if operation_directory.exists():
        raise RuntimeError("device operation is still in flight or needs recovery")
    (directory / "owner.json").unlink()
    directory.rmdir()
    return {"released": True, "runId": record["runId"], "at": timestamp()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("bind", "inspect", "check", "unbind", "recover"))
    parser.add_argument("--platform", choices=("android", "ios"), required=True)
    parser.add_argument("--device-id", required=True)
    parser.add_argument("--run-id")
    parser.add_argument("--token")
    parser.add_argument("--root", help="Test-only override; production callers share the OS temp root")
    parser.add_argument("--confirmed-idle", action="store_true", help="Required for manual recovery after an interrupted run")
    args = parser.parse_args()
    directory, _ = paths(args.platform, args.device_id, args.root)
    if args.command == "bind":
        result = bind(args.platform, args.device_id, args.run_id, args.root)
    elif args.command == "inspect":
        result = {key: value for key, value in owner(directory).items() if key != "token"} if directory.exists() else {"reserved": False}
    elif args.command == "check":
        record = owner(directory)
        if not args.token or not secrets.compare_digest(record["token"], args.token):
            raise ValueError("reservation token mismatch")
        result = {"reserved": True, "runId": record["runId"]}
    elif args.command == "recover":
        if not args.confirmed_idle:
            raise ValueError("manual recovery requires --confirmed-idle")
        result = release(args.platform, args.device_id, args.token, args.root)
    else:
        result = release(args.platform, args.device_id, args.token, args.root)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
