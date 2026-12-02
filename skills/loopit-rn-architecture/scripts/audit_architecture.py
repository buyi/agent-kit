#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable


SOURCE_EXTS = {".ts", ".tsx", ".js", ".jsx"}
SKIP_DIRS = {
    ".git",
    ".expo",
    ".turbo",
    "node_modules",
    "android",
    "ios",
    "build",
    "dist",
    "coverage",
}

IMPORT_PATTERNS = [
    re.compile(r"""^\s*import\s+(?:type\s+)?[\s\S]*?\s+from\s+["']([^"']+)["']"""),
    re.compile(r"""^\s*export\s+[\s\S]*?\s+from\s+["']([^"']+)["']"""),
    re.compile(r"""require\(\s*["']([^"']+)["']\s*\)"""),
    re.compile(r"""import\(\s*["']([^"']+)["']\s*\)"""),
]


@dataclass
class Endpoint:
    path: str
    layer: str
    slice: str | None


@dataclass
class Edge:
    source: str
    line: int
    specifier: str
    target: str
    source_layer: str
    target_layer: str
    source_slice: str | None
    target_slice: str | None
    status: str
    reason: str
    blame: dict[str, str] | None = None


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Audit Loopit RN layer dependencies.")
    parser.add_argument("--repo", default=".", help="Repo root. Defaults to current directory.")
    parser.add_argument("--only", action="append", default=[], help="Limit source files to this relative path prefix. Can repeat.")
    parser.add_argument("--sample", type=int, default=20, help="Number of violations to print. Use 0 for all.")
    parser.add_argument("--format", choices=("text", "json", "tsv"), default="text")
    parser.add_argument("--blame", action="store_true", help="Attach git blame author/commit for violation lines.")
    parser.add_argument("--include-legacy", action="store_true", help="Treat legacy/unclassified source paths as checked edges.")
    parser.add_argument("--fail-on-violation", action="store_true", help="Exit 1 when violations exist.")
    return parser.parse_args()


