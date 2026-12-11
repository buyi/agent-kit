#!/usr/bin/env python3
"""Inventory installed Claude workflows and create provenance-checked Codex adapters.

Run with `uv run --with pyyaml python sync.py --baseline <skills-list.json>`.
No source workflow, hook, shell expansion or plugin server is executed.
"""
from __future__ import annotations
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import tempfile
import os
import yaml

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT.parent
HOME = Path.home()
REPOSITORY = HOME / 'yongyue/leap_loopit_rn'
ORIGINS = [HOME / '.agents/skills', HOME / '.codex/skills', HOME / '.claude/skills']
MIGRATION = 'claude-command-adapter/1'


def digest(content):
    return hashlib.sha256(content).hexdigest()


def parse_frontmatter(text):
    if text.startswith('---\n'):
        pieces = text.split('---', 2)
        if len(pieces) == 3:
            try:
                value = yaml.safe_load(pieces[1])
                return value if isinstance(value, dict) else {}, pieces[2].strip()
            except yaml.YAMLError:
                return {}, text
    return {}, text


def read_json(path, default):
    return json.loads(path.read_text()) if path.is_file() else default


def generated(path):
    value = read_json(path.parent / '.source.json', {})
    return value.get('format') == MIGRATION or path.parent.resolve() == ROOT


def discover(home=HOME, repository=REPOSITORY):
    claude = home / '.claude'
    enabled = read_json(claude / 'settings.json', {}).get('enabledPlugins', {})
    installed = read_json(claude / 'plugins/installed_plugins.json', {}).get('plugins', {})
    roots = [
        ('personal-commands', claude / 'commands', 'command', None, None),
        ('personal-skills', claude / 'skills', 'skill', None, None),
        ('loopit-commands', repository / '.claude/commands', 'command', str(repository), None),
        ('loopit-skills', repository / '.claude/skills', 'skill', str(repository), None),
    ]
    plugins = []
    for plugin, entries in installed.items():
        if not enabled.get(plugin, False):
            continue
        for entry in entries:
            base = Path(entry['installPath'])
            manifest = read_json(base / '.claude-plugin/plugin.json', {})
            plugin_row = {'name': plugin, 'path': str(base), 'source_exists': base.is_dir(), 'entries': 0,
                          'has_hooks': (base / 'hooks').is_dir() or bool(manifest.get('hooks')),
                          'has_mcp': bool(manifest.get('mcpServers')) or (base / '.mcp.json').exists(),
                          'has_lsp': bool(manifest.get('lspServers')) or (base / '.lsp.json').exists()}
            plugins.append(plugin_row)
            for kind, key in [('command', 'commands'), ('skill', 'skills')]:
                paths = manifest.get(key, [f'./{key}'])
                if isinstance(paths, str):
                    paths = [paths]
                if not isinstance(paths, list):
                    paths = [f'./{key}']
                for path in paths:
                    if isinstance(path, str):
                        roots.append((f'{plugin}/{key}', base / path, kind, entry.get('projectPath'), str(base)))
    entries, seen = [], set()
    for source, root, kind, repository_path, plugin_root in roots:
        if not root.is_dir():
            continue
        if kind == 'command':
            files = sorted(root.rglob('*.md'))
        else:
            files = []
            for child in sorted(root.iterdir()):
                if child.name.startswith('.'):
                    continue
                if (child / 'SKILL.md').is_file():
                    files.append(child / 'SKILL.md')
                elif child.is_dir():
                    files.extend(sorted(child.rglob('SKILL.md')))
        for path in files:
            key = (source, str(path))
            if key in seen or generated(path):
                continue
            seen.add(key)
            raw = path.read_bytes()
            text = raw.decode('utf8', errors='replace')
            metadata, body = parse_frontmatter(text)
            local = str(path.relative_to(root))
            relative = local.removesuffix('/SKILL.md') if kind == 'skill' else local.removesuffix('.md')
            source_name = str(metadata.get('name') or relative.split('/')[-1])
            namespace = source.split('@')[0] if '@' in source else ''
            invocation = relative.replace('/', ':')
            if namespace:
                invocation = namespace + ':' + invocation
            description = str(metadata.get('description') or next((line.lstrip('# ').strip() for line in body.splitlines() if line.strip()), relative))
            entry = {'source': source, 'kind': kind, 'path': str(path), 'realpath': str(path.resolve()),
                     'relative': relative, 'source_name': source_name, 'original': '/' + invocation,
                     'description': description, 'metadata': metadata, 'sha256': digest(raw),
                     'repository': repository_path, 'plugin_root': plugin_root,
                     'source_base': str(path.parent), 'body': text, 'raw': raw}
            entries.append(entry)
            if plugin_root:
                next(p for p in plugins if p['path'] == plugin_root)['entries'] += 1
    return entries, plugins


