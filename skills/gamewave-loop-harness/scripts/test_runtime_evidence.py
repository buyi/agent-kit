import json
import hashlib
from pathlib import Path
import tempfile
import unittest
import runtime_evidence as r

class RuntimeGateTests(unittest.TestCase):
    def test_embedded_provenance_tracking_is_redacted_without_mutating_private_quote(self):
        excerpt='provider source="https://example.test/game/123?sharedByPlayer=guest-fixture&shareId=tracking-fixture&version=2"'
        original={'sourceRefs':[{'sha256':'original-hash','excerpt':excerpt}]}
        result=r.public_clean(original);ref=result['sourceRefs'][0]
        self.assertNotIn('guest-fixture',ref['excerpt'])
        self.assertNotIn('tracking-fixture',ref['excerpt'])
        self.assertIn('version=2',ref['excerpt'])
        self.assertTrue(ref['publicationRedacted'])
        self.assertEqual(original['sourceRefs'][0]['excerpt'],excerpt)
        trace=r.public_clean({'sessionId':'controller-session','basis':excerpt},preserve_fields=True)
        self.assertEqual(trace['sessionId'],'controller-session')
        self.assertNotIn('guest-fixture',trace['basis'])

    def test_published_json_redacts_cookie_and_hashes_actual_published_bytes(self):
        with tempfile.TemporaryDirectory()as directory:
            path=Path(directory)/'manifest.json'
            body=b'{"provider":"loopit","headers":{"set-cookie":"private-test-value"}}'
            result=r.publish_source(body,'manifest.json',path)
            self.assertNotIn('private-test-value',path.read_text())
            self.assertEqual(json.loads(path.read_text())['provider'],'loopit')
            self.assertTrue(result['publishedTransformed'])
            self.assertEqual(result['publishedSha256'],hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertNotEqual(result['publishedSha256'],hashlib.sha256(body).hexdigest())
            script=Path(directory)/'game.js.txt';raw=b'const ready=true;'
            unchanged=r.publish_source(raw,'game.js',script)
            self.assertFalse(unchanged['publishedTransformed'])
            self.assertEqual(unchanged['publishedSha256'],hashlib.sha256(raw).hexdigest())

    def test_final_capture_cannot_precede_ui_and_screenshot_receipts(self):
        actions=[{'receipt':'draw','uiReceipt':'result-ui','screenReceipt':'result-screen'}]
        rows={'draw':{'exit_code':0,'startedAt':'2026-11-09T15:00:00+00:00','finishedAt':'2026-11-09T15:00:01+00:00'},'result-ui':{'exit_code':0,'finishedAt':'2026-11-09T15:00:05+00:00'},'result-screen':{'exit_code':0,'finishedAt':'2026-11-09T15:00:06+00:00'}}
        with self.assertRaisesRegex(AssertionError,'Final CDP snapshot must follow'):
            r.validate_action_windows(actions,rows.__getitem__,r.epoch('2026-11-09T15:00:04+00:00'))
        r.validate_action_windows(actions,rows.__getitem__,r.epoch('2026-11-09T15:00:07+00:00'))
        rows['result-ui']['exit_code']=1
        with self.assertRaisesRegex(AssertionError,'Unsuccessful'):
            r.validate_action_windows(actions,rows.__getitem__,r.epoch('2026-11-09T15:00:07+00:00'))

    def test_trace_labels_actual_native_input_adapter(self):
        self.assertNotIn('native touch',r.trace_provider([{'arguments':['press','Back']}]))
        self.assertIn('Android native touch adapter',r.trace_provider([{'arguments':['press','Back']},{'arguments':['native-touch-path','games/27/pad.png',[[350,1780],[726,1780]]]}]))

    def test_api_only_candidate_cannot_enter_device_list(self):
        with tempfile.TemporaryDirectory()as directory:
            site=Path(directory)
            with self.assertRaisesRegex(AssertionError,'Empty runtime evidence'):
                r.validate_candidate({'counts':{'nativeLogs':0,'networkFlows':50,'webviewEvents':0,'apiRequests':50},'sources':[{'artifact':'index.html.txt'}]},site)

    def test_nonempty_count_must_match_actual_scoped_evidence(self):
        with tempfile.TemporaryDirectory()as directory:
            site=Path(directory);(site/'native.json').write_text('[]')
            candidate={'counts':{'nativeLogs':5,'networkFlows':1,'webviewEvents':1,'apiRequests':1},'analysis':{name:'reviewed'for name in ['origin','originEvidence','engine','engineEvidence','gameplaySummary','gameplayEvidence','runtimeStatus']},'sources':[{'artifact':'source.txt'}],'evidence':{'logs':'native.json'}}
            with self.assertRaisesRegex(AssertionError,'Counts differ'):
                r.validate_candidate(candidate,site)

    def test_crossed_milestone_is_durable_and_not_claimed_sent(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'notification-policy.json').write_text(json.dumps({'interval':100,'lastDeliveredMilestone':100}))
            r.queue_milestones(root,201)
            event=json.loads((root/'notifications/evidence-000200.json').read_text())
            self.assertEqual(event['milestone'],200);self.assertEqual(event['runtimeEvidenceGamesObserved'],201);self.assertFalse(event['sent'])
            r.queue_milestones(root,202)
            self.assertEqual(json.loads((root/'notifications/evidence-000200.json').read_text()),event)
            self.assertFalse((root/'notifications/evidence-000100.json').exists())

    def test_foreign_file_cannot_be_published_as_evidence(self):
        with tempfile.TemporaryDirectory()as directory:
            site=Path(directory)/'site';site.mkdir();(Path(directory)/'foreign.json').write_text('[{}]')
            candidate={'counts':{'nativeLogs':1,'networkFlows':1,'webviewEvents':1,'apiRequests':1},'analysis':{name:'reviewed'for name in ['origin','originEvidence','engine','engineEvidence','gameplaySummary','gameplayEvidence','runtimeStatus']},'sources':[{'artifact':'source.txt'}],'evidence':{'logs':'../foreign.json'}}
            with self.assertRaises(AssertionError):r.validate_candidate(candidate,site)

if __name__=='__main__':unittest.main()
