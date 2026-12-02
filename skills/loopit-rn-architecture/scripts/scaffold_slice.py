#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path


RESERVED_SLICES = {
    "auth",
    "onboarding",
    "create",
    "feed",
    "profile",
    "search",
    "interaction",
    "im",
    "notification",
    "referral",
    "share",
    "commerce",
}


@dataclass
class GeneratedFile:
    path: Path
    content: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Scaffold a Loopit RN feature slice.")
    parser.add_argument("--repo", default=".", help="Repo root. Defaults to current directory.")
    parser.add_argument("--slice", required=True, dest="slice_name", help="Business slice name, for example create.")
    parser.add_argument("--route", required=True, help="Route file path, for example 'app/(tabs)/create.tsx'.")
    parser.add_argument("--screen", required=True, help="Screen component name, for example CreateScreen.")
    parser.add_argument("--with-data", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--with-store", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--write", action="store_true", help="Actually write files. Default is dry-run.")
    parser.add_argument("--force", action="store_true", help="Overwrite existing files when used with --write.")
    return parser.parse_args()


def pascal_case(value: str) -> str:
    return "".join(part[:1].upper() + part[1:] for part in value.replace("_", "-").split("-") if part)


def camel_case(value: str) -> str:
    pascal = pascal_case(value)
    return pascal[:1].lower() + pascal[1:]


def generated_files(args: argparse.Namespace) -> list[GeneratedFile]:
    slice_name = args.slice_name
    screen = args.screen
    base_name = screen.removesuffix("Screen")
    view_name = f"{base_name}View"
    view_model_name = f"use{base_name}ViewModel"
    store_name = f"use{base_name}Store"
    action_name = f"submit{base_name}"
    draft_type = f"{base_name}Draft"
    result_type = f"{base_name}Result"
    route_path = Path(args.route)

    files = [
        GeneratedFile(
            route_path,
            f'export {{ {screen} as default }} from "@/src/features/{slice_name}";\n',
        ),
        GeneratedFile(
            Path(f"src/features/{slice_name}/index.ts"),
            f'export {{ {screen} }} from "./screen";\n',
        ),
        GeneratedFile(
            Path(f"src/features/{slice_name}/screen.tsx"),
            "\n".join(
                [
                    f'import {{ {view_model_name} }} from "./hooks/{view_model_name}";',
                    f'import {{ {view_name} }} from "./ui/{view_name}";',
                    "",
                    f"export function {screen}() {{",
                    f"  const vm = {view_model_name}();",
                    f"  return <{view_name} {{...vm}} />;",
                    "}",
                    "",
                ]
            ),
        ),
        GeneratedFile(
            Path(f"src/features/{slice_name}/hooks/{view_model_name}.ts"),
            hook_content(args, view_model_name, store_name, action_name),
        ),
        GeneratedFile(
            Path(f"src/features/{slice_name}/service/index.ts"),
            f'export {{ {action_name} }} from "./{action_name}";\n',
        ),
        GeneratedFile(
            Path(f"src/features/{slice_name}/service/{action_name}.ts"),
            service_content(args, action_name, draft_type, result_type, store_name, slice_name),
        ),
        GeneratedFile(
            Path(f"src/features/{slice_name}/ui/{view_name}.tsx"),
            view_content(view_name, draft_type),
        ),
        GeneratedFile(
            Path(f"src/types/{slice_name}.ts"),
            "\n".join(
                [
                    f"export type {draft_type} = {{",
                    "  title: string;",
                    "};",
                    "",
                    f"export type {result_type} = {{",
                    "  id: string;",
                    "};",
                    "",
                ]
            ),
        ),
        GeneratedFile(
            Path(f"src/features/{slice_name}/model/types.ts"),
            f'export type {{ {draft_type}, {result_type} }} from "@/src/types/{slice_name}";\n',
        ),
    ]

    if args.with_data:
        files.extend(
            [
                GeneratedFile(
                    Path(f"src/data/{slice_name}/api/index.ts"),
                    f'export {{ {camel_case(base_name)}Request }} from "./{camel_case(base_name)}Request";\n',
                ),
                GeneratedFile(
                    Path(f"src/data/{slice_name}/api/{camel_case(base_name)}Request.ts"),
                    data_api_content(slice_name, base_name, draft_type, result_type),
                ),
                GeneratedFile(
                    Path(f"src/data/{slice_name}/dto/index.ts"),
                    "\n".join(
                        [
                            f"export type {base_name}RequestDto = {{",
                            "  title: string;",
                            "};",
                            "",
                            f"export type {base_name}ResponseDto = {{",
                            "  id: string;",
                            "};",
                            "",
                        ]
                    ),
                ),
                GeneratedFile(
                    Path(f"src/data/{slice_name}/mapper/index.ts"),
                    mapper_content(slice_name, base_name, draft_type, result_type),
                ),
            ]
        )

    if args.with_store:
        files.append(
            GeneratedFile(
                Path(f"src/store/{store_name}.ts"),
                store_content(slice_name, store_name, draft_type, result_type),
            )
        )

    return files


def hook_content(args: argparse.Namespace, hook_name: str, store_name: str, action_name: str) -> str:
    imports = []
    if args.with_store:
        imports.append(f'import {{ {store_name} }} from "@/src/store/{store_name}";')
    imports.append(f'import {{ {action_name} }} from "../service";')
    body = [
        *imports,
        "",
        f"export function {hook_name}() {{",
    ]
    if args.with_store:
        body.extend(
            [
                f"  const draft = {store_name}((state) => state.draft);",
                f"  const setDraft = {store_name}((state) => state.setDraft);",
                "",
                "  return {",
                "    draft,",
                "    setDraft,",
                f"    onSubmit: () => {action_name}(draft),",
                "  };",
            ]
        )
    else:
        body.extend(
            [
                "  return {",
                f"    onSubmit: () => {action_name}(),",
                "  };",
            ]
        )
    body.extend(["}", ""])
    return "\n".join(body)