def slug(text):
    result = re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')
    return result if len(result) <= 63 else result[:54].rstrip('-') + '-' + digest(text.encode())[:8]


def alias(entry):
    source = entry['source']
    prefix = source.split('@')[0] if '@' in source else ('loopit' if source.startswith('loopit') else '')
    prefix = {'everything-claude-code': 'ecc', 'superpowers-developing-for-claude-code': 'superpowers-claude',
              'commit-commands': 'git'}.get(prefix, prefix)
    relative = entry['relative'].replace('/', '-')
    if '/synced/' in entry['path']:
        relative = 'synced-' + entry['source_name']
    if prefix == 'loopit' and relative.startswith('loopit-'):
        relative = relative.removeprefix('loopit-')
    if prefix == 'figma' and relative.startswith('figma-'):
        relative = relative.removeprefix('figma-')
    name = 'cc-' + (prefix + '-' if prefix else '') + relative
    if entry['kind'] == 'skill' and source == 'personal-skills' and entry['relative'].startswith('buyi/'):
        name += '-guide'
    return slug(name)


EQUIVALENTS = {'docx': 'documents:documents', 'pdf': 'pdf:pdf', 'pptx': 'presentations:Presentations',
              'xlsx': 'spreadsheets:Spreadsheets', 'skill-creator': 'skill-creator',
              'grill-me': 'grill-me', 'grilling': 'grill-me'}
COMMAND_EQUIVALENTS = {'opsx/apply': 'openspec-apply-change', 'opsx/archive': 'openspec-archive-change',
                      'opsx/explore': 'openspec-explore', 'opsx/propose': 'openspec-propose',
                      'opsx/sync': 'openspec-sync-specs', 'opsx/update': 'openspec-update-change',
                      'trellis/continue': 'trellis-continue', 'trellis/finish-work': 'trellis-finish-work'}


def classify(entry, existing):
    by_path = {str(Path(s['path']).resolve()): s for s in existing}
    by_name = {s['name']: s for s in existing}
    target = by_path.get(entry['realpath'])
    reason = 'same_source'
    if not target and entry['kind'] == 'skill':
        target = by_name.get(entry['source_name'])
        reason = 'existing_platform_version'
        if not target and entry['source_name'] in EQUIVALENTS:
            target = by_name.get(EQUIVALENTS[entry['source_name']])
            reason = 'existing_equivalent'
    if not target and entry['source'] == 'loopit-commands':
        target = by_name.get(COMMAND_EQUIVALENTS.get(entry['relative']))
        reason = 'existing_command_equivalent'
    if not target and entry['source'] == 'personal-commands' and entry['relative'] == 'buyi/figma-mcp-restore':
        target = by_name.get('figma-mcp-restore')
        reason = 'existing_command_equivalent'
    if target:
        return {'status': 'existing', 'reason': reason, 'target_name': target['name'], 'target_path': target['path'], 'dependencies': [], 'blockers': []}
    if 'ralph-wiggum@' in entry['source']:
        return {'status': 'unsupported', 'reason': 'claude_stop_hook', 'target_name': None, 'target_path': None,
                'dependencies': ['Claude Code Stop hook'], 'blockers': ['原循环依赖 Claude Stop hook；不在 Codex 中创建或删除 .claude/ralph-loop.local.md。持久任务应另按 Codex Goal 能力设计。']}
    text = entry['body']
    if re.search(r'(?:sk-(?:proj-|ant-)[A-Za-z0-9_-]{24,}|gh[pousr]_[A-Za-z0-9]{30,}|AKIA[0-9A-Z]{16}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)', text):
        return {'status': 'unsupported', 'reason': 'secret_review', 'target_name': None, 'target_path': None,
                'dependencies': [], 'blockers': ['来源命中凭据扫描；未复制内容，需要先人工脱敏。']}
    dependencies = []
    markers = set(re.findall(r'mcp__[A-Za-z0-9_-]+__[A-Za-z0-9_-]+', text))
    if any('figma' in name for name in markers) or entry['source'].startswith('figma@'):
        dependencies.append('Figma MCP/plugin connection')
    if any('chrome' in name for name in markers):
        dependencies.append('Chrome browser provider; map its real current API before use')
    if any('episodic' in name for name in markers) or entry['source'].startswith('episodic-memory@'):
        dependencies.append('episodic-memory MCP service')
    if any('memory__' in name for name in markers):
        dependencies.append('compatible memory tool')
    if entry['source_name'] == 'google-workspace':
        dependencies.append('Google Workspace connector or reviewed local CLI')
    if entry['source'].startswith('codex@'):
        dependencies.append('original codex-companion CLI scripts; Claude-only gate flags do not port')
    name = alias(entry)
    return {'status': 'adapter_dependency' if dependencies else 'adapter', 'reason': 'codex_adapter',
            'target_name': name, 'target_path': str(SHARED / name / 'SKILL.md'),
            'dependencies': dependencies, 'blockers': []}


