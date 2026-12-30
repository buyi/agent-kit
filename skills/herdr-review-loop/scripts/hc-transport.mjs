export function isLocalAddress(id) {
  return typeof id === 'string' && /^t[a-z0-9]+$/.test(id);
}

const failureStatuses = new Map([
  ['timeout', 'TIMEOUT'],
  ['not_started', 'STALLED'],
  ['blocked', 'BLOCKED'],
  ['status_mismatch', 'BUSY'],
]);

function failure(kind, message) {
  const status = failureStatuses.get(kind) ?? 'ERROR';
  const reason = typeof kind === 'string' && /^[a-z_]+$/.test(kind) ? kind.toUpperCase() : 'UNKNOWN';
  const error = typeof message === 'string' && message ? message : `hc: ${reason}`;
  return { ok: false, status, reason, error };
}

function isRecord(value) {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function isTurn(turn) {
  return Number.isSafeInteger(turn) && turn >= 0;
}

function settled(id, wait, delivery, expectedTurn) {
  if (wait?.terminal !== id) return failure('terminal_mismatch');
  if (wait.reason !== 'status') return failure(wait.reason);
  if (wait.status === 'blocked' || delivery?.status === 'blocked') return failure('blocked');
  if (wait.exit_code != null || wait.signal != null) return failure('terminal_exited');
  if (wait.ended !== true || !['idle', 'done'].includes(wait.status) || !isTurn(wait.turn)) {
    return failure('invalid_wait');
  }
  if (
    delivery &&
    (delivery.started !== true ||
      !['idle', 'done'].includes(delivery.status) ||
      !isTurn(delivery.turn) ||
      wait.turn <= delivery.turn)
  ) {
    return failure('unconfirmed_delivery');
  }
  if (delivery && expectedTurn !== undefined && delivery.turn !== expectedTurn) {
    return failure('delivery_turn_changed', 'The terminal turn changed before delivery. Check the original ID.');
  }
  return { ok: true, status: wait.status, turn: wait.turn };
}

export function createHcTransport(runner) {
  function request(args, decode, timeoutMs = 10000) {
    const result = runner.hc(args, { timeoutMs });
    if (result.timedOut) return failure('timeout');
    if (result.error) return failure('process_error', result.error);
    let data;
    try {
      const output = result.status !== 0 && !result.stdout.trim() ? result.stderr : result.stdout;
      data = JSON.parse(output);
    } catch {
      return failure('invalid_json', result.stderr);
    }
    if (!isRecord(data)) return failure('invalid_response');
    if ('error' in data) return failure(data.error?.kind, data.error?.message);
    if (result.status !== 0) return failure('process_error', result.stderr);
    return decode(data);
  }

  function waitForTurn(id, timeoutMs, text, expectedTurn) {
    if (!isLocalAddress(id)) return failure('invalid_address');
    if (!Number.isFinite(timeoutMs) || timeoutMs <= 0) return failure('invalid_timeout');
    const timeout = ['--timeout', String(Math.ceil(timeoutMs / 1000))];
    if (text === undefined) {
      return request(['wait', '--json', ...timeout, id], (data) => settled(id, data), timeoutMs);
    }
    return request(
      ['send', '--json', '--if', 'idle', '--wait', ...timeout, '--', id, text],
      (data) => settled(id, data.wait, data, expectedTurn),
      timeoutMs,
    );
  }

  return {
    list() {
      return request(['ls', '--json'], ({ terminals }) =>
        Array.isArray(terminals) && terminals.every(isRecord) ? { ok: true, terminals } : failure('invalid_list'),
      );
    },
    get(id) {
      if (!isLocalAddress(id)) return failure('invalid_address');
      return request(['get', '--json', id], (terminal) =>
        terminal.address === id ? { ok: true, terminal } : failure('terminal_mismatch'),
      );
    },
    read(id, lines) {
      if (!isLocalAddress(id)) return failure('invalid_address');
      if (!Number.isSafeInteger(lines) || lines <= 0) return failure('invalid_lines');
      return request(['read', '--json', '--lines', String(lines), id], ({ text }) =>
        typeof text === 'string' ? { ok: true, text } : failure('invalid_read'),
      );
    },
    send(id, text, timeoutMs, expectedTurn) {
      if (typeof text !== 'string' || !text.trim() || text.includes('\0')) return failure('invalid_prompt');
      return waitForTurn(id, timeoutMs, text, expectedTurn);
    },
    wait(id, timeoutMs) {
      return waitForTurn(id, timeoutMs);
    },
  };
}
