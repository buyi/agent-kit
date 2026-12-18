#!/usr/bin/env bash
# From agent-kit, run ./projects/giddy/install.sh /path/to/Giddy to install or refresh.
set -euo pipefail

root="$(git -C "${1:-.}" rev-parse --show-toplevel)"
src="$(cd "$(dirname "$0")" && pwd)/skills/giddy-android-loop/SKILL.md"
cd "$root"
if [[ ! -f apps/mobile2/bin/giddy || ! -f apps/mobile2/android/settings.gradle.kts ]]; then
  echo "Expected a Giddy checkout. Pass its path as the first argument." >&2
  exit 1
fi

# Both clients discover regular files. agy can skip symlinks to external skills.
dir=.agents/skills/giddy-android-loop
dest="$dir/SKILL.md"
for part in .agents .agents/skills "$dir" "$dest"; do
  if [[ -L "$part" ]]; then
    echo "Refusing to install through symlink $part" >&2
    exit 1
  fi
done
if [[ -n "$(git ls-files -- "$dir")" ]]; then
  echo "Refusing to shadow a tracked skill in $dir" >&2
  exit 1
fi

exclude="$(git rev-parse --git-path info/exclude)"
stamp="$(git rev-parse --git-path giddy-android-loop.hash)"
if [[ -e "$dest" && ! -f "$dest" ]]; then
  echo "Expected a regular file at $dest" >&2
  exit 1
fi
if ! cmp -s "$src" "$dest"; then
  if [[ -e "$dest" && ( ! -f "$stamp" || "$(git hash-object --no-filters "$dest")" != "$(cat "$stamp")" ) ]]; then
    echo "Local skill differs. Compare $dest with $src before reinstalling." >&2
    exit 1
  fi
  mkdir -p "$dir"
  tmp="$(mktemp "$dir/.install.XXXXXX")"
  trap 'rm -f "$tmp"' EXIT
  cp "$src" "$tmp"
  mv "$tmp" "$dest"
fi
if ! git check-ignore -q "$dest"; then
  mkdir -p "$(dirname "$exclude")"
  printf '\n/%s/\n' "$dir" >> "$exclude"
fi
git hash-object --no-filters "$src" > "$stamp"
echo "Installed giddy-android-loop for Codex and agy in $root"
