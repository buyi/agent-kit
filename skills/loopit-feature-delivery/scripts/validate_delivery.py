#!/usr/bin/env python3
"""Validate declared delivery coverage and hashes, not semantic/device authenticity."""
import argparse
import hashlib
import json
from pathlib import Path
import sys


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate(data, root, contract):
    require(data.get("schema") == "loopit-delivery/1", "wrong schema")
    require(data.get("goal") == contract.get("goal") and bool(data.get("goal")), "original goal mismatch")
    require(bool(data.get("build")), "current installed build identity required")
    requirements = index(data.get("requirements", []), "requirements")
    expected = contract.get("requirements", [])
    require(bool(expected) and len(expected) == len(set(expected)), "original requirement IDs required")
    require(set(requirements) == set(expected), "original requirements changed or missing")
    platforms = data.get("platforms", [])
    require(bool(platforms) and len(platforms) == len(set(platforms)) and set(platforms) <= {"ios", "android"}, "invalid platforms")
    require(set(platforms) == set(contract.get("platforms", [])), "requested platforms changed")
    refs = []

    def ref(item):
        value = item["ref"]
        name = value["path"]
        require(isinstance(name, str) and bool(name) and not Path(name).is_absolute(), "relative evidence path required")
        path = (root / name).resolve(strict=True)
        require(path.is_relative_to(root) and path.is_file() and path.stat().st_size > 0, "invalid evidence file")
        with path.open("rb") as stream:
            sha = hashlib.file_digest(stream, "sha256").hexdigest()
        require(sha == value.get("sha256"), "evidence hash changed: " + name)
        refs.append(name)

    def coverage(items, target, field):
        covered = set()
        for item in items:
            values = item.get(field, [])
            require(bool(values) and set(values) <= set(target), "unknown or empty " + field)
            covered.update(values)
        require(covered == set(target), "incomplete " + field + " coverage")

    sources = index(data.get("sources", []), "sources")
    require(any(s.get("kind") == "feishu" for s in sources.values()), "Feishu source required")
    require(any(s.get("kind") == "h5" for s in sources.values()), "H5 source required")
    for source in sources.values():
        require(bool(source.get("url")) and bool(source.get("version")), "source URL/version required")
        ref(source)
    interactions = index(data.get("interactions", []), "interactions")
    coverage(interactions.values(), requirements, "requirements")
    specs = index(data.get("specs", []), "specs")
    coverage(specs.values(), requirements, "requirements")
    coverage(specs.values(), interactions, "interactions")
    changes = index(data.get("implementation", []), "implementation")
    coverage(changes.values(), specs, "specs")
    for item in [*interactions.values(), *specs.values(), *changes.values()]:
        ref(item)
    cases = data.get("cases", [])
    expected_cases = {(item["id"], item["platform"]) for item in contract.get("cases", [])}
    actual_cases = [(item["id"], item["platform"]) for item in cases]
    require(bool(expected_cases) and len(expected_cases) == len(contract["cases"]), "original case matrix required")
    require(len(actual_cases) == len(set(actual_cases)) and set(actual_cases) == expected_cases, "original cases changed or missing")
    for case in cases:
        require(case["platform"] in platforms and case.get("status") == "pass", "case is not a requested-platform pass")
        require(case.get("deviceKind") == "physical" and case.get("build") == data["build"], "physical current-build evidence required")
        ref(case)
    for platform in platforms:
        coverage([case for case in cases if case["platform"] == platform], requirements, "requirements")
    reviews = index(data.get("reviews", []), "reviews")
    for review in reviews.values():
        require(review.get("verdict") == "pass" and bool(review.get("rationale")), "semantic review required")
        ref(review)
    return {"status": "pass", "requirements": len(requirements), "cases": len(cases),
        "files": sorted(set(refs)), "scope": "declared coverage and evidence hashes; authenticity and semantics require review"}


def index(items, label):
    require(isinstance(items, list) and bool(items), label + " required")
    require(all(isinstance(item.get("id"), str) and bool(item["id"]) for item in items), label + " IDs required")
    result = {item["id"]: item for item in items}
    require(len(result) == len(items), "duplicate " + label + " ID")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--contract", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = validate(json.loads(args.manifest.read_text()), args.manifest.resolve().parent,
            json.loads(args.contract.read_text()))
        print(json.dumps(result))
        return 0
    except (ValueError, OSError, KeyError, TypeError) as error:
        print(json.dumps({"status": "fail", "reason": str(error)}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
