import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent


def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


catalog = load('catalog')
sync = load('sync')


class CompatibilityTests(unittest.TestCase):
    def entry(self, path, **updates):
        value = {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                 'status': 'adapter', 'repository': None}
        value.update(updates)
        return value

    def test_source_drift_blocks_execution(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'command.md'
            path.write_text('original')
            entry = self.entry(path)
            self.assertEqual(catalog.check(entry), [])
            path.write_text('changed')
            self.assertTrue(any('SOURCE_CHANGED' in e for e in catalog.check(entry)))

    def test_snapshot_tampering_blocks_execution(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'command.md'
            path.write_text('original')
            snapshot = Path(temporary) / 'snapshot.md'
            snapshot.write_text('different')
            entry = self.entry(path, snapshot=str(snapshot))
            self.assertTrue(any('SNAPSHOT_CHANGED' in e for e in catalog.check(entry)))

    def test_another_repository_is_rejected_and_real_worktree_is_allowed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            repo, worktree, other = root / 'repo', root / 'worktree', root / 'other'
            repo.mkdir();other.mkdir()
            subprocess.run(['git', 'init', '-q', str(repo)], check=True)
            path = repo / 'command.md';path.write_text('original')
            subprocess.run(['git', '-C', str(repo), 'add', 'command.md'], check=True)
            subprocess.run(['git', '-C', str(repo), '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', '-c', 'commit.gpgsign=false', 'commit', '-qm', 'fixture'], check=True)
            subprocess.run(['git', '-C', str(repo), 'worktree', 'add', '-q', '--detach', str(worktree)], check=True)
            entry = self.entry(path, repository=str(repo))
            self.assertEqual(catalog.check(entry, str(repo)), [])
            self.assertEqual(catalog.check(entry, str(worktree)), [])
            self.assertTrue(any('PROJECT_SCOPE' in e for e in catalog.check(entry, str(other))))
            subprocess.run(['git', '-C', str(repo), 'worktree', 'remove', str(worktree)], check=True)

    def test_conflicting_discovery_link_is_preserved(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            shared, discovery = root / 'shared', root / 'discovery'
            shared.mkdir();discovery.mkdir()
            collision = discovery / 'cc-example';collision.write_text('user content')
            old = sync.ORIGINS
            try:
                sync.ORIGINS = [discovery]
                with self.assertRaisesRegex(ValueError, 'Preserved conflicting'):
                    sync.preflight([{'status': 'adapter', 'target_name': 'cc-example', 'target_path': str(shared / 'cc-example/SKILL.md'), 'path': str(root / 'source.md')}])
                self.assertEqual(collision.read_text(), 'user content')
            finally:
                sync.ORIGINS = old

    def test_claude_stop_loop_is_not_advertised_as_portable(self):
        entry = {'source': 'ralph-wiggum@marketplace/commands', 'realpath': '/not-used', 'source_name': 'ralph-loop', 'kind': 'command'}
        result = sync.classify(entry, [])
        self.assertEqual(result['status'], 'unsupported')
        self.assertIsNone(result['target_path'])

    def test_snapshot_install_does_not_execute_embedded_shell(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            marker = root / 'should-not-exist'
            source = root / 'source.md'
            source.write_text(f'!`touch {marker}`\n$ARGUMENTS\n')
            target = root / 'adapter'
            entry = {'target_path': str(target / 'SKILL.md'), 'target_name': 'cc-fixture',
                     'description': 'fixture command', 'repository': None, 'original': '/fixture',
                     'source_base': str(root), 'plugin_root': None, 'dependencies': [],
                     'raw': source.read_bytes(), 'metadata': {}, 'kind': 'command', 'path': str(source)}
            old = sync.ORIGINS
            try:
                sync.ORIGINS = [root / 'discovery']
                sync.write_adapter(entry, 'preserve')
                self.assertFalse(marker.exists())
                self.assertEqual((target / 'references/claude-source.md').read_bytes(), source.read_bytes())
                self.assertIn('allow_implicit_invocation: false', (target / 'agents/openai.yaml').read_text())
            finally:
                sync.ORIGINS = old

    def test_existing_platform_skill_is_reused(self):
        entry = {'kind': 'skill', 'source': 'loopit-skills', 'source_name': 'openspec-explore', 'realpath': '/claude/skill'}
        result = sync.classify(entry, [{'name': 'openspec-explore', 'path': '/codex/skill'}])
        self.assertEqual(result['status'], 'existing')
        self.assertEqual(result['target_path'], '/codex/skill')


if __name__ == '__main__':
    unittest.main()
