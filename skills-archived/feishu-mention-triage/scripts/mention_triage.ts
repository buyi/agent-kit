#!/usr/bin/env bun
import { mkdir, readFile, rename, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { spawnSync } from "node:child_process";
import {
  type FeishuChatId,
  type FeishuMessageId,
  type RawFeishuMessage,
  isFeishuChatId,
  isFeishuMessageId,
} from "/Users/buyi/aiai/automator/mentionbot/contracts/domain.ts";
import { loadMentionbotConfig } from "/Users/buyi/aiai/automator/mentionbot/src/config.ts";
import {
  buildFeishuChatApplink,
  classifyMessageMention,
  parseFeishuMessagePreview,
} from "/Users/buyi/aiai/automator/mentionbot/src/content-parser.ts";
import { loadEnvFiles, resolveFeishuCredentials } from "/Users/buyi/aiai/automator/mentionbot/src/env.ts";
import {
  FeishuMentionClient,
  type FetchLike,
  isFeishuAuthFailure,
} from "/Users/buyi/aiai/automator/mentionbot/src/feishu-mention-client.ts";
import { FeishuUserTokenManager } from "/Users/buyi/aiai/automator/crbot/src/feishu-oauth.ts";
import {
  appendBoundedUnique,
  formatBjtDateTime,
  isRecord,
  sleepMs,
} from "/Users/buyi/aiai/automator/mentionbot/src/shared.ts";

const DEFAULT_MENTIONBOT_DIR = "/Users/buyi/aiai/automator/mentionbot";
const DEFAULT_CRBOT_DIR = "/Users/buyi/aiai/automator/crbot";
const DEFAULT_STATE_FILE = path.join(
  os.homedir(),
  ".local",
  "share",
  "feishu-mention-triage",
  "cursor.json",
);
const MAX_SEEN_IDS = 2000;

interface TriageCursorState {
  readonly schemaVersion: 1;
  readonly cursorMs: number;
  readonly seenMessageIds: readonly string[];
  readonly updatedAtMs: number;
}

interface ContextMessageSummary {
  readonly messageId: string;
  readonly createTimeMs: number;
  readonly timeBjt: string;
  readonly senderName: string;
  readonly senderId: string;
  readonly senderType: string;
  readonly msgType: string;
  readonly text: string;
  readonly parentId: string | null;
  readonly rootId: string | null;
  readonly isTarget: boolean;
}

interface EnrichedMention {
  readonly messageId: string;
  readonly chatId: string;
  readonly chatName: string;
  readonly chatLinkUrl: string;
  readonly createTimeMs: number;
  readonly timeBjt: string;
  readonly senderName: string;
  readonly senderId: string;
  readonly senderType: string;
  readonly msgType: string;
  readonly isAtMe: boolean;
  readonly isAtAll: boolean;
  readonly content: string;
  readonly parentId: string | null;
  readonly rootId: string | null;
  readonly parentMessage: ContextMessageSummary | null;
  readonly recentChatContext: readonly ContextMessageSummary[];
  readonly threadContext: readonly ContextMessageSummary[];
  readonly extractedLinks: {
    readonly github: readonly string[];
    readonly sentry: readonly string[];
    readonly feishuDocs: readonly string[];
  };
}

/**
 * Resilient fetch that prefers native fetch() and falls back to /usr/bin/curl
 * when Bun encounters proxy/TLS certificate verification or socket-close errors.
 */
const resilientFetch: FetchLike = async (input, init) => {
  try {
    return await fetch(input, init);
  } catch (err: unknown) {
    const msg = err instanceof Error ? err.message : String(err);
    const shouldFallback =
      /certificate|TLS|SSL|socket|ECONNRESET|Unable to connect|fetch failed/i.test(msg);
    if (!shouldFallback) {
      throw err;
    }

    const url = typeof input === "string" ? input : input.toString();
    const method = (init?.method ?? "GET").toUpperCase();
    const args: string[] = [
      "-sS",
      "-X",
      method,
      "--max-time",
      "25",
      "-w",
      "\n__HTTP_STATUS__:%{http_code}",
    ];
    const headers = new Headers(init?.headers);
    headers.forEach((value, key) => {
      args.push("-H", `${key}: ${value}`);
    });
    if (typeof init?.body === "string" && init.body.length > 0) {
      args.push("--data-raw", init.body);
    }
    args.push(url);

    const proc = spawnSync("/usr/bin/curl", args, {
      encoding: "utf8",
      maxBuffer: 16 * 1024 * 1024,
    });
    if (proc.status !== 0) {
      throw new Error(`curl fallback failed (exit=${proc.status}): ${(proc.stderr || "").trim()}`);
    }
    const raw = proc.stdout ?? "";
    const marker = "\n__HTTP_STATUS__:";
    const markerIdx = raw.lastIndexOf(marker);
    const bodyText = markerIdx >= 0 ? raw.slice(0, markerIdx) : raw;
    const statusCode =
      markerIdx >= 0 ? Number.parseInt(raw.slice(markerIdx + marker.length).trim(), 10) || 200 : 200;
    return new Response(bodyText, {
      status: statusCode,
      headers: { "content-type": "application/json; charset=utf-8" },
    });
  }
};

function parseDurationMinutes(raw: string): number {
  const trimmed = raw.trim().toLowerCase();
  const match = /^(\d+(?:\.\d+)?)(m|h|d)?$/.exec(trimmed);
  if (!match) {
    throw new Error(`Invalid duration: ${raw} (examples: 30m, 2h, 1d)`);
  }
  const value = Number(match[1]);
  const unit = match[2] ?? "m";
  if (!Number.isFinite(value) || value <= 0) {
    throw new Error(`Duration must be positive: ${raw}`);
  }
  if (unit === "h") return Math.round(value * 60);
  if (unit === "d") return Math.round(value * 1440);
  return Math.round(value);
}

function parseRawListMessage(item: unknown, fallbackChatId: FeishuChatId): RawFeishuMessage | null {
  if (!isRecord(item)) return null;
  const messageId = typeof item.message_id === "string" ? item.message_id.trim() : "";
  if (!isFeishuMessageId(messageId)) return null;
  const rawChatId = typeof item.chat_id === "string" ? item.chat_id.trim() : fallbackChatId;
  const chatId = isFeishuChatId(rawChatId) ? rawChatId : fallbackChatId;
  const msgType = typeof item.msg_type === "string" ? item.msg_type : "unknown";
  const rawCreate =
    typeof item.create_time === "string"
      ? Number(item.create_time)
      : typeof item.create_time === "number"
        ? item.create_time
        : 0;
  const createTimeMs = Number.isFinite(rawCreate) && rawCreate > 0 ? Math.trunc(rawCreate) : 0;
  const deleted = item.deleted === true;
  const senderObj = isRecord(item.sender) ? item.sender : {};
  const senderId = typeof senderObj.id === "string" ? senderObj.id : "";
  const senderIdType = typeof senderObj.id_type === "string" ? senderObj.id_type : "";
  const senderType =
    senderObj.sender_type === "user" || senderObj.sender_type === "app"
      ? senderObj.sender_type
      : "unknown";
  const bodyObj = isRecord(item.body) ? item.body : {};
  const bodyContent = typeof bodyObj.content === "string" ? bodyObj.content : "";
  const mentions = Array.isArray(item.mentions)
    ? item.mentions
        .filter(isRecord)
        .map((m) => ({
          key: typeof m.key === "string" ? m.key : "",
          id: typeof m.id === "string" ? m.id : "",
          idType: typeof m.id_type === "string" ? m.id_type : "",
          name: typeof m.name === "string" ? m.name : "",
        }))
        .filter((m) => m.key || m.id)
    : [];
  const rawRootId = typeof item.root_id === "string" ? item.root_id.trim() : "";
  const rawParentId = typeof item.parent_id === "string" ? item.parent_id.trim() : "";
  return {
    messageId,
    chatId,
    msgType,
    createTimeMs,
    deleted,
    senderId,
    senderIdType,
    senderType,
    bodyContent,
    mentions,
    rootId: isFeishuMessageId(rawRootId) ? rawRootId : null,
    parentId: isFeishuMessageId(rawParentId) ? rawParentId : null,
  };
}

function extractLinks(texts: readonly string[]): {
  readonly github: readonly string[];
  readonly sentry: readonly string[];
  readonly feishuDocs: readonly string[];
} {
  const joined = texts.join("\n");
  const urls = joined.match(/https?:\/\/[^\s"'<>)\]]+/g) ?? [];
  const github = new Set<string>();
  const sentry = new Set<string>();
  const feishuDocs = new Set<string>();
  for (const rawUrl of urls) {
    const clean = rawUrl.replace(/[.,;!?]+$/, "");
    if (/github\.com\//i.test(clean)) github.add(clean);
    else if (/sentry/i.test(clean)) sentry.add(clean);
    else if (/feishu\.cn\/(docx|wiki|docs|sheets|base)\//i.test(clean)) feishuDocs.add(clean);
  }
  return {
    github: [...github],
    sentry: [...sentry],
    feishuDocs: [...feishuDocs],
  };
}

async function initRuntime() {
  const mentionbotDir = process.env.MENTIONBOT_DIR?.trim() || DEFAULT_MENTIONBOT_DIR;
  const crbotDir = process.env.CRBOT_DIR?.trim() || DEFAULT_CRBOT_DIR;
  loadEnvFiles([
    path.join(mentionbotDir, ".env"),
    path.join(crbotDir, ".env"),
  ]);
  const config = await loadMentionbotConfig(path.join(mentionbotDir, "mentionbot.config.json"));
  const credentials = resolveFeishuCredentials({
    feishu: config.feishu,
    env: process.env,
  });
  const tokenManager = new FeishuUserTokenManager({
    credentials: {
      appId: credentials.appId,
      appSecret: credentials.appSecret,
      baseUrl: credentials.baseUrl,
    },
    tokenFilePath: credentials.userTokenFilePath,
    fetchImpl: resilientFetch,
  });
  const client = new FeishuMentionClient({
    credentials,
    tokenManager,
    fetchImpl: resilientFetch,
  });
  return { config, credentials, tokenManager, client };
}

async function feishuUserApiJson(params: {
  readonly baseUrl: string;
  readonly tokenManager: FeishuUserTokenManager;
  readonly endpoint: string;
  readonly method: "GET" | "POST";
  readonly body?: Record<string, unknown>;
}): Promise<Record<string, unknown>> {
  const attempt = async (token: string): Promise<Record<string, unknown>> => {
    const url = `${params.baseUrl.replace(/\/+$/, "")}${params.endpoint}`;
    const headers: Record<string, string> = {
      Authorization: `Bearer ${token}`,
    };
    let bodyStr: string | undefined;
    if (params.body !== undefined) {
      headers["Content-Type"] = "application/json; charset=utf-8";
      bodyStr = JSON.stringify(params.body);
    }
    const resp = await resilientFetch(url, {
      method: params.method,
      headers,
      body: bodyStr,
    });
    const text = await resp.text();
    const parsed = text.trim() ? JSON.parse(text) : {};
    if (!isRecord(parsed)) {
      throw new Error(`Unexpected Feishu API response at ${params.endpoint}`);
    }
    return parsed;
  };

  const token = await params.tokenManager.getValidUserAccessToken();
  let res = await attempt(token);
  if (res.code === 99991668 || res.code === 99991677) {
    const refreshed = await params.tokenManager.refreshNow();
    res = await attempt(refreshed.accessToken);
  }
  return res;
}

async function fetchContainerMessages(params: {
  readonly baseUrl: string;
  readonly tokenManager: FeishuUserTokenManager;
  readonly containerIdType: "chat" | "thread";
  readonly containerId: string;
  readonly fallbackChatId: FeishuChatId;
  readonly startTimeSec?: number;
  readonly endTimeSec?: number;
  readonly pageSize: number;
}): Promise<readonly RawFeishuMessage[]> {
  const qs = new URLSearchParams({
    container_id_type: params.containerIdType,
    container_id: params.containerId,
    page_size: String(Math.min(50, Math.max(1, params.pageSize))),
    sort_type: "ByCreateTimeDesc",
  });
  if (params.startTimeSec !== undefined) qs.set("start_time", String(Math.max(0, Math.trunc(params.startTimeSec))));
  if (params.endTimeSec !== undefined) qs.set("end_time", String(Math.max(0, Math.trunc(params.endTimeSec))));

  try {
    const payload = await feishuUserApiJson({
      baseUrl: params.baseUrl,
      tokenManager: params.tokenManager,
      endpoint: `/open-apis/im/v1/messages?${qs.toString()}`,
      method: "GET",
    });
    if (payload.code !== 0 || !isRecord(payload.data) || !Array.isArray(payload.data.items)) {
      return [];
    }
    const parsed: RawFeishuMessage[] = [];
    for (const raw of payload.data.items) {
      const m = parseRawListMessage(raw, params.fallbackChatId);
      if (m !== null && !m.deleted && m.msgType !== "system") {
        parsed.push(m);
      }
    }
    parsed.sort((a, b) => a.createTimeMs - b.createTimeMs);
    return parsed;
  } catch (err: unknown) {
    if (isFeishuAuthFailure(err)) throw err;
    return [];
  }
}

function cleanPreviewText(raw: string): string {
  return raw
    .replace(/<br\s*\/?>/gi, "\n")
    .replace(/<\/p>\s*<p[^>]*>/gi, "\n")
    .replace(/<\/?(?:p|div|span)[^>]*>/gi, "")
    .replace(/&nbsp;/gi, " ")
    .replace(/&lt;/gi, "<")
    .replace(/&gt;/gi, ">")
    .replace(/&amp;/gi, "&")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

async function summarizeMessage(
  client: FeishuMentionClient,
  msg: RawFeishuMessage,
  targetMessageId: string,
  maxChars = 600,
): Promise<ContextMessageSummary> {
  client.seedKnownUsers(msg.mentions);
  const senderName = await client.resolveSenderName({
    chatId: msg.chatId,
    senderId: msg.senderId,
    senderType: msg.senderType,
  });
  return {
    messageId: msg.messageId,
    createTimeMs: msg.createTimeMs,
    timeBjt: formatBjtDateTime(msg.createTimeMs),
    senderName,
    senderId: msg.senderId,
    senderType: msg.senderType,
    msgType: msg.msgType,
    text: cleanPreviewText(parseFeishuMessagePreview(msg, maxChars)),
    parentId: msg.parentId,
    rootId: msg.rootId,
    isTarget: msg.messageId === targetMessageId,
  };
}

async function enrichMention(params: {
  readonly baseUrl: string;
  readonly tokenManager: FeishuUserTokenManager;
  readonly client: FeishuMentionClient;
  readonly message: RawFeishuMessage;
  readonly watchUserOpenId: string;
  readonly contextLimit: number;
  readonly includeContext: boolean;
}): Promise<EnrichedMention> {
  const { message, client, baseUrl, tokenManager, contextLimit, includeContext } = params;
  client.seedKnownUsers(message.mentions);
  const { isAtMe, isAtAll } = classifyMessageMention(message, params.watchUserOpenId as never);
  const [chatName, senderName] = await Promise.all([
    client.getChatName(message.chatId),
    client.resolveSenderName({
      chatId: message.chatId,
      senderId: message.senderId,
      senderType: message.senderType,
    }),
  ]);

  let parentMessage: ContextMessageSummary | null = null;
  if (message.parentId) {
    try {
      const parent = await client.getMessageDetail(message.parentId);
      if (parent && !parent.deleted) {
        parentMessage = await summarizeMessage(client, parent, message.messageId, 500);
      }
    } catch (err: unknown) {
      if (isFeishuAuthFailure(err)) throw err;
    }
  }

  let recentChatContext: ContextMessageSummary[] = [];
  let threadContext: ContextMessageSummary[] = [];

  if (includeContext && contextLimit > 0) {
    const centerSec = Math.floor((message.createTimeMs || Date.now()) / 1000);
    const rawRecent = await fetchContainerMessages({
      baseUrl,
      tokenManager,
      containerIdType: "chat",
      containerId: message.chatId,
      fallbackChatId: message.chatId,
      startTimeSec: centerSec - 7200,
      endTimeSec: centerSec + 180,
      pageSize: Math.min(30, contextLimit),
    });
    for (const m of rawRecent.slice(-contextLimit)) {
      recentChatContext.push(await summarizeMessage(client, m, message.messageId, 500));
    }

    // Also pull thread replies if message belongs to a thread
    const rawDetailResp = await feishuUserApiJson({
      baseUrl,
      tokenManager,
      endpoint: `/open-apis/im/v1/messages/${encodeURIComponent(message.messageId)}?user_id_type=open_id`,
      method: "GET",
    }).catch(() => ({}));
    const rawItem =
      isRecord(rawDetailResp.data) && Array.isArray(rawDetailResp.data.items)
        ? rawDetailResp.data.items[0]
        : null;
    const threadId =
      isRecord(rawItem) && typeof rawItem.thread_id === "string" && rawItem.thread_id.trim()
        ? rawItem.thread_id.trim()
        : null;
    if (threadId) {
      const rawThread = await fetchContainerMessages({
        baseUrl,
        tokenManager,
        containerIdType: "thread",
        containerId: threadId,
        fallbackChatId: message.chatId,
        pageSize: Math.min(20, contextLimit),
      });
      for (const m of rawThread.slice(-contextLimit)) {
        threadContext.push(await summarizeMessage(client, m, message.messageId, 500));
      }
    }
  }

  const content = cleanPreviewText(parseFeishuMessagePreview(message, 1200));
  const linkTexts = [
    content,
    message.bodyContent,
    parentMessage?.text ?? "",
    ...recentChatContext.map((c) => c.text),
    ...threadContext.map((c) => c.text),
  ];

  return {
    messageId: message.messageId,
    chatId: message.chatId,
    chatName,
    chatLinkUrl: buildFeishuChatApplink(message.chatId),
    createTimeMs: message.createTimeMs,
    timeBjt: formatBjtDateTime(message.createTimeMs),
    senderName,
    senderId: message.senderId,
    senderType: message.senderType,
    msgType: message.msgType,
    isAtMe,
    isAtAll,
    content,
    parentId: message.parentId,
    rootId: message.rootId,
    parentMessage,
    recentChatContext,
    threadContext,
    extractedLinks: extractLinks(linkTexts),
  };
}

async function loadCursor(stateFile: string): Promise<TriageCursorState | null> {
  try {
    const raw = await readFile(stateFile, "utf8");
    const parsed: unknown = JSON.parse(raw);
    if (!isRecord(parsed) || typeof parsed.cursorMs !== "number") return null;
    const seen = Array.isArray(parsed.seenMessageIds)
      ? parsed.seenMessageIds.filter((x): x is string => typeof x === "string")
      : [];
    return {
      schemaVersion: 1,
      cursorMs: parsed.cursorMs,
      seenMessageIds: seen,
      updatedAtMs: typeof parsed.updatedAtMs === "number" ? parsed.updatedAtMs : parsed.cursorMs,
    };
  } catch {
    return null;
  }
}

async function saveCursor(stateFile: string, state: TriageCursorState): Promise<void> {
  await mkdir(path.dirname(stateFile), { recursive: true, mode: 0o700 });
  const tmpPath = `${stateFile}.tmp.${process.pid}.${Date.now()}`;
  await writeFile(tmpPath, `${JSON.stringify(state, null, 2)}\n`, { encoding: "utf8", mode: 0o600 });
  await rename(tmpPath, stateFile);
}

function parseFlags(argv: readonly string[]): {
  readonly command: string;
  readonly flags: ReadonlyMap<string, string | boolean>;
  readonly multi: ReadonlyMap<string, readonly string[]>;
} {
  const command = argv[0] ?? "help";
  const flags = new Map<string, string | boolean>();
  const multi = new Map<string, string[]>();
  for (let i = 1; i < argv.length; i += 1) {
    const arg = argv[i]!;
    if (!arg.startsWith("--")) continue;
    const eqIdx = arg.indexOf("=");
    if (eqIdx > 2) {
      const key = arg.slice(2, eqIdx);
      const val = arg.slice(eqIdx + 1);
      flags.set(key, val);
      const list = multi.get(key) ?? [];
      list.push(val);
      multi.set(key, list);
      continue;
    }
    const key = arg.slice(2);
    const next = argv[i + 1];
    if (next !== undefined && !next.startsWith("--")) {
      flags.set(key, next);
      const list = multi.get(key) ?? [];
      list.push(next);
      multi.set(key, list);
      i += 1;
    } else {
      flags.set(key, true);
    }
  }
  return { command, flags, multi };
}

function printHelp(): void {
  console.log(`feishu-mention-triage CLI

Usage:
  bun run mention_triage.ts watch [options]
    Long-poll Feishu for NEW direct @me mentions (filters out pure @all & self).
    Exits 0 with structured JSON payload as soon as 1+ new @me arrives.
    Options:
      --interval <sec>       Poll interval in seconds (default: 15)
      --overlap <sec>        Search index overlap lookback in seconds (default: 120)
      --context-limit <n>    Surrounding chat/thread messages per mention (default: 15)
      --from-now             Reset watch baseline cursor to current time before polling
      --timeout <sec>        Optional max watch duration before exiting with 0 mentions
      --exclude-chat <oc_..> Exclude specific chat_id (repeatable)
      --include-at-all       Also include pure @all messages (default: false)
      --state-file <path>    Custom cursor JSON file

  bun run mention_triage.ts recent [options]
    Read-only snapshot of recent direct @me mentions with chat/thread context.
    Options:
      --lookback <dur>       Window like 30m, 2h, 1d (default: 2h)
      --limit <n>            Max mentions to return (default: 5)
      --context-limit <n>    Surrounding messages per mention (default: 12)
      --no-context           Skip fetching surrounding chat/thread history
      --include-at-all       Also include pure @all messages (default: false)

  bun run mention_triage.ts context --message-id <om_...> [--context-limit 20]
    Fetch full message detail, parent, surrounding chat messages, and thread replies.

  bun run mention_triage.ts reply (--message-id <om_...> | --chat-id <oc_...>) (--text <str> | --text-file <path>) [--reply-in-thread] [--dry-run] --confirm
    Send a Feishu reply as the authenticated user (im:message.send_as_user).
    HARD SAFETY GATE: Refuses to send unless --confirm is explicitly provided.`);
}

async function cmdRecent(flags: ReadonlyMap<string, string | boolean>): Promise<void> {
  const { config, credentials, tokenManager, client } = await initRuntime();
  const lookbackMin = parseDurationMinutes(String(flags.get("lookback") ?? "2h"));
  const limit = Math.max(1, Math.min(30, Number(flags.get("limit") ?? 5)));
  const contextLimit = Math.max(0, Math.min(30, Number(flags.get("context-limit") ?? 12)));
  const includeContext = flags.get("no-context") !== true;
  const includeAtAll = flags.get("include-at-all") === true;

  const nowMs = Date.now();
  const startTimeSec = Math.floor((nowMs - lookbackMin * 60_000) / 1000);
  const endTimeSec = Math.ceil(nowMs / 1000) + 5;

  const candidateIds = await client.searchGroupMentionIds({
    atOpenId: config.feishu.watchUserOpenId,
    startTimeSec,
    endTimeSec,
    pageSize: 50,
    maxPages: 5,
  });

  const matched: RawFeishuMessage[] = [];
  for (const id of candidateIds) {
    const detail = await client.getMessageDetail(id);
    if (!detail || detail.deleted) continue;
    if (detail.senderId === config.feishu.watchUserOpenId) continue;
    const { isAtMe, isAtAll } = classifyMessageMention(detail, config.feishu.watchUserOpenId);
    if (!isAtMe && !(includeAtAll && isAtAll)) continue;
    matched.push(detail);
  }

  matched.sort((a, b) => a.createTimeMs - b.createTimeMs);
  const selected = matched.slice(-limit);
  const enriched: EnrichedMention[] = [];
  for (const msg of selected) {
    enriched.push(
      await enrichMention({
        baseUrl: credentials.baseUrl,
        tokenManager,
        client,
        message: msg,
        watchUserOpenId: config.feishu.watchUserOpenId,
        contextLimit,
        includeContext,
      }),
    );
  }

  console.log(
    JSON.stringify(
      {
        mode: "recent",
        nowBjt: formatBjtDateTime(nowMs),
        lookbackMinutes: lookbackMin,
        searchedCount: candidateIds.length,
        matchedCount: matched.length,
        returnedCount: enriched.length,
        mentions: enriched,
      },
      null,
      2,
    ),
  );
}

async function cmdContext(flags: ReadonlyMap<string, string | boolean>): Promise<void> {
  const messageId = String(flags.get("message-id") ?? "").trim();
  if (!isFeishuMessageId(messageId)) {
    throw new Error(`Valid --message-id (om_...) is required, got: ${messageId}`);
  }
  const contextLimit = Math.max(0, Math.min(30, Number(flags.get("context-limit") ?? 20)));
  const { config, credentials, tokenManager, client } = await initRuntime();
  const detail = await client.getMessageDetail(messageId);
  if (!detail) {
    throw new Error(`Message not found: ${messageId}`);
  }
  const enriched = await enrichMention({
    baseUrl: credentials.baseUrl,
    tokenManager,
    client,
    message: detail,
    watchUserOpenId: config.feishu.watchUserOpenId,
    contextLimit,
    includeContext: true,
  });
  console.log(JSON.stringify({ mode: "context", mention: enriched }, null, 2));
}

async function cmdWatch(
  flags: ReadonlyMap<string, string | boolean>,
  multi: ReadonlyMap<string, readonly string[]>,
): Promise<void> {
  const { config, credentials, tokenManager, client } = await initRuntime();
  const intervalSec = Math.max(5, Math.min(300, Number(flags.get("interval") ?? 15)));
  const overlapSec = Math.max(30, Math.min(1800, Number(flags.get("overlap") ?? 120)));
  const contextLimit = Math.max(0, Math.min(30, Number(flags.get("context-limit") ?? 15)));
  const timeoutSec = Math.max(0, Number(flags.get("timeout") ?? 0));
  const includeAtAll = flags.get("include-at-all") === true;
  const fromNow = flags.get("from-now") === true;
  const stateFile = String(flags.get("state-file") ?? DEFAULT_STATE_FILE);
  const excludeChats = new Set<string>([
    ...config.filter.excludeChatIds,
    ...(multi.get("exclude-chat") ?? []),
  ]);

  let state = fromNow ? null : await loadCursor(stateFile);
  const startedAtMs = Date.now();
  if (state === null) {
    state = {
      schemaVersion: 1,
      cursorMs: startedAtMs,
      seenMessageIds: [],
      updatedAtMs: startedAtMs,
    };
    await saveCursor(stateFile, state);
  }

  console.error(
    `[mention-triage] watching direct @me (cursor=${formatBjtDateTime(state.cursorMs)}, interval=${intervalSec}s, includeAtAll=${includeAtAll})`,
  );

  let stopping = false;
  process.on("SIGINT", () => {
    stopping = true;
  });
  process.on("SIGTERM", () => {
    stopping = true;
  });

  while (!stopping) {
    const nowMs = Date.now();
    if (timeoutSec > 0 && nowMs - startedAtMs >= timeoutSec * 1000) {
      console.log(
        JSON.stringify(
          {
            mode: "watch",
            status: "timeout",
            nowBjt: formatBjtDateTime(nowMs),
            mentions: [],
          },
          null,
          2,
        ),
      );
      return;
    }

    const windowStartSec = Math.max(0, Math.floor((state.cursorMs - overlapSec * 1000) / 1000));
    const windowEndSec = Math.ceil(nowMs / 1000) + 5;

    try {
      const candidateIds = await client.searchGroupMentionIds({
        atOpenId: config.feishu.watchUserOpenId,
        startTimeSec: windowStartSec,
        endTimeSec: windowEndSec,
        pageSize: 50,
        maxPages: 5,
      });

      const seenSet = new Set(state.seenMessageIds);
      const newlySeen: string[] = [];
      const matched: RawFeishuMessage[] = [];

      for (const id of candidateIds) {
        if (seenSet.has(id)) continue;
        const detail = await client.getMessageDetail(id);
        if (!detail) continue;
        newlySeen.push(id);
        seenSet.add(id);

        if (detail.deleted) continue;
        if (detail.createTimeMs > 0 && detail.createTimeMs < state.cursorMs - overlapSec * 1000) continue;
        if (detail.senderId === config.feishu.watchUserOpenId) continue;
        if (excludeChats.has(detail.chatId)) continue;
        // On fresh baseline, require createTimeMs >= cursorMs so pre-start overlap doesn't re-fire
        if (fromNow && detail.createTimeMs > 0 && detail.createTimeMs < startedAtMs) continue;

        const { isAtMe, isAtAll } = classifyMessageMention(detail, config.feishu.watchUserOpenId);
        if (!isAtMe && !(includeAtAll && isAtAll)) continue;
        matched.push(detail);
      }

      if (matched.length > 0) {
        matched.sort((a, b) => a.createTimeMs - b.createTimeMs);
        const enriched: EnrichedMention[] = [];
        for (const msg of matched) {
          enriched.push(
            await enrichMention({
              baseUrl: credentials.baseUrl,
              tokenManager,
              client,
              message: msg,
              watchUserOpenId: config.feishu.watchUserOpenId,
              contextLimit,
              includeContext: true,
            }),
          );
        }
        const latestCreateMs = Math.max(
          state.cursorMs,
          ...matched.map((m) => m.createTimeMs),
        );
        state = {
          schemaVersion: 1,
          cursorMs: latestCreateMs,
          seenMessageIds: appendBoundedUnique(state.seenMessageIds, newlySeen, MAX_SEEN_IDS),
          updatedAtMs: Date.now(),
        };
        await saveCursor(stateFile, state);
        console.log(
          JSON.stringify(
            {
              mode: "watch",
              status: "matched",
              nowBjt: formatBjtDateTime(Date.now()),
              mentions: enriched,
            },
            null,
            2,
          ),
        );
        return;
      }

      if (newlySeen.length > 0 || nowMs - state.updatedAtMs >= 60_000) {
        state = {
          schemaVersion: 1,
          cursorMs: Math.max(state.cursorMs, nowMs),
          seenMessageIds: appendBoundedUnique(state.seenMessageIds, newlySeen, MAX_SEEN_IDS),
          updatedAtMs: nowMs,
        };
        await saveCursor(stateFile, state);
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      console.error(`[mention-triage] transient poll error (will retry): ${msg}`);
      if (isFeishuAuthFailure(err)) {
        console.log(
          JSON.stringify(
            {
              mode: "watch",
              status: "auth_error",
              error: msg,
              mentions: [],
            },
            null,
            2,
          ),
        );
        process.exitCode = 2;
        return;
      }
    }

    for (let waited = 0; waited < intervalSec && !stopping; waited += 1) {
      await sleepMs(1000);
    }
  }
}

async function cmdReply(flags: ReadonlyMap<string, string | boolean>): Promise<void> {
  const messageId = typeof flags.get("message-id") === "string" ? String(flags.get("message-id")).trim() : "";
  const chatId = typeof flags.get("chat-id") === "string" ? String(flags.get("chat-id")).trim() : "";
  const textFlag = typeof flags.get("text") === "string" ? String(flags.get("text")) : "";
  const textFile = typeof flags.get("text-file") === "string" ? String(flags.get("text-file")).trim() : "";
  const replyInThread = flags.get("reply-in-thread") === true;
  const dryRun = flags.get("dry-run") === true;
  const confirmed = flags.get("confirm") === true;

  if (!messageId && !chatId) {
    throw new Error("Provide either --message-id <om_...> or --chat-id <oc_...>");
  }
  if (messageId && !isFeishuMessageId(messageId)) {
    throw new Error(`Invalid --message-id: ${messageId}`);
  }
  if (chatId && !isFeishuChatId(chatId)) {
    throw new Error(`Invalid --chat-id: ${chatId}`);
  }

  const text = (textFile ? await readFile(textFile, "utf8") : textFlag).trim();
  if (!text) {
    throw new Error("Reply text must not be empty (pass --text or --text-file)");
  }

  if (dryRun) {
    console.log(
      JSON.stringify(
        {
          mode: "reply",
          dryRun: true,
          target: messageId ? { messageId, replyInThread } : { chatId },
          text,
        },
        null,
        2,
      ),
    );
    return;
  }

  if (!confirmed) {
    throw new Error(
      "Refusing to send Feishu message without explicit --confirm flag. Present draft to the user first and wait for approval.",
    );
  }

  const { credentials, tokenManager } = await initRuntime();
  const res = messageId
    ? await feishuUserApiJson({
        baseUrl: credentials.baseUrl,
        tokenManager,
        endpoint: `/open-apis/im/v1/messages/${encodeURIComponent(messageId)}/reply`,
        method: "POST",
        body: {
          msg_type: "text",
          content: JSON.stringify({ text }),
          ...(replyInThread ? { reply_in_thread: true } : {}),
        },
      })
    : await feishuUserApiJson({
        baseUrl: credentials.baseUrl,
        tokenManager,
        endpoint: `/open-apis/im/v1/messages?receive_id_type=chat_id`,
        method: "POST",
        body: {
          receive_id: chatId,
          msg_type: "text",
          content: JSON.stringify({ text }),
        },
      });

  if (res.code !== 0) {
    throw new Error(`Feishu send failed (code=${String(res.code)}): ${String(res.msg ?? "unknown")}`);
  }

  const sentId =
    isRecord(res.data) && typeof res.data.message_id === "string" ? res.data.message_id : null;
  console.log(
    JSON.stringify(
      {
        mode: "reply",
        sent: true,
        sentMessageId: sentId,
        target: messageId ? { messageId, replyInThread } : { chatId },
      },
      null,
      2,
    ),
  );
}

async function main(): Promise<void> {
  const { command, flags, multi } = parseFlags(process.argv.slice(2));
  switch (command) {
    case "watch":
      await cmdWatch(flags, multi);
      break;
    case "recent":
      await cmdRecent(flags);
      break;
    case "context":
      await cmdContext(flags);
      break;
    case "reply":
      await cmdReply(flags);
      break;
    case "help":
    case "--help":
    case "-h":
      printHelp();
      break;
    default:
      throw new Error(`Unknown command: ${command}`);
  }
}

main().catch((err: unknown) => {
  const msg = err instanceof Error ? err.message : String(err);
  console.error(`[mention-triage] ERROR: ${msg}`);
  process.exit(1);
});
