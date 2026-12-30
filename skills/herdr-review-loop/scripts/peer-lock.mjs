import { createHash, randomUUID } from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

function lockRoot() {
  const uid = process.getuid?.();
  const root = path.join(uid == null ? os.tmpdir() : '/tmp', 'herdr-review-locks-' + (uid ?? 'local'));
  fs.mkdirSync(root, { recursive: true, mode: 0o700 });
  const info = fs.lstatSync(root);
  if (!info.isDirectory() || (uid != null && (info.uid !== uid || info.mode & 0o077))) {
    throw new Error('Expected a private lock directory at ' + root);
  }
  return root;
}

function release(dir, owner) {
  try {
    fs.unlinkSync(path.join(dir, owner));
    fs.rmdirSync(dir);
  } catch (e) {
    if (!['ENOENT', 'ENOTEMPTY', 'EEXIST'].includes(e.code)) throw e;
  }
}

function reclaim(dir) {
  let files;
  try {
    files = fs.readdirSync(dir);
  } catch (e) {
    if (e.code === 'ENOENT') return true;
    throw e;
  }
  if (files.length === 0) return true;
  const match = files.length === 1 && /^([1-9][0-9]*)-[a-f0-9-]+$/.exec(files[0]);
  if (!match) return false;
  try {
    process.kill(Number(match[1]), 0);
    return false;
  } catch (e) {
    if (e.code !== 'ESRCH') return false;
    release(dir, files[0]);
    return true;
  }
}

function claim(peer) {
  const root = lockRoot();
  const key = [peer.paneId, peer.createdMs ?? peer.terminalId ?? peer.workspaceId];
  const dir = path.join(root, createHash('sha256').update(JSON.stringify(key)).digest('hex'));
  const owner = process.pid + '-' + randomUUID();
  const pending = fs.mkdtempSync(path.join(root, 'claim-'));
  fs.writeFileSync(path.join(pending, owner), '', { flag: 'wx' });
  let held = false;
  try {
    // An atomic rename publishes a nonempty directory. Reclaim only the dead owner's unique file.
    for (let attempt = 0; attempt < 2; attempt++) {
      try {
        fs.renameSync(pending, dir);
        held = true;
        return () => release(dir, owner);
      } catch (e) {
        if (!['EEXIST', 'ENOTEMPTY'].includes(e.code)) throw e;
        if (attempt || !reclaim(dir)) return null;
      }
    }
  } finally {
    if (!held) release(pending, owner);
  }
}

export function withPeerLock(peer, dispatch) {
  let unlock;
  try {
    unlock = claim(peer);
  } catch (error) {
    return { ok: false, status: 'BLOCKED', reason: 'PEER_LOCK_FAILED', error: error.message };
  }
  if (!unlock) {
    return {
      ok: false,
      status: 'BUSY',
      reason: 'PEER_IN_FLIGHT',
      error: 'Another review or handoff is in progress for ' + peer.paneId + '. Nothing was sent.',
    };
  }
  try {
    return dispatch();
  } finally {
    unlock();
  }
}
