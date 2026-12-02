#!/usr/bin/env bash
# wubage.sh — 无霸哥（飞书审查智能体）单聊收发薄封装
# 依赖: lark-cli (已 auth login --domain im), jq
# 配置: ~/.config/wubage/config.json  { "chat_id": "oc_xxx", "open_id": "ou_xxx", "name": "无霸哥" }
set -euo pipefail

# 本地代理会掐断 lark-cli 轮询（device-flow EOF），一律绕开
export LARK_CLI_NO_PROXY=1

CONFIG_DIR="${HOME}/.config/wubage"
CONFIG="${CONFIG_DIR}/config.json"
BOT_NAME="无霸哥"
# 结论特征词：命中即认为这条消息是审查结论
VERDICT_RE='结论|通过|拦截|不通过|阻塞|approve|LGTM'

usage() {
  cat <<'EOF'
用法:
  wubage.sh init                     搜索并缓存无霸哥单聊 chat_id/open_id
  wubage.sh send "<text>"            向无霸哥单聊发文本（只允许发往缓存的 chat_id）
  wubage.sh wait [--since <ms>] [--timeout <sec>] [--interval <sec>]
                                     轮询等无霸哥新消息，命中结论特征 exit 0，超时 exit 2
  wubage.sh history [n]              拉最近 n 条往来消息（默认 10）
  wubage.sh classify "<text>"        结论分类: PASS / BLOCK / UNKNOWN
EOF
}

require_config() {
  [ -f "$CONFIG" ] || { echo "未初始化，请先跑: wubage.sh init" >&2; exit 1; }
  CHAT_ID=$(jq -r '.chat_id' "$CONFIG")
  OPEN_ID=$(jq -r '.open_id // empty' "$CONFIG")
  [ -n "$CHAT_ID" ] && [ "$CHAT_ID" != "null" ] || { echo "config.json 缺 chat_id" >&2; exit 1; }
}

