#!/usr/bin/env python3
"""Read-only macOS storage snapshots and comparisons; writes only new reports."""

import argparse
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from datetime import datetime, timezone


def now():
    return datetime.now(timezone.utc).isoformat()


def write_json(path, data):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def disk_sample():
    root = Path("/System/Volumes/Data")
    if not root.is_dir():
        raise RuntimeError("This helper requires the macOS Data volume")
    usage = shutil.disk_usage(root)
    return {
        "sampled_at": now(),
        "path": str(root),
        "total_bytes": usage.total,
        "used_bytes": usage.used,
        "free_bytes": usage.free,
    }


def capture(command, out, name, timeout):
    """Persist complete or partial output, including permission/timeout errors."""
    result = {"command": command, "started_at": now(), "returncode": None}
    stdout_path, stderr_path = out / (name + ".stdout"), out / (name + ".stderr")
    with stdout_path.open("xb") as stdout, stderr_path.open("xb") as stderr:
        try:
            completed = subprocess.run(
                command, stdout=stdout, stderr=stderr, timeout=timeout, check=False
            )
            result["returncode"] = completed.returncode
        except (OSError, subprocess.TimeoutExpired) as error:
            result["error"] = str(error)
    result["finished_at"] = now()
    result["stderr_lines"] = len(stderr_path.read_bytes().splitlines())
    return result


def display_path(path):
    prefix = "/System/Volumes/Data"
    return path[len(prefix):] if path.startswith(prefix + "/") else path


def parse_du(path):
    directories, malformed = {}, 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            blocks, directory = line.split("\t", 1)
            if not directory.startswith("/"):
                raise ValueError("not an absolute path")
            directories[display_path(directory)] = int(blocks) * 1024
        except ValueError:
            malformed += 1
    return directories, malformed


def snapshot(args):
    if sys.platform != "darwin":
        raise RuntimeError("snapshot supports macOS only")
    scan_root = Path(args.scan_root).expanduser().resolve(strict=True) if args.scan_root else None
    if scan_root and not scan_root.is_dir():
        raise ValueError("--scan-root must be a directory")
    out = Path(args.out).expanduser().absolute()
    # Refuse overwrites, including an existing report reached through a symlink.
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    summary = {
        "schema_version": 1,
        "host": platform.node(),
        "started_at": now(),
        "disk_before": disk_sample(),
        "diagnostics": {},
        "scan": None,
    }
    if not args.no_system_details:
        commands = {
            "df": ["/bin/df", "-k", "/System/Volumes/Data", "/"],
            "apfs": ["/usr/sbin/diskutil", "apfs", "list", "-plist"],
            "snapshots": ["/usr/bin/tmutil", "listlocalsnapshots", "/"],
            "swap": ["/usr/sbin/sysctl", "vm.swapusage"],
        }
        for name, command in commands.items():
            summary["diagnostics"][name] = capture(command, out, name, 30)
    directories = {}
    if scan_root:
        print(f"Scanning {scan_root} to depth {args.depth}; raw output: {out}", flush=True)
        result = capture(
            ["/usr/bin/du", "-x", "-k", "-d", str(args.depth), str(scan_root)],
            out, "du", args.timeout_seconds,
        )
        directories, malformed = parse_du(out / "du.stdout")
        result.update({
            "root": str(scan_root),
            "display_root": display_path(str(scan_root)),
            "depth": args.depth,
            "record_count": len(directories),
            "malformed_lines": malformed,
            "complete": (
                result["returncode"] == 0 and result["stderr_lines"] == 0
                and malformed == 0 and display_path(str(scan_root)) in directories
            ),
        })
        summary["scan"] = result
    summary["disk_after"] = disk_sample()
    summary["finished_at"] = now()
    write_json(out / "directories.json", directories)
    write_json(out / "summary.json", summary)
    print(json.dumps({
        "report": str(out), "free_bytes": summary["disk_after"]["free_bytes"],
        "directory_records": len(directories),
        "scan_complete": summary["scan"]["complete"] if summary["scan"] else None,
        "scan_stderr_lines": summary["scan"]["stderr_lines"] if summary["scan"] else 0,
    }, ensure_ascii=False))


