import test from 'node:test';
import assert from 'node:assert/strict';
import { distribution, summarizeProfile } from '../scripts/summary.mjs';

test('percentiles use raw observations and missing is null', () => {
  assert.equal(distribution([]).p95_ms, null);
  const d = distribution([8, 16, 17, 100, NaN]);
  assert.equal(d.sample_count, 4);
  assert.equal(d.p50_ms, 16);
  assert.equal(d.p95_ms, 100);
});
test('sample counts distinguish leaf self from ancestor inclusive, without claiming call durations', () => {
  const frame = functionName => ({ functionName, url: 'test.js', lineNumber: 0, columnNumber: 1 });
  const p = summarizeProfile({ startTime: 0, endTime: 12000, nodes: [
    { id: 1, callFrame: frame('(root)'), children: [2] },
    { id: 2, callFrame: frame('update'), children: [3] },
    { id: 3, callFrame: frame('draw') },
  ], samples: [2, 3, 3], timeDeltas: [1000, 10000, 1000] });
  const update = p.hotspots.find(x => x.function === 'update');
  assert.equal(update.self_samples, 1);
  assert.equal(update.inclusive_samples, 3);
  assert.equal(update.line_1based, 1);
  assert.equal(p.hotspots.find(x => x.function === 'draw').self_samples, 2);
  assert.equal(p.profile_window_ms, 12);
  assert.equal(p.sample_gap_ms.max_ms, 10);
});
test('malformed profiles fail rather than creating plausible hotspots', () => {
  assert.throws(() => summarizeProfile({ nodes: [], samples: [1], timeDeltas: [] }));
  assert.throws(() => summarizeProfile({ nodes: [], samples: [1], timeDeltas: [1000] }));
});