cmd_init() {
  # 用法: init <chat_id|open_id>
  #   传 oc_ 开头 = 直接用该会话；传 ou_/cli_ 开头 = 解析与其的 P2P 单聊
  # （search:message scope 未授予，无法自动搜索，需人工给定一次）
  mkdir -p "$CONFIG_DIR"
  local id="${1:?用法: wubage.sh init <oc_xxx 或 ou_xxx>}"
  local chat_id="" msgs=""
  case "$id" in
    oc_*)
      chat_id="$id"
      msgs=$(lark-cli im +chat-messages-list --chat-id "$chat_id" --page-size 50 --as user)
      ;;
    ou_*|cli_*)
      msgs=$(lark-cli im +chat-messages-list --user-id "$id" --page-size 50 --as user)
      chat_id=$(echo "$msgs" | jq -r '.data.chat_id // ([.data.messages[]?.chat_id // empty] | first) // empty')
      ;;
    *) echo "无法识别的 ID: $id（需要 oc_/ou_/cli_ 前缀）" >&2; exit 1;;
  esac
  # 校验会话里确实有无霸哥的发言，同时提取它的 id
  # 注意: 智能体消息 sender.name 为空，sender_type=app，id 为 cli_ 前缀
  local open_id
  open_id=$(echo "$msgs" | jq -r --arg bot "$BOT_NAME" --arg want "${BOT_APP_ID:-}" '
    [.data.messages[]? | select(
        ((.sender.name // "") | contains($bot)) or
        ($want != "" and .sender.id == $want)
      ) | .sender.id] | first // empty')
  if [ -z "$open_id" ] && { [ "${id#ou_}" != "$id" ] || [ "${id#cli_}" != "$id" ]; }; then open_id="$id"; fi
  if [ -z "$chat_id" ]; then
    echo "未能确定 chat_id，原始返回前 40 行：" >&2
    echo "$msgs" | head -40 >&2
    exit 1
  fi
  if [ -z "$open_id" ]; then
    echo "警告: 该会话最近 50 条里没有 ${BOT_NAME} 的发言，请人工确认会话无误" >&2
  fi
  jq -n --arg c "$chat_id" --arg o "$open_id" --arg n "$BOT_NAME" \
    '{chat_id:$c, open_id:$o, name:$n}' > "$CONFIG"
  echo "已缓存: $CONFIG"
  cat "$CONFIG"
}

cmd_send() {
  require_config
  local text="${1:?用法: wubage.sh send \"<text>\"}"
  # 护栏：只发往缓存的无霸哥 chat_id
  lark-cli im +messages-send --chat-id "$CHAT_ID" --text "$text" --as user
}

cmd_history() {
  require_config
  local n="${1:-10}"
  [ "$n" -le 50 ] || n=50
  lark-cli im +chat-messages-list --chat-id "$CHAT_ID" --page-size "$n" --sort desc --as user
}

# 从消息列表 JSON 里抽 (create_time, sender_name, text) 行
# create_time 形如 "2026-07-08 18:30"（字典序即时间序）
extract_msgs() {
  jq -r '
    .data.messages[]? |
    [ (.create_time // "0000"),
      (.sender.name // .sender.id // "unknown"),
      ((.content // "") | tostring | gsub("\n"; " ") | .[0:2000])
    ] | @tsv' 2>/dev/null
}

cmd_wait() {
  require_config
  local since="" timeout=1800 interval=45
  while [ $# -gt 0 ]; do
    case "$1" in
      --since) since="$2"; shift 2;;
      --timeout) timeout="$2"; shift 2;;
      --interval) interval="$2"; shift 2;;
      *) echo "未知参数: $1" >&2; exit 1;;
    esac
  done
  # since 形如 "2026-07-08 18:30"；默认取当前时间的前一分钟（容忍时钟偏差）
  [ -n "$since" ] || since=$(date -v-1M '+%Y-%m-%d %H:%M' 2>/dev/null || date -d '1 minute ago' '+%Y-%m-%d %H:%M')
  local deadline=$(( $(date +%s) + timeout ))
  echo "[wubage] 等待 ${BOT_NAME} 回复 (since='${since}', timeout=${timeout}s, interval=${interval}s)" >&2
  while [ "$(date +%s)" -lt "$deadline" ]; do
    local msgs lines
    msgs=$(lark-cli im +chat-messages-list --chat-id "$CHAT_ID" --page-size 20 --sort desc --as user 2>/dev/null || true)
    lines=$(echo "$msgs" | extract_msgs | awk -F'\t' -v s="$since" -v bot="$BOT_NAME" -v bid="${OPEN_ID:-__none__}" \
      '$1 > s && (index($2, bot) > 0 || $2 == bid) {print}' || true)
    if [ -n "$lines" ]; then
      echo "$lines"
      if echo "$lines" | grep -qE "$VERDICT_RE"; then
        echo "[wubage] 命中结论特征，结束等待" >&2
        exit 0
      fi
    fi
    sleep "$interval"
  done
  echo "[wubage] 超时未收到结论" >&2
  exit 2
}

cmd_classify() {
  local text="${1:?用法: wubage.sh classify \"<text>\"}"
  if echo "$text" | grep -qE "建议拦截|不通过|拦截"; then
    # 「从建议拦截调整为有风险通过」这类要以最终态为准：出现 通过 且带"调整为/改为"视为 PASS
    if echo "$text" | grep -qE "(调整为|改为|更新为)[^,，。]*通过"; then
      echo "PASS"; return 0
    fi
    echo "BLOCK"; return 0
  fi
  if echo "$text" | grep -qE "通过|approve|LGTM"; then
    echo "PASS"; return 0
  fi
  echo "UNKNOWN"; return 0
}

case "${1:-}" in
  init) shift; cmd_init "$@";;
  send) shift; cmd_send "$@";;
  wait) shift; cmd_wait "$@";;
  history) shift; cmd_history "$@";;
  classify) shift; cmd_classify "$@";;
  *) usage; exit 1;;
esac