def load_report(directory):
    root = Path(directory).expanduser()
    summary = json.loads((root / "summary.json").read_text(encoding="utf-8"))
    if summary.get("schema_version") != 1:
        raise ValueError("Unsupported report format; compare older manual audits separately")
    directories = json.loads((root / "directories.json").read_text(encoding="utf-8"))
    return summary, directories


def compare(args):
    before, old_dirs = load_report(args.before)
    after, new_dirs = load_report(args.after)
    old_disk, new_disk = before["disk_after"], after["disk_after"]
    if before["host"] != after["host"] or old_disk["path"] != new_disk["path"]:
        raise ValueError("Snapshots belong to different hosts or disk paths")
    old_scan, new_scan = before.get("scan"), after.get("scan")
    comparable = bool(old_scan and new_scan and all(
        old_scan[key] == new_scan[key] for key in ("root", "depth")
    ))
    warnings = [
        "Directory allocation is not reclaimable physical space; do not sum parent and child deltas.",
        "Free-space changes include concurrent writes, APFS sharing and audit files.",
    ]
    result = {
        "schema_version": 1,
        "before_sampled_at": old_disk["sampled_at"],
        "after_sampled_at": new_disk["sampled_at"],
        "free_before_bytes": old_disk["free_bytes"],
        "free_after_bytes": new_disk["free_bytes"],
        "net_free_increase_bytes": new_disk["free_bytes"] - old_disk["free_bytes"],
        "directories_comparable": comparable,
        "warnings": warnings,
    }
    if comparable:
        if not old_scan["complete"] or not new_scan["complete"]:
            warnings.append("At least one scan was partial; missing observations do not prove deletion.")
        common = old_dirs.keys() & new_dirs.keys()
        changes = [{
            "path": path, "before_bytes": old_dirs[path], "after_bytes": new_dirs[path],
            "delta_bytes": new_dirs[path] - old_dirs[path],
        } for path in common if new_dirs[path] != old_dirs[path]]
        result["largest_changes"] = sorted(
            changes, key=lambda row: (-abs(row["delta_bytes"]), row["path"])
        )[:args.limit]
        result["new_observations"] = sorted(new_dirs.keys() - old_dirs.keys())[:args.limit]
        result["missing_observations"] = sorted(old_dirs.keys() - new_dirs.keys())[:args.limit]
        result["changed_common_directory_count"] = len(changes)
    else:
        warnings.append("Directory comparisons skipped: scan roots/depths differ or a scan is absent.")
    if args.out:
        write_json(Path(args.out).expanduser(), result)
        print(json.dumps({"report": args.out,
                          "net_free_increase_bytes": result["net_free_increase_bytes"],
                          "directories_comparable": comparable}, ensure_ascii=False))
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    snap = commands.add_parser("snapshot", help="Write a new read-only storage report")
    snap.add_argument("--out", required=True, help="New report directory; never overwritten")
    snap.add_argument("--scan-root", help="Optional single directory to scan recursively")
    snap.add_argument("--depth", type=int, choices=range(13), default=6)
    snap.add_argument("--timeout-seconds", type=int, default=1800)
    snap.add_argument("--no-system-details", action="store_true",
                      help="Skip APFS/swap/snapshot commands for small focused scans")
    snap.set_defaults(run=snapshot)
    diff = commands.add_parser("compare", help="Compare two snapshots without deleting anything")
    diff.add_argument("before")
    diff.add_argument("after")
    diff.add_argument("--out", help="New JSON file; parent must exist")
    diff.add_argument("--limit", type=int, default=30)
    diff.set_defaults(run=compare)
    args = parser.parse_args()
    if getattr(args, "timeout_seconds", 1) <= 0 or getattr(args, "limit", 1) <= 0:
        parser.error("timeout and limit must be positive")
    try:
        args.run(args)
    except (OSError, ValueError, RuntimeError, KeyError) as error:
        print(f"storage_audit: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
