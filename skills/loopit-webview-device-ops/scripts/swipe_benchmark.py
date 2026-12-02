#!/usr/bin/env python3
"""Repeatable automated multi-swipe WebView benchmark on Loopit Android live feed."""
import argparse
import json
import re
import statistics
import subprocess
import threading
import time
from pathlib import Path

DEFAULT_DEEP_LINK = (
    'leaprn://feed/tag_feed?feedSourceKind=live'
    '&feedId=01a1f1bf-b64d-7f83-a009-c34e6beaa650'
    '&initialIndex=0&entry_page=%2Fmultiplayer&home_multiplayer_new=true'
)


def detect_serial(explicit: str | None) -> str:
    if explicit:
        return explicit
    res = subprocess.run(['adb', 'devices'], capture_output=True, text=True)
    for line in res.stdout.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[1] == 'device':
            return parts[0]
    raise RuntimeError('No online Android device found via adb devices')


def adb(serial: str, *args: str, check: bool = False) -> str:
    res = subprocess.run(['adb', '-s', serial, *args], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(res.stderr or res.stdout)
    return res.stdout.strip()


def ensure_app_warm(serial: str, pkg: str) -> None:
    adb(serial, 'shell', 'setprop', 'log.tag.LoopitNativePerf', 'DEBUG')
    adb(serial, 'logcat', '-G', '16M')
    adb(serial, 'shell', 'input', 'keyevent', 'KEYCODE_WAKEUP')
    pid = adb(serial, 'shell', f'pidof {pkg}')
    if not pid:
        print('[swipe-bench] app not running; booting leaprn://home first...', flush=True)
        adb(serial, 'logcat', '-c')
        adb(serial, 'shell', f"am start -W -a android.intent.action.VIEW -d 'leaprn://home' {pkg}")
        t0 = time.time()
        while time.time() - t0 < 85.0:
            probe = adb(serial, 'logcat', '-d', '-s', 'LoopitNativePerf:I')
            if '"ev":"set_feed_data"' in probe:
                print(f'[swipe-bench] app warm in {time.time() - t0:.1f}s', flush=True)
                time.sleep(3.0)
                return
            time.sleep(1.0)
        raise RuntimeError('App failed to warm up within 85s')
    adb(serial, 'shell', f"am start -W -a android.intent.action.VIEW -d 'leaprn://home' {pkg}")
    time.sleep(2.5)


def run_benchmark(
    serial: str,
    pkg: str,
    deep_link: str,
    out_logcat: Path,
    swipes: int,
    pause_s: float,
    min_items: int,
    swipe_coords: tuple[int, int, int, int, int],
) -> None:
    ensure_app_warm(serial, pkg)
    adb(serial, 'logcat', '-c')
    time.sleep(0.3)

    out_logcat.parent.mkdir(parents=True, exist_ok=True)
    feed_ready_evt = threading.Event()
    lines_buf: list[str] = []

    log_proc = subprocess.Popen(
        [
            'adb', '-s', serial, 'logcat', '-v', 'time', '-s',
            'LoopitNativePerf:I', 'newnativefeed:D', 'VendorResourceCache:I',
            'LoopitVendorCache:I', 'ReleaseV1Cache:I', 'ReactNativeJS:I',
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        bufsize=1,
    )

    def reader() -> None:
        assert log_proc.stdout is not None
        for line in log_proc.stdout:
            lines_buf.append(line)
            if '"ev":"set_feed_data"' in line:
                m = re.search(r'"itemCount":(\d+)', line)
                if m and int(m.group(1)) >= min_items:
                    feed_ready_evt.set()

    t_reader = threading.Thread(target=reader, daemon=True)
    t_reader.start()

    try:
        start_out = adb(serial, 'shell', f"am start -W -a android.intent.action.VIEW -d '{deep_link}' {pkg}")
        print(f'[swipe-bench] am start:\n{start_out}', flush=True)
        t0 = time.time()
        if not feed_ready_evt.wait(timeout=65.0):
            out_logcat.write_text(''.join(lines_buf), encoding='utf-8')
            raise RuntimeError(f'set_feed_data (itemCount>={min_items}) not observed within 65s')
        print(f'[swipe-bench] target set_feed_data observed in {time.time() - t0:.1f}s', flush=True)
        time.sleep(3.5)

        x1, y1, x2, y2, dur = swipe_coords
        for i in range(1, swipes + 1):
            adb(serial, 'shell', 'input', 'swipe', str(x1), str(y1), str(x2), str(y2), str(dur))
            print(f'[swipe-bench] swipe {i:2d}/{swipes}', flush=True)
            time.sleep(pause_s)
        time.sleep(4.0)
    finally:
        log_proc.terminate()
        try:
            log_proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            log_proc.kill()
        t_reader.join(timeout=2)

    out_logcat.write_text(''.join(lines_buf), encoding='utf-8')
    print(f'[swipe-bench] saved {len(lines_buf)} lines -> {out_logcat}', flush=True)


def summarize(logcat_path: Path) -> dict:
    txt = logcat_path.read_text(errors='replace')
    evs, errs = [], []
    for line in txt.splitlines():
        if 'LoopitNativePerf' in line:
            m = re.search(r'(\{.*\})', line)
            if m:
                try:
                    evs.append(json.loads(m.group(1)))
                except Exception:
                    pass
        if any(k in line for k in ('[!!!!]', 'TRANSITION DENIED', 'ACTIVATE STUCK', 'LOAD STUCK', 'renderProcessGone', 'addView failed')):
            errs.append(line[-180:])

    recycles = [e for e in evs if e.get('ev') in ('recycle_and_load', 'clear_and_load')]
    by_tok: dict[str, list[dict]] = {}
    for e in evs:
        tok = e.get('token')
        if tok:
            by_tok.setdefault(tok, []).append(e)

    rec_to_q, exec_to_nav, nav_to_commit, pstart_to_pfinish, pfinish_to_vis, load_to_fcp = [], [], [], [], [], []
    hit_500ms = 0
    for lst in by_tok.values():
        m = {e['ev']: e for e in lst}
        if 'load_game_queued' in m:
            q = m['load_game_queued']
            prev_r = [
                r for r in recycles
                if r.get('wvId') == q.get('wvId') and r.get('gameId') == q.get('gameId')
                and 0 <= q['monoMs'] - r['monoMs'] <= 500
            ]
            if prev_r:
                rec_to_q.append(q['monoMs'] - prev_r[-1]['monoMs'])
        if 'load_game_exec' in m and 'navigation_started' in m:
            d = m['navigation_started']['monoMs'] - m['load_game_exec']['monoMs']
            exec_to_nav.append(d)
            if d >= 450:
                hit_500ms += 1
        if 'navigation_started' in m and 'navigation_committed' in m:
            nav_to_commit.append(m['navigation_committed']['monoMs'] - m['navigation_started']['monoMs'])
        if 'on_page_started' in m and 'on_page_finished' in m:
            pstart_to_pfinish.append(m['on_page_finished']['monoMs'] - m['on_page_started']['monoMs'])
        if 'on_page_finished' in m and 'cell_visual_ready' in m:
            pfinish_to_vis.append(m['cell_visual_ready']['monoMs'] - m['on_page_finished']['monoMs'])
        if 'on_first_contentful_paint' in m:
            v = m['on_first_contentful_paint'].get('loadToFcpMs')
            if isinstance(v, (int, float)) and v >= 0:
                load_to_fcp.append(v)

    vis = [e for e in evs if e.get('ev') == 'native_timing_emit' and e.get('visibility') == 'visible']
    user_to_reload = [e['milestones']['reload'] for e in vis if isinstance((e.get('milestones') or {}).get('reload'), (int, float))]
    user_to_pstart = [e['milestones']['pageStart'] for e in vis if isinstance((e.get('milestones') or {}).get('pageStart'), (int, float))]
    user_to_sdk = [e['milestones']['sdkInit'] for e in vis if isinstance((e.get('milestones') or {}).get('sdkInit'), (int, float))]
    settled_pages = sorted(set(int(m) for m in re.findall(r'\[paging\] scrollIdle \d+→(\d+)', txt)))
    chase_swipes = len(re.findall(r'\[paging\] ACTIVATE pos=\d+ caller=scrollIdle cellState=(?:INIT|null)', txt))
    ready_swipes = len(re.findall(r'\[paging\] ACTIVATE pos=\d+ caller=scrollIdle cellState=READY', txt))

    def agg(arr: list[float]) -> dict:
        if not arr:
            return {'n': 0, 'p50': None, 'p90': None, 'max': None}
        s = sorted(arr)
        return {
            'n': len(s),
            'p50': round(statistics.median(s), 1),
            'p90': round(s[int(0.9 * (len(s) - 1))], 1),
            'max': round(max(s), 1),
        }

    return {
        'settled_pages': len(settled_pages),
        'max_pos': max(settled_pages) if settled_pages else 0,
        'ready_swipes': ready_swipes,
        'chase_swipes': chase_swipes,
        'total_loads': len(exec_to_nav),
        'hit_500ms_count': hit_500ms,
        'error_count': len(errs),
        'errors': errs[:10],
        'recycle_to_queued_ms': agg(rec_to_q),
        'load_exec_to_nav_started_ms': agg(exec_to_nav),
        'nav_started_to_committed_ms': agg(nav_to_commit),
        'page_start_to_finish_ms': agg(pstart_to_pfinish),
        'page_finish_to_visual_ready_ms': agg(pfinish_to_vis),
        'load_to_fcp_ms': agg(load_to_fcp),
        'user_to_reload_ms': agg(user_to_reload),
        'user_to_page_start_ms': agg(user_to_pstart),
        'user_to_sdk_init_ms': agg(user_to_sdk),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description='Repeatable Loopit Android WebView multi-swipe benchmark.')
    ap.add_argument('--out', required=True, help='Output logcat file path')
    ap.add_argument('--serial', default=None, help='ADB device serial (default: first online device)')
    ap.add_argument('--pkg', default='com.seedleap.loopitapp.test', help='Target Android package')
    ap.add_argument('--url', default=DEFAULT_DEEP_LINK, help='Target feed deep link')
    ap.add_argument('--swipes', type=int, default=15, help='Number of upward swipes')
    ap.add_argument('--pause', type=float, default=1.8, help='Pause between swipes in seconds')
    ap.add_argument('--min-items', type=int, default=15, help='Min itemCount to identify target set_feed_data')
    ap.add_argument('--swipe-coords', default='680,1950,680,950,180', help='x1,y1,x2,y2,durationMs')
    ap.add_argument('--summarize-only', action='store_true', help='Only summarize existing --out logcat')
    args = ap.parse_args()

    out_path = Path(args.out)
    if not args.summarize_only:
        coords = tuple(int(v) for v in args.swipe_coords.split(','))
        if len(coords) != 5:
            raise SystemExit('--swipe-coords must have 5 comma-separated ints: x1,y1,x2,y2,durMs')
        serial = detect_serial(args.serial)
        run_benchmark(serial, args.pkg, args.url, out_path, args.swipes, args.pause, args.min_items, coords)
    print(json.dumps(summarize(out_path), indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
