#!/usr/bin/env python3
"""Read-only device inventory and bounded Perfetto config generation. No third-party deps."""
import argparse
import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path


def adb(serial, *args):
    try:
        p = subprocess.run(["adb", "-s", serial, *args], capture_output=True,
                           text=True, timeout=20, check=False)
        return {"ok": p.returncode == 0, "stdout": p.stdout.strip(),
                "stderr": p.stderr.strip(), "returncode": p.returncode}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "error": str(exc)}


def probe(serial, package):
    commands = {
        "state": ("get-state",),
        "model": ("shell", "getprop", "ro.product.model"),
        "android": ("shell", "getprop", "ro.build.version.release"),
        "sdk": ("shell", "getprop", "ro.build.version.sdk"),
        "build": ("shell", "getprop", "ro.build.fingerprint"),
        "package": ("shell", "dumpsys", "package", package),
        "webview": ("shell", "dumpsys", "webviewupdate"),
        "processes": ("shell", "ps", "-A", "-o", "PID,PPID,UID,NAME,ARGS"),
        "unix_sockets": ("shell", "cat", "/proc/net/unix"),
        "display": ("shell", "dumpsys", "display"),
        "thermal": ("shell", "dumpsys", "thermalservice"),
        "battery": ("shell", "dumpsys", "battery"),
    }
    with ThreadPoolExecutor(max_workers=4) as pool:
        pending = {name: pool.submit(adb, serial, *cmd) for name, cmd in commands.items()}
        receipts = {name: task.result() for name, task in pending.items()}
    processes = []
    for line in receipts["processes"].get("stdout", "").splitlines()[1:]:
        parts = line.split(None, 4)
        if len(parts) < 4 or not parts[0].isdigit():
            continue
        name = parts[3]
        if name == package or name.startswith(package + ":"):
            processes.append({"pid": int(parts[0]), "ppid": int(parts[1]),
                              "uid": parts[2], "name": name})
    sockets = sorted(set(re.findall(r"@([^\s]*devtools_remote[^\s]*)",
                                   receipts["unix_sockets"].get("stdout", ""))))
    pids = {p["pid"] for p in processes}
    # Only the standard, exact host-PID suffix proves a candidate automatically.
    owned = [s for s in sockets if re.fullmatch(r"webview_devtools_remote_\d+", s)
             and int(s.rsplit("_", 1)[1]) in pids]
    return {"captured_at_utc": datetime.now(timezone.utc).isoformat(),
            "serial": serial, "package": package, "app_processes": processes,
            "sockets": sockets, "owned_socket_candidates": owned,
            "receipts": receipts,
            "note": "Socket ownership is host PID only; renderer/GPU attribution needs further evidence."}


def config(package, seconds, cmdlines=()):
    if not 1 <= seconds <= 60:
        raise ValueError("seconds must be 1..60")
    if not re.fullmatch(r"[a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)+", package):
        raise ValueError("invalid Android package")
    quote = lambda value: json.dumps(value, ensure_ascii=True)
    text = f'''buffers {{ size_kb: 65536 fill_policy: RING_BUFFER }}
duration_ms: {seconds * 1000}
data_sources {{ config {{ name: "linux.ftrace" ftrace_config {{
  ftrace_events: "sched/sched_switch"
  ftrace_events: "sched/sched_waking"
  ftrace_events: "sched/sched_wakeup"
  ftrace_events: "power/cpu_frequency"
  ftrace_events: "power/cpu_idle"
  atrace_categories: "gfx"
  atrace_categories: "view"
  atrace_categories: "wm"
  atrace_categories: "am"
  atrace_categories: "input"
  atrace_apps: {quote(package)}
}} }} }}
data_sources {{ config {{ name: "linux.process_stats" process_stats_config {{
  scan_all_processes_on_start: true
  proc_stats_poll_ms: 1000
}} }} }}
data_sources {{ config {{ name: "android.surfaceflinger.frametimeline" }} }}
'''
    if cmdlines:
        targets = "\n".join("      target_cmdline: " + quote(c) for c in cmdlines)
        text += f'''data_sources {{ config {{ name: "linux.perf" perf_event_config {{
  timebase {{ frequency: 100 }}
  callstack_sampling {{ scope {{
{targets}
  }} }}
}} }} }}
'''
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("probe", help="Read device/build/socket metadata; does not forward or attach")
    p.add_argument("--serial", required=True)
    p.add_argument("--package", required=True)
    p.add_argument("--out", type=Path, required=True)
    c = sub.add_parser("config", help="Generate config only; record with official record_android_trace")
    c.add_argument("--package", required=True)
    c.add_argument("--seconds", type=int, default=15)
    c.add_argument("--sample-cmdline", action="append", default=[],
                   help="Opt-in 100Hz CPU stacks for each verified process cmdline")
    c.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("out already exists; use a fresh run/file")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    if args.command == "probe":
        if not re.fullmatch(r"[a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)+", args.package):
            parser.error("invalid Android package")
        result = probe(args.serial, args.package)
        args.out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
        print(json.dumps({k: v for k, v in result.items() if k != "receipts"}, ensure_ascii=False))
        if not result["receipts"]["state"].get("ok"):
            raise SystemExit(2)
    else:
        args.out.write_text(config(args.package, args.seconds, args.sample_cmdline))
        print(args.out.resolve())


if __name__ == "__main__":
    main()
