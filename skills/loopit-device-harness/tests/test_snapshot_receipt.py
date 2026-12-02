import importlib.util
import json
import stat
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('snapshot_receipt', Path(__file__).parents[1] / 'scripts/snapshot_receipt.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class ReceiptTests(unittest.TestCase):
    def fixture(self):
        return {'session_id': 'session', 'revision': 7, 'truncated': False, 'nodes': [
            {'ref': '@r7e1', 'name': 'Templates', 'bounds': {'x': 0, 'y': 0, 'width': 100, 'height': 200}},
            {'ref': '@r7e2', 'parent_ref': '@r7e1', 'name': 'Close create entry', 'actions': ['press']},
        ] + [{'ref': f'@r7e{i}', 'name': f'underlying {i}'} for i in range(3, 100)]}

    def test_first_panel_is_not_silently_replaced_by_last_nodes(self):
        result = module.summarize(self.fixture(), 'receipt', 'hash', limit=32)
        self.assertEqual(result['nodes'][0]['name'], 'Templates')
        self.assertEqual(result['sourceNodeCount'], 99)
        self.assertEqual(result['omittedMatchedNodeCount'], 67)
        self.assertEqual(result['nextOffset'], 32)
        self.assertFalse(result['providerTruncated'])

    def test_pages_cover_all_nodes_exactly_once(self):
        result = []
        for offset in range(0, 99, 32):
            result.extend(module.summarize(self.fixture(), 'receipt', 'hash', offset, 32)['nodes'])
        self.assertEqual([n['sourceIndex'] for n in result], list(range(99)))

    def test_query_includes_parent_and_action_contract(self):
        result = module.summarize(self.fixture(), 'receipt', 'hash', query='close')
        self.assertEqual(result['nodes'][0]['actions'], ['press'])
        self.assertEqual(result['ancestorContext'][0]['name'], 'Templates')
        self.assertEqual(result['revision'], 7)

    def test_mcp_and_cli_envelopes_preserve_generation(self):
        snapshot = {'truncated': True, 'refsGeneration': 23, 'nodes': [{'ref': 'e1', 'label': 'Chat'}]}
        for value in ({'success': True, 'data': snapshot},
                      {'result': {'content': [{'type': 'text', 'text': json.dumps({'snapshot': snapshot})}]}}):
            result = module.summarize(value, 'receipt', 'hash')
            self.assertEqual(result['refsGeneration'], 23)
            self.assertTrue(result['providerTruncated'])
            self.assertEqual(result['nodes'][0]['name'], 'Chat')

    def test_password_text_is_not_in_summary_or_query(self):
        data = {'nodes': [{'ref': 'e1', 'password': True, 'label': 'private-code', 'value': 'private-code'}]}
        self.assertNotIn('private-code', json.dumps(module.summarize(data, 'receipt', 'hash')))
        self.assertEqual(module.summarize(data, 'receipt', 'hash', query='private-code')['matchedNodeCount'], 0)

    def test_unknown_and_failed_receipts_are_not_empty_success(self):
        for value in ({}, {'success': False, 'data': {'nodes': []}}, {'isError': True, 'content': []}):
            with self.assertRaises(ValueError):
                module.summarize(value, 'receipt', 'hash')

    def test_immutable_private_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'receipt.json'
            raw = json.dumps(self.fixture()).encode()
            module.record(raw, path)
            self.assertEqual(path.read_bytes(), raw)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            with self.assertRaises(FileExistsError):
                module.record(b'{}', path)
            self.assertEqual(path.read_bytes(), raw)


if __name__ == '__main__':
    unittest.main()
