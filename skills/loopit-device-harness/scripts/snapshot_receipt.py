#!/usr/bin/env python3
"""Persist private UI receipts and inspect explicit pages without driving a device."""

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path


def unwrap(value):
    """Accept runtime snapshots, agent-device results and saved MCP envelopes."""
    for _ in range(12):
        if not isinstance(value, dict):
            break
        if isinstance(value.get('nodes'), list):
            return value
        if value.get('isError') is True or value.get('success') is False:
            raise ValueError('provider reported an error; inspect the private receipt')
        if isinstance(value.get('content'), list):
            texts = [v.get('text') for v in value['content'] if v.get('type') == 'text']
            parsed = []
            for text in texts:
                try:
                    parsed.append(json.loads(text))
                except (TypeError, ValueError):
                    pass
            if len(parsed) != 1:
                raise ValueError('expected one unambiguous JSON text result')
            value = parsed[0]
            continue
        for key in ('snapshot', 'result', 'data'):
            if isinstance(value.get(key), dict):
                value = value[key]
                break
        else:
            break
    raise ValueError('receipt does not contain a semantic snapshot; no absence claim is valid')


def node_view(node):
    secret = node.get('password') is True or node.get('states', {}).get('password') is True
    view = {}
    for target, sources in {
        'ref': ('ref',), 'parentRef': ('parent_ref', 'parentIndex'),
        'role': ('role', 'type'), 'name': ('name', 'label'),
        'value': ('value',), 'testId': ('test_id', 'identifier'),
        'bounds': ('bounds', 'rect'), 'actions': ('actions',),
        'states': ('states',), 'hittable': ('hittable',),
        'visibleToUser': ('visibleToUser',), 'bundleId': ('bundleId',),
        'depth': ('depth',),
    }.items():
        for source in sources:
            if source in node:
                view[target] = '[redacted]' if secret and target in ('name', 'value') else node[source]
                break
    attrs = node.get('attributes', {})
    if 'interaction_blocked' in attrs:
        view['interactionBlocked'] = attrs['interaction_blocked']
    return view


def summarize(document, path, digest, offset=0, limit=40, query=None):
    if offset < 0 or limit < 1:
        raise ValueError('offset must be nonnegative and limit must be positive')
    snapshot = unwrap(document)
    raw_nodes = snapshot['nodes']
    if not all(isinstance(n, dict) for n in raw_nodes):
        raise ValueError('snapshot contains invalid nodes')
    nodes = [node_view(n) for n in raw_nodes]
    indexed = list(enumerate(nodes))
    # Do not infer modal ownership or visibility from array order or geometry.
    if query is not None:
        needle = query.casefold()
        indexed = [(i, n) for i, n in indexed if any(
            needle in str(n.get(k, '')).casefold() for k in ('name', 'value', 'testId', 'ref'))]
    page = indexed[offset:offset + limit]
    quality = snapshot.get('snapshotQuality')
    warnings = list(snapshot.get('warnings', []))
    omitted = len(indexed) - len(page)
    if omitted:
        warnings.append('This page omits nodes. Missing from this page does not mean absent from the UI.')
    if snapshot.get('truncated') is not False:
        warnings.append('Provider tree is truncated or completeness is unknown; UI absence is unproven.')
    warnings.append('Array order and on-screen bounds do not establish the frontmost surface; compare screenshot and foreground evidence.')
    context = []
    by_ref = {n.get('ref'): (i, n) for i, n in enumerate(nodes) if n.get('ref') is not None}
    shown = {i for i, _ in page}
    seen = set()
    for _, node in page:
        parent = node.get('parentRef')
        while parent is not None:
            item = (parent, nodes[parent]) if isinstance(parent, int) and 0 <= parent < len(nodes) else by_ref.get(parent)
            if item is None or item[0] in seen:
                break
            i, ancestor = item
            seen.add(i)
            if i not in shown:
                context.append({'sourceIndex': i, **ancestor})
            parent = ancestor.get('parentRef')
    return {
        'schema': 'loopit-snapshot-summary/1', 'receiptPath': str(path), 'receiptSha256': digest,
        'sessionId': snapshot.get('session_id'), 'revision': snapshot.get('revision'),
        'refsGeneration': snapshot.get('refsGeneration'), 'capturedAt': snapshot.get('captured_at'),
        'app': snapshot.get('app', snapshot.get('appBundleId')),
        'platform': snapshot.get('platform'), 'deviceId': snapshot.get('serial', snapshot.get('udid')),
        'identityNote': 'Missing identity must be checked against the owning runtime ledger; requested identity is not observed identity.',
        'screenshotPath': snapshot.get('screenshot_path', snapshot.get('screenshotPath')),
        'providerTruncated': snapshot.get('truncated'), 'providerQuality': quality,
        'sourceNodeCount': len(nodes), 'matchedNodeCount': len(indexed),
        'displayedNodeCount': len(page), 'omittedMatchedNodeCount': omitted,
        'query': query, 'offset': offset, 'limit': limit,
        'nextOffset': offset + len(page) if offset + len(page) < len(indexed) else None,
        'nodes': [{'sourceIndex': i, **n} for i, n in page],
        'ancestorContext': context[:12], 'ancestorContextCount': len(context),
        'omittedAncestorCount': max(0, len(context) - 12), 'warnings': warnings,
    }


def record(raw, output):
    # Validate before creating a receipt, never overwrite an earlier attempt.
    json.loads(raw)
    with os.fdopen(os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as stream:
        stream.write(raw)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', help='JSON receipt path, or - for stdin')
    parser.add_argument('--save', help='Save the complete input to a new private receipt before summarizing')
    parser.add_argument('--offset', type=int, default=0)
    parser.add_argument('--limit', type=int, default=40)
    parser.add_argument('--query', help='Case-insensitive literal match in node label/value/id/ref; includes ancestor context')
    args = parser.parse_args()
    try:
        if args.input == '-' and not args.save:
            raise ValueError('stdin requires --save so the summary has a durable receipt')
        raw = sys.stdin.buffer.read() if args.input == '-' else Path(args.input).read_bytes()
        if args.save:
            record(raw, args.save)
        path = Path(args.save or args.input).resolve()
        summary = summarize(json.loads(raw), path, hashlib.sha256(raw).hexdigest(), args.offset, args.limit, args.query)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    except (ValueError, OSError, TypeError) as error:
        # Do not print malformed payloads or provider error bodies, which may contain secrets.
        print(json.dumps({'status': 'error', 'errorType': type(error).__name__,
                          'message': 'Receipt could not be summarized. Inspect the private input and CLI arguments.'}))
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