def relpath(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def iter_source_files(root: Path, only: list[str]) -> Iterable[Path]:
    roots = [root / prefix for prefix in only] if only else [root / "app", root / "src", root / "modules"]
    for start in roots:
        if not start.exists():
            continue
        if start.is_file():
            if start.suffix in SOURCE_EXTS:
                yield start
            continue
        for path in start.rglob("*"):
            if path.suffix not in SOURCE_EXTS:
                continue
            if any(part in SKIP_DIRS for part in path.parts):
                continue
            yield path


def imports_in_file(path: Path) -> Iterable[tuple[int, str]]:
    try:
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return

    pending = ""
    pending_line = 0
    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped.startswith("import ") or stripped.startswith("export "):
            pending = line
            pending_line = idx
            if ";" not in line and " from " not in line:
                continue
        elif pending:
            pending += " " + line
            if ";" not in line and " from " not in line:
                continue
        else:
            pending = line
            pending_line = idx

        for pattern in IMPORT_PATTERNS:
            match = pattern.search(pending)
            if match:
                yield pending_line, match.group(1)
        pending = ""
        pending_line = 0


def resolve_internal(root: Path, source: Path, specifier: str) -> str | None:
    if specifier.startswith("@/"):
        return normalize_candidate(specifier[2:])
    if specifier.startswith("~/"):
        return normalize_candidate(specifier[2:])
    if specifier.startswith("./") or specifier.startswith("../"):
        candidate = source.parent.joinpath(specifier)
        try:
            return relpath(candidate, root)
        except ValueError:
            return None
    return None


def normalize_candidate(value: str) -> str:
    return value.replace("\\", "/").lstrip("/")


def classify(path: str) -> Endpoint:
    parts = path.split("/")
    if path.startswith("app/"):
        return Endpoint(path, "route", route_slice(path))
    if path.startswith("src/features/") and len(parts) >= 3:
        return Endpoint(path, "feature", parts[2])
    if path.startswith("src/data/") and len(parts) >= 3:
        return Endpoint(path, "data", parts[2])
    if path.startswith("src/store/"):
        return Endpoint(path, "store", None)
    if path.startswith("src/components/common/"):
        return Endpoint(path, "shared-ui", None)
    if path.startswith("src/components/"):
        return Endpoint(path, "legacy-ui", parts[2] if len(parts) >= 3 else None)
    if path.startswith("src/types/") or path.startswith("src/domain/"):
        return Endpoint(path, "domain", parts[2] if len(parts) >= 3 else None)
    if path.startswith("src/core/"):
        return Endpoint(path, "core", parts[2] if len(parts) >= 3 else None)
    if path.startswith("modules/"):
        return Endpoint(path, "native", parts[1] if len(parts) >= 2 else None)
    return Endpoint(path, "legacy", parts[1] if len(parts) >= 2 else None)


def route_slice(path: str) -> str | None:
    if path.startswith("app/(auth)/") or path.startswith("app/login-entry"):
        return "auth"
    if path.startswith("app/register/") or path.startswith("app/onboarding/"):
        return "onboarding"
    if path.startswith("app/(tabs)/create") or path.startswith("app/create-edit") or path.startswith("app/(tabs)/drafts"):
        return "create"
    if path.startswith("app/discover") or path.startswith("app/feed"):
        return "feed"
    if path.startswith("app/profile") or path.startswith("app/user/"):
        return "profile"
    if path.startswith("app/search"):
        return "search"
    if path.startswith("app/im"):
        return "im"
    if path.startswith("app/notifications"):
        return "notification"
    if path.startswith("app/invite") or path.startswith("app/open/invite"):
        return "referral"
    if path.startswith("app/share"):
        return "share"
    if path.startswith("app/credits"):
        return "commerce"
    return None


def judge(source: Endpoint, target: Endpoint, include_legacy: bool) -> tuple[str, str]:
    if source.layer == "legacy" and not include_legacy:
        return "unchecked", "legacy source path"
    if target.layer == "legacy" and not include_legacy:
        return "unchecked", "legacy target path"
    if source.layer == "legacy-ui" and not include_legacy:
        return "unchecked", "legacy UI path outside src/components/common"
    if target.layer == "legacy-ui" and not include_legacy:
        return "unchecked", "legacy UI path outside src/components/common"

    if source.layer == "domain":
        if target.layer == "domain" and same_or_empty_slice(source, target):
            return "ok", "domain-to-domain pure dependency"
        return "violation", "domain must not depend on services, APIs, stores, UI, features, routes, or native modules"

    if source.layer == "core":
        if target.layer == "core":
            return "ok", "core-to-core dependency"
        return "violation", "core must stay business-free"

    if source.layer == "data":
        if target.layer in {"domain", "core"}:
            return "ok", "data may depend on domain/core"
        if target.layer == "data" and same_or_empty_slice(source, target):
            return "ok", "data may use same-slice data helpers"
        return "violation", "data must not depend on UI, store, route, feature, native, or another data slice"

    if source.layer == "store":
        if target.layer in {"domain", "core"}:
            return "ok", "store may depend on domain/core"
        return "violation", "store is SSOT and must not call data, feature, UI, route, native, or another store"

    if source.layer == "shared-ui":
        if target.layer in {"core", "shared-ui"}:
            return "ok", "shared UI may depend on core/shared UI"
        return "violation", "shared UI must be business-free and receive props/callbacks only"

    if source.layer == "route":
        if target.layer in {"feature", "core", "shared-ui", "route"}:
            return "ok", "route shell dependency"
        return "violation", "route must stay thin and should enter feature screens, not data/store/native/domain directly"

    if source.layer == "feature":
        if target.layer == "feature":
            if same_or_empty_slice(source, target):
                return "ok", "same-slice feature dependency"
            return "violation", "feature slices must not import other feature slices directly"
        if target.layer in {"data", "store", "shared-ui", "core", "domain"}:
            return "ok", "feature may orchestrate support layers"
        return "violation", "feature must not depend on routes, native modules, or legacy UI directly"

    if source.layer == "native":
        return "unchecked", "native implementation is outside RN import-layer audit"

    return "unchecked", "unclassified edge"


def same_or_empty_slice(source: Endpoint, target: Endpoint) -> bool:
    return not source.slice or not target.slice or source.slice == target.slice


def blame_line(root: Path, rel: str, line: int) -> dict[str, str] | None:
    cmd = ["git", "-C", str(root), "blame", "--line-porcelain", f"-L{line},{line}", "--", rel]
    try:
        output = subprocess.check_output(cmd, text=True, stderr=subprocess.DEVNULL)
    except Exception:
        return None
    data: dict[str, str] = {}
    first = output.splitlines()[0].split()
    if first:
        data["commit"] = first[0]
    for item in output.splitlines():
        if item.startswith("author "):
            data["author"] = item.removeprefix("author ")
        elif item.startswith("author-mail "):
            data["author_mail"] = item.removeprefix("author-mail ")
        elif item.startswith("summary "):
            data["summary"] = item.removeprefix("summary ")
    return data


def collect(root: Path, args: argparse.Namespace) -> list[Edge]:
    edges: list[Edge] = []
    for source_path in iter_source_files(root, args.only):
        source_rel = relpath(source_path, root)
        source_ep = classify(source_rel)
        for line, specifier in imports_in_file(source_path):
            target_rel = resolve_internal(root, source_path, specifier)
            if not target_rel:
                continue
            target_ep = classify(target_rel)
            status, reason = judge(source_ep, target_ep, args.include_legacy)
            edge = Edge(
                source=source_rel,
                line=line,
                specifier=specifier,
                target=target_rel,
                source_layer=source_ep.layer,
                target_layer=target_ep.layer,
                source_slice=source_ep.slice,
                target_slice=target_ep.slice,
                status=status,
                reason=reason,
            )
            if args.blame and status == "violation":
                edge.blame = blame_line(root, source_rel, line)
            edges.append(edge)
    return edges


def summary(edges: list[Edge]) -> dict[str, int]:
    return {
        "internal_edges": len(edges),
        "checked_edges": sum(1 for edge in edges if edge.status != "unchecked"),
        "ok_edges": sum(1 for edge in edges if edge.status == "ok"),
        "violations": sum(1 for edge in edges if edge.status == "violation"),
        "unchecked_edges": sum(1 for edge in edges if edge.status == "unchecked"),
    }


def selected_violations(edges: list[Edge], sample: int) -> list[Edge]:
    violations = [edge for edge in edges if edge.status == "violation"]
    if sample == 0:
        return violations
    return violations[:sample]


def print_text(edges: list[Edge], args: argparse.Namespace) -> None:
    stats = summary(edges)
    print("SUMMARY")
    for key, value in stats.items():
        print(f"{key}: {value}")
    print()
    print("VIOLATIONS")
    for edge in selected_violations(edges, args.sample):
        blame = ""
        if edge.blame:
            author = edge.blame.get("author", "")
            commit = edge.blame.get("commit", "")[:12]
            blame = f" | blame={author} {commit}".rstrip()
        print(
            f"{edge.source}:{edge.line}\t"
            f"{edge.source_layer}->{edge.target_layer}\t"
            f"{edge.specifier}\t"
            f"{edge.reason}"
            f"{blame}"
        )


def print_tsv(edges: list[Edge], args: argparse.Namespace) -> None:
    print("source\tline\tsource_layer\ttarget_layer\tspecifier\treason\tblame_author\tblame_commit")
    for edge in selected_violations(edges, args.sample):
        author = edge.blame.get("author", "") if edge.blame else ""
        commit = edge.blame.get("commit", "") if edge.blame else ""
        print(
            f"{edge.source}\t{edge.line}\t{edge.source_layer}\t{edge.target_layer}\t"
            f"{edge.specifier}\t{edge.reason}\t{author}\t{commit}"
        )


def main() -> int:
    args = parse_args()
    root = Path(args.repo).resolve()
    if not root.exists():
        print(f"Repo not found: {root}", file=sys.stderr)
        return 2

    edges = collect(root, args)
    if args.format == "json":
        payload = {
            "summary": summary(edges),
            "violations": [asdict(edge) for edge in selected_violations(edges, args.sample)],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    elif args.format == "tsv":
        print_tsv(edges, args)
    else:
        print_text(edges, args)

    if args.fail_on_violation and summary(edges)["violations"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
