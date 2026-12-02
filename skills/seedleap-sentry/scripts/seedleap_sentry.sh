#!/usr/bin/env bash
set -euo pipefail

HOST="${SENTRY_HOST:-${SENTRY_URL:-https://sentry-1.sddev.org}}"
ORG="${SENTRY_ORG:-seedleap}"
PROJECT="${SENTRY_PROJECT:-loopit-mobile}"
ENVIRONMENT="${SENTRY_ENVIRONMENT:-production}"

export SENTRY_HOST="$HOST"
export SENTRY_URL="$HOST"
export SENTRY_FORCE_ENV_TOKEN="${SENTRY_FORCE_ENV_TOKEN:-1}"

usage() {
  cat <<'USAGE'
Usage:
  seedleap_sentry.sh status
  seedleap_sentry.sh projects
  seedleap_sentry.sh issues [period] [limit] [query]
  seedleap_sentry.sh issue ISSUE_SHORT_ID
  seedleap_sentry.sh events ISSUE_SHORT_ID [limit]
  seedleap_sentry.sh event EVENT_ID

Defaults:
  host=https://sentry-1.sddev.org
  org=seedleap
  project=loopit-mobile
  environment=production
  period=24h
  limit=20
USAGE
}

cmd="${1:-}"
case "$cmd" in
  status)
    sentry auth status
    ;;
  projects)
    sentry project list "$ORG" --json
    ;;
  issues)
    period="${2:-24h}"
    limit="${3:-20}"
    query="${4:-is:unresolved environment:${ENVIRONMENT}}"
    sentry issue list "$ORG/$PROJECT" \
      --query "$query" \
      --period "$period" \
      --limit "$limit" \
      --json
    ;;
  issue)
    issue_id="${2:-}"
    if [[ -z "$issue_id" ]]; then
      usage
      exit 2
    fi
    sentry issue view "$issue_id" --json
    ;;
  events)
    issue_id="${2:-}"
    limit="${3:-20}"
    if [[ -z "$issue_id" ]]; then
      usage
      exit 2
    fi
    sentry issue events "$issue_id" --limit "$limit" --json
    ;;
  event)
    event_id="${2:-}"
    if [[ -z "$event_id" ]]; then
      usage
      exit 2
    fi
    sentry event view "$ORG/$PROJECT/$event_id" --json
    ;;
  *)
    usage
    exit 2
    ;;
esac
