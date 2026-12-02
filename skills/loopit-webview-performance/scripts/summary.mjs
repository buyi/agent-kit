// Units: CDP CPU profile times are microseconds; web intervals are milliseconds.
export function distribution(values) {
  const sorted = values.filter(x => Number.isFinite(x) && x >= 0).sort((a, b) => a - b);
  const q = p => sorted.length ? sorted[Math.max(0, Math.ceil(p * sorted.length) - 1)] : null;
  return { sample_count: sorted.length, p50_ms: q(.5), p95_ms: q(.95), p99_ms: q(.99),
    max_ms: sorted.at(-1) ?? null };
}

export function summarizeFrames(frames) {
  return { ...distribution(frames.intervals), window_ms: frames.end - frames.start,
    clock: 'document performance.now', meaning: 'rAF callback interval; not presented FPS',
    quantile_method: 'nearest-rank' };
}

export function summarizeProfile(profile) {
  const nodes = new Map(profile.nodes.map(n => [n.id, n]));
  const parents = new Map();
  for (const n of nodes.values()) for (const child of n.children || []) parents.set(child, n.id);
  const self = new Map(), inclusive = new Map();
  const samples = profile.samples || [], deltas = profile.timeDeltas || [];
  if (samples.length !== deltas.length) throw new Error('CPU sample/timeDelta counts differ');
  // A timeDelta is the interval BEFORE its sample, not time spent IN that sample.
  // Preserve counts instead of manufacturing per-method call durations from those gaps.
  for (const id of samples) {
    if (!nodes.has(id)) throw new Error('CPU sample references missing node');
    self.set(id, (self.get(id) || 0) + 1);
    const seen = new Set();
    let current = id;
    while (current !== undefined && !seen.has(current)) {
      seen.add(current); inclusive.set(current, (inclusive.get(current) || 0) + 1);
      current = parents.get(current);
    }
  }
  const hotspots = [...nodes.values()].filter(n => inclusive.has(n.id)).map(n => ({
    node_id: n.id, function: n.callFrame.functionName || '(anonymous)', url: n.callFrame.url,
    line_1based: n.callFrame.lineNumber >= 0 ? n.callFrame.lineNumber + 1 : null,
    column_1based: n.callFrame.columnNumber >= 0 ? n.callFrame.columnNumber + 1 : null,
    self_samples: self.get(n.id) || 0, inclusive_samples: inclusive.get(n.id) || 0,
    self_sample_pct: samples.length ? 100 * (self.get(n.id) || 0) / samples.length : null,
  })).sort((a, b) => b.self_samples - a.self_samples || b.inclusive_samples - a.inclusive_samples);
  return { sample_count: samples.length, profile_window_ms: (profile.endTime - profile.startTime) / 1000,
    sample_gap_ms: distribution(deltas.map(t => t / 1000)),
    meaning: 'Sample counts including idle/program/GC nodes; not invocation durations or whole-process CPU%',
    hotspots: hotspots.slice(0, 30) };
}