def replace_file(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, str):
        content = content.encode()
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
        output.write(content)
        temporary = Path(output.name)
    os.replace(temporary, path)


def write_adapter(entry, mode):
    target = Path(entry['target_path']).parent
    name = entry['target_name']
    summary = re.sub(r'\s+', ' ', entry['description']).replace('<', '(').replace('>', ')')[:720]
    scope = '仅在 Loopit 项目中使用。' if entry['repository'] else ''
    meta = {'name': name, 'description': f"Claude 命令 {entry['original']} 的 Codex 兼容入口。{scope}{summary}"}
    intro = f"# {entry['original']} → {name}\n\n"
    intro += f"1. 先执行只读检查：`python3 {ROOT}/scripts/catalog.py check {name} --cwd <当前工作目录>`。检查失败先解决来源/作用域问题，不执行原脚本。\n"
    intro += f"2. 读取 [{ROOT}/references/runtime.md]({ROOT}/references/runtime.md)，按其工具映射、参数和失败处理规则解释来源。\n"
    if entry['dependencies']:
        intro += '3. 先确认实际依赖：' + '；'.join(entry['dependencies']) + '。缺失时报告阻塞，不把该入口的存在说成工具已连接。\n'
    intro += '4. 读取 [来源快照](references/claude-source.md)，按本轮用户请求执行。原文相对引用的起点是 `' + entry['source_base'] + '`。\n'
    if entry['repository']:
        intro += f"\n项目范围：`{entry['repository']}` 及经核实属于它的 Git worktree。\n"
    if entry['plugin_root']:
        intro += f"\n原插件根目录：`{entry['plugin_root']}`。需要 named agent 时先检查此目录的 `agents/` 是否有对应提示词；它不代表 Codex 已注册同名 agent。\n"
    intro += '\n本入口只适配工作流文本。完整业务流程未在安装时执行；当前会话授权和仓库规则优先。\n'
    replace_file(target / 'SKILL.md', '---\n' + yaml.safe_dump(meta, allow_unicode=True, sort_keys=False, width=1000) + '---\n\n' + intro)
    replace_file(target / 'references/claude-source.md', entry['raw'])
    policy = mode != 'manual' and entry['kind'] != 'command' and entry['metadata'].get('disable-model-invocation') is not True
    ui = {'interface': {'display_name': entry['original'], 'short_description': (f"Claude 兼容入口：{summary}")[:64]},
          'policy': {'allow_implicit_invocation': policy}}
    replace_file(target / 'agents/openai.yaml', yaml.safe_dump(ui, allow_unicode=True, sort_keys=False, width=1000))
    provenance = {k: v for k, v in entry.items() if k not in ('raw', 'body', 'metadata')}
    provenance['format'] = MIGRATION
    replace_file(target / '.source.json', json.dumps(provenance, ensure_ascii=False, indent=2) + '\n')
    for root in ORIGINS:
        destination = root / name
        root.mkdir(parents=True, exist_ok=True)
        if not destination.exists() and not destination.is_symlink():
            destination.symlink_to(target, target_is_directory=True)


