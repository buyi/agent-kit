#!/usr/bin/env python3
"""Read the frozen Claude-to-Codex catalog without executing source commands."""
from __future__ import annotations
import argparse
import hashlib
import json
import sys
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / 'references/catalog.json'


def records():
    return json.loads(CATALOG.read_text())['entries']


def matches(row, query):
    return query.casefold() in ' '.join(str(row.get(k, '')) for k in ('original', 'target_name', 'source', 'source_name', 'path')).casefold()


def check(row, cwd=None):
    errors = []
    source = Path(row['path'])
    if not source.is_file():
        errors.append('SOURCE_MISSING: original source is unavailable; re-sync after locating it')
    elif hashlib.sha256(source.read_bytes()).hexdigest() != row['sha256']:
        errors.append('SOURCE_CHANGED: re-sync before mixing the snapshot with changed supporting files')
    if row.get('repository') and cwd:
        try:
            Path(cwd).resolve().relative_to(Path(row['repository']).resolve())
        except ValueError:
            def common(directory):
                result = subprocess.run(['git', '-C', str(directory), 'rev-parse', '--path-format=absolute', '--git-common-dir'], capture_output=True, text=True, timeout=5)
                return str(Path(result.stdout.strip()).resolve()) if result.returncode == 0 else None
            try:
                expected, observed = common(row['repository']), common(cwd)
            except (OSError, subprocess.TimeoutExpired):
                expected, observed = None, None
            if expected is None or expected != observed:
                errors.append('PROJECT_SCOPE: switch to the recorded repository or its verified Git worktree')
    if row['status'] == 'unsupported':
        errors.extend(row.get('blockers', []))
    snapshot = row.get('snapshot')
    if snapshot and (not Path(snapshot).is_file() or hashlib.sha256(Path(snapshot).read_bytes()).hexdigest() != row['sha256']):
        errors.append('SNAPSHOT_CHANGED: installed source snapshot does not match its recorded hash')
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['list', 'check', 'show'])
    parser.add_argument('query', nargs='?', default='')
    parser.add_argument('--cwd')
    args = parser.parse_args()
    rows = records()
    selected = [r for r in rows if args.query == r.get('target_name') or args.query == r.get('original')]
    if not selected:
        selected = [r for r in rows if matches(r, args.query)]
    if args.action == 'list':
        print(json.dumps([{k: r.get(k) for k in ('original', 'target_name', 'target_path', 'status', 'dependencies', 'blockers', 'repository')} for r in selected], ensure_ascii=False, indent=2))
        return
    if len(selected) != 1:
        raise SystemExit(f'Expected exactly one entry, found {len(selected)}. Use the exact target_name or original name.')
    row = selected[0]
    errors = check(row, args.cwd)
    print(json.dumps({'entry': row, 'validation': 'failed' if errors else 'ok', 'errors': errors}, ensure_ascii=False, indent=2))
    if errors:
        raise SystemExit(2)
    if args.action == 'show':
        print('\n--- SOURCE SNAPSHOT ---\n')
        print(Path(row.get('snapshot') or row['path']).read_text())


if __name__ == '__main__':
    main()