def service_content(args: argparse.Namespace, action_name: str, draft_type: str, result_type: str, store_name: str, slice_name: str) -> str:
    lines = [
        f'import type {{ {draft_type}, {result_type} }} from "../model/types";',
    ]
    if args.with_data:
        base_name = draft_type.removesuffix("Draft")
        lines.append(f'import {{ {camel_case(base_name)}Request }} from "@/src/data/{slice_name}/api";')
    if args.with_store:
        lines.append(f'import {{ {store_name} }} from "@/src/store/{store_name}";')
    lines.extend(["", f"export async function {action_name}(draft: {draft_type}): Promise<{result_type}> {{"])
    if args.with_data:
        base_name = draft_type.removesuffix("Draft")
        lines.append(f"  const result = await {camel_case(base_name)}Request(draft);")
    else:
        lines.append('  const result = { id: "TODO" };')
    if args.with_store:
        lines.append(f"  {store_name}.getState().markSubmitted(result);")
    lines.extend(["  return result;", "}", ""])
    return "\n".join(lines)


def view_content(view_name: str, draft_type: str) -> str:
    return "\n".join(
        [
            'import { Button, Text, TextInput, View } from "react-native";',
            f'import type {{ {draft_type} }} from "../model/types";',
            "",
            "type Props = {",
            f"  draft: {draft_type};",
            f"  setDraft: (draft: {draft_type}) => void;",
            "  onSubmit: () => void;",
            "};",
            "",
            f"export function {view_name}({{ draft, setDraft, onSubmit }}: Props) {{",
            "  return (",
            "    <View>",
            '      <Text>Create</Text>',
            "      <TextInput",
            "        value={draft.title}",
            '        placeholder="Title"',
            "        onChangeText={(title) => setDraft({ ...draft, title })}",
            "      />",
            '      <Button title="Submit" onPress={onSubmit} />',
            "    </View>",
            "  );",
            "}",
            "",
        ]
    )


def data_api_content(slice_name: str, base_name: str, draft_type: str, result_type: str) -> str:
    request_name = f"{camel_case(base_name)}Request"
    return "\n".join(
        [
            f'import type {{ {draft_type}, {result_type} }} from "@/src/types/{slice_name}";',
            'import { fromResponseDto, toRequestDto } from "../mapper";',
            "",
            f"export async function {request_name}(draft: {draft_type}): Promise<{result_type}> {{",
            "  const dto = toRequestDto(draft);",
            "  void dto;",
            "  // TODO: call the repo-native request client here.",
            '  return fromResponseDto({ id: "TODO" });',
            "}",
            "",
        ]
    )


def mapper_content(slice_name: str, base_name: str, draft_type: str, result_type: str) -> str:
    return "\n".join(
        [
            f'import type {{ {draft_type}, {result_type} }} from "@/src/types/{slice_name}";',
            f'import type {{ {base_name}RequestDto, {base_name}ResponseDto }} from "../dto";',
            "",
            f"export function toRequestDto(draft: {draft_type}): {base_name}RequestDto {{",
            "  return {",
            "    title: draft.title,",
            "  };",
            "}",
            "",
            f"export function fromResponseDto(dto: {base_name}ResponseDto): {result_type} {{",
            "  return {",
            "    id: dto.id,",
            "  };",
            "}",
            "",
        ]
    )


def store_content(slice_name: str, store_name: str, draft_type: str, result_type: str) -> str:
    return "\n".join(
        [
            'import { create } from "zustand";',
            f'import type {{ {draft_type}, {result_type} }} from "@/src/types/{slice_name}";',
            "",
            "type State = {",
            f"  draft: {draft_type};",
            f"  lastSubmitted: {result_type} | null;",
            f"  setDraft: (draft: {draft_type}) => void;",
            f"  markSubmitted: (result: {result_type}) => void;",
            "};",
            "",
            f"export const {store_name} = create<State>((set) => ({{",
            '  draft: { title: "" },',
            "  lastSubmitted: null,",
            "  setDraft: (draft) => set({ draft }),",
            "  markSubmitted: (lastSubmitted) => set({ lastSubmitted }),",
            "}));",
            "",
        ]
    )


def validate_args(args: argparse.Namespace) -> int:
    if args.slice_name not in RESERVED_SLICES:
        print(
            f"warning: slice '{args.slice_name}' is not in reserved slice list. "
            "Use references/slices.md unless this is intentional.",
            file=sys.stderr,
        )
    if not args.screen.endswith("Screen"):
        print("warning: screen name should usually end with Screen.", file=sys.stderr)
    return 0


def main() -> int:
    args = parse_args()
    validate_args(args)
    repo = Path(args.repo).resolve()
    files = generated_files(args)

    existing = [item.path for item in files if (repo / item.path).exists()]
    print("PLAN")
    for item in files:
        status = "exists" if (repo / item.path).exists() else "new"
        print(f"{status}\t{item.path.as_posix()}")

    if not args.write:
        print("\nDry run only. Re-run with --write to create files.")
        return 0

    if existing and not args.force:
        print("\nRefusing to overwrite existing files without --force:", file=sys.stderr)
        for path in existing:
            print(f"  {path.as_posix()}", file=sys.stderr)
        return 1

    for item in files:
        target = repo / item.path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(item.content, encoding="utf-8")

    print("\nWrote files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
