import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { createHash, randomBytes } from 'node:crypto';
import { guard, roles } from './team-core.mjs';
import { withPeerLock } from './peer-lock.mjs';

export const newId = () => randomBytes(8).toString('hex');
export const validId = id => typeof id === 'string' && /^[a-f0-9]{16}$/.test(id);
export const digest = value => createHash('sha256').update(JSON.stringify(value)).digest('hex');

export function locked(cfg, action) {
  const targets = [
    { paneId:'team', workspaceId:cfg.repo },
    ...roles.map(key => ({ paneId:cfg.roles[key].terminal, createdMs:cfg.roles[key].createdMs })),
  ];
  function take(i) {
    if (i === targets.length) return action();
    return withPeerLock(targets[i], () => take(i+1));
  }
  return take(0);
}

export function readRegular(file, limit = 128*1024) {
  const fd = fs.openSync(file, fs.constants.O_RDONLY | fs.constants.O_NOFOLLOW | fs.constants.O_NONBLOCK);
  try {
    const st = fs.fstatSync(fd);
    guard(st.isFile() && st.nlink === 1 && st.size <= limit, 'INVALID_FILE', file);
    const data = Buffer.alloc(st.size + 1);
    let n = 0;
    while (n < data.length) {
      const bytes = fs.readSync(fd, data, n, data.length - n);
      if (!bytes) break;
      n += bytes;
    }
    guard(n === st.size, 'FILE_CHANGED', file);
    return new TextDecoder('utf-8',{ fatal:true }).decode(data.subarray(0,n));
  } finally {
    fs.closeSync(fd);
  }
}

function privateDirectory(dir, repo) {
  const st = fs.lstatSync(dir);
  const resolved = fs.realpathSync(dir);
  guard(st.isDirectory() && !(st.mode & 0o077) && st.uid === process.getuid() &&
    resolved === dir && dir !== repo && !dir.startsWith(repo + path.sep), 'UNSAFE_STATE_DIRECTORY', dir);
}

export function journal(cfg, io) {
  const root = path.join(fs.realpathSync(io.home ?? os.homedir()), '.local/state/herdr-review-loop/teams', digest(cfg.repo));
  const current = path.join(root, 'current');
  function dir(id) {
    guard(validId(id), 'INVALID_RUN_ID');
    return path.join(root, id);
  }
  function latest() {
    if (!io.exists(root)) return null;
    privateDirectory(root,cfg.repo);
    if (!io.exists(current)) return null;
    const id = readRegular(current, 16);
    privateDirectory(dir(id),cfg.repo);
    const state = JSON.parse(readRegular(path.join(dir(id),'run.json'), 4*1024*1024));
    guard(state.version === 1 && state.id === id && Array.isArray(state.history), 'INVALID_JOURNAL');
    return state;
  }
  function save(state) {
    privateDirectory(dir(state.id),cfg.repo);
    io.writeFile(path.join(dir(state.id),'run.json'), JSON.stringify(state));
  }
  function start(state) {
    guard(root !== cfg.repo && !root.startsWith(cfg.repo + path.sep), 'UNSAFE_STATE_DIRECTORY');
    fs.mkdirSync(root,{recursive:true,mode:0o700});
    privateDirectory(root,cfg.repo);
    fs.mkdirSync(dir(state.id),{mode:0o700});
    save(state);
    io.writeFile(current, state.id);
  }
  function file(runId, step, ext) {
    guard(validId(step.id) && roles.includes(step.role) && [1,2,3].includes(step.round), 'INVALID_STEP');
    return path.join(dir(runId), ['r'+step.round,step.role,step.id].join('-') + ext);
  }
  function verify(state) {
    privateDirectory(dir(state.id),cfg.repo);
    const original = readRegular(path.join(dir(state.id),'run.json'), 4*1024*1024);
    guard(original === JSON.stringify(state) && readRegular(current,16) === state.id, 'JOURNAL_CHANGED');
    for (const record of state.history) {
      const expected = file(state.id,record,'.verified.json');
      guard(record.file === expected && readRegular(expected, 256*1024) === JSON.stringify(record),
        'EVIDENCE_CHANGED', expected);
    }
  }
  function record(state, item) {
    const dest = file(state.id,item,'.verified.json');
    const receipt = { ...item, file:dest };
    const data = JSON.stringify(receipt);
    guard(Buffer.byteLength(data) <= 256*1024, 'REPORT_TOO_LARGE');
    if (io.exists(dest)) {
      guard(readRegular(dest, 256*1024) === data,'EVIDENCE_CHANGED',dest);
    } else {
      io.writeFile(dest,data);
    }
    return receipt;
  }
  return { latest, start, save, verify, record, dir, report:(runId,step) => file(runId,step,'.json') };
}
