#!/usr/bin/env python3
"""Keep ADB CDP port-forward alive for Loopit Android WebView across app restarts & USB reconnects."""
import argparse
import subprocess
import time


def run_adb(serial: str | None, *args: str) -> subprocess.CompletedProcess[str]:
    cmd = ['adb']
    if serial:
        cmd += ['-s', serial]
    cmd += list(args)
    return subprocess.run(cmd, capture_output=True, text=True)


def detect_serial(explicit: str | None) -> str | None:
    if explicit:
        r = run_adb(explicit, 'get-state')
        return explicit if r.returncode == 0 and 'device' in r.stdout else None
    r = run_adb(None, 'devices')
    if r.returncode != 0:
        return None
    for line in r.stdout.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[1] == 'device':
            return parts[0]
    return None


def main() -> None:
    ap = argparse.ArgumentParser(description='Keep ADB CDP forward alive for Android WebView.')
    ap.add_argument('--serial', default=None, help='ADB device serial (default: first online device)')
    ap.add_argument('--pkg', default='com.seedleap.loopitapp.test', help='Target Android package')
    ap.add_argument('--port', type=int, default=9223, help='Localhost TCP port (default: 9223)')
    ap.add_argument('--interval', type=float, default=2.0, help='Poll interval in seconds')
    args = ap.parse_args()

    last_socket = None
    last_state = None
    while True:
        serial = detect_serial(args.serial)
        if not serial:
            if last_state != 'offline':
                print(f'[cdp-keeper] {time.strftime("%H:%M:%S")} device offline, waiting...', flush=True)
                last_state = 'offline'
                last_socket = None
            time.sleep(args.interval)
            continue

        pid_res = run_adb(serial, 'shell', f'pidof {args.pkg}')
        pids = pid_res.stdout.strip().split()
        if not pids:
            if last_state != 'no-app':
                print(f'[cdp-keeper] {time.strftime("%H:%M:%S")} app not running, waiting for restart...', flush=True)
                last_state = 'no-app'
                last_socket = None
            time.sleep(args.interval)
            continue

        pid = pids[0]
        sock = f'webview_devtools_remote_{pid}'
        unix_res = run_adb(serial, 'shell', 'cat /proc/net/unix')
        if f'@{sock}' not in unix_res.stdout:
            if last_state != f'no-sock:{pid}':
                print(f'[cdp-keeper] {time.strftime("%H:%M:%S")} pid={pid} has no @{sock} socket yet...', flush=True)
                last_state = f'no-sock:{pid}'
            time.sleep(args.interval)
            continue

        fwd_list = run_adb(serial, 'forward', '--list').stdout
        expected = f'tcp:{args.port} localabstract:{sock}'
        if sock != last_socket or expected not in fwd_list:
            run_adb(serial, 'forward', '--remove', f'tcp:{args.port}')
            res = run_adb(serial, 'forward', f'tcp:{args.port}', f'localabstract:{sock}')
            if res.returncode == 0:
                print(f'[cdp-keeper] {time.strftime("%H:%M:%S")} forwarded 127.0.0.1:{args.port} -> {sock} ({serial})', flush=True)
                last_socket = sock
                last_state = 'ok'
            else:
                print(f'[cdp-keeper] {time.strftime("%H:%M:%S")} forward error: {res.stderr.strip()}', flush=True)
        time.sleep(args.interval)


if __name__ == '__main__':
    main()