def plan(baseline, mode):
    existing = [s for row in baseline['result']['data'] for s in row['skills']]
    entries, plugins = discover()
    targets = {}
    for entry in entries:
        entry.update(classify(entry, existing))
        if entry['status'].startswith('adapter'):
            name = entry['target_name']
            if name in targets and targets[name] != entry['path']:
                name = slug(name + '-' + digest(entry['path'].encode())[:8])
                entry['target_name'] = name
                entry['target_path'] = str(SHARED / name / 'SKILL.md')
            targets[name] = entry['path']
            entry['snapshot'] = str(Path(entry['target_path']).parent / 'references/claude-source.md')
    return entries, plugins


def preflight(entries):
    for entry in entries:
        if not entry['status'].startswith('adapter'):
            continue
        target = Path(entry['target_path']).parent
        if target.exists():
            old = read_json(target / '.source.json', {})
            if old.get('format') != MIGRATION or old.get('path') != entry['path']:
                raise ValueError(f'Preserved existing unmanaged target: {target}')
        for root in ORIGINS:
            link = root / entry['target_name']
            if (link.exists() or link.is_symlink()) and (not link.is_symlink() or link.resolve() != target.resolve()):
                raise ValueError(f'Preserved conflicting discovery entry: {link}')


def save_report(entries, plugins, mode):
    rows = [{k: v for k, v in row.items() if k not in ('body', 'raw', 'metadata')} for row in entries]
    counts = dict(Counter(row['status'] for row in rows))
    report = {'format': MIGRATION, 'invocation_mode': mode, 'counts': counts, 'entries': rows, 'plugins': plugins,
              'verification_scope': 'Static source/provenance + Codex skill discovery; no source workflow or provider action executed.'}
    replace_file(ROOT / 'references/catalog.json', json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    lines = ['# Claude → Codex 对照目录', '', '状态：existing=已有对应入口；adapter=文本适配；adapter_dependency=文本适配但需核对服务/CLI；unsupported=未安装兼容入口。',
             '', f'触发方式：{mode}。安装不代表业务流程已实际验证。', '', '| Claude 入口 | Codex 入口 | 状态 | 范围/依赖 |', '| --- | --- | --- | --- |']
    for row in rows:
        note = ('Loopit；' if row['repository'] else '') + '；'.join(row['dependencies'] + row['blockers'])
        lines.append(f"| `{row['original']}` | `{row['target_name'] or '—'}` | {row['status']} | {note.replace('|', '/')} |")
    lines.extend(['', '## 插件运行时', '', '以下只记录原插件安装情况；未复制 hooks、MCP 配置、LSP、账号或密钥。', ''])
    for plugin in plugins:
        lines.append(f"- {plugin['name']}: 来源{'存在' if plugin['source_exists'] else '缺失'}；条目 {plugin['entries']}；hooks={plugin['has_hooks']} / MCP={plugin['has_mcp']} / LSP={plugin['has_lsp']}。")
    replace_file(ROOT / 'references/catalog.md', '\n'.join(lines) + '\n')
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', type=Path, required=True)
    parser.add_argument('--mode', choices=['manual', 'preserve'], help='Defaults to the saved invocation mode, or manual for a new installation.')
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    if args.mode is None:
        args.mode = read_json(ROOT / 'references/catalog.json', {}).get('invocation_mode', 'manual')
    if args.mode not in ('manual', 'preserve'):
        parser.error('Saved invocation mode is invalid; select --mode explicitly.')
    entries, plugins = plan(json.loads(args.baseline.read_text()), args.mode)
    preflight(entries)
    if args.apply:
        for entry in entries:
            if entry['status'].startswith('adapter'):
                write_adapter(entry, args.mode)
        router_ui = {'interface': {'display_name': 'Claude 命令目录', 'short_description': '手动查找 Claude 原命令对应的 Codex 入口与依赖'},
                     'policy': {'allow_implicit_invocation': args.mode != 'manual'}}
        replace_file(ROOT / 'agents/openai.yaml', yaml.safe_dump(router_ui, allow_unicode=True, sort_keys=False))
        counts = save_report(entries, plugins, args.mode)
        for root in ORIGINS:
            link = root / ROOT.name
            if not link.exists() and not link.is_symlink():
                link.symlink_to(ROOT, target_is_directory=True)
        print(json.dumps({'applied': True, 'counts': counts, 'catalog': str(ROOT / 'references/catalog.md')}, ensure_ascii=False))
    else:
        print(json.dumps({'applied': False, 'counts': dict(Counter(e['status'] for e in entries)),
                          'adapters': [e['target_name'] for e in entries if e['status'].startswith('adapter')]}, ensure_ascii=False))


if __name__ == '__main__':
    main()
