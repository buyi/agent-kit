import argparse
import concurrent.futures
import contextlib
import gzip
import hashlib
import io
import json
from pathlib import Path
import tempfile
import time
import subprocess
import sys
import unittest
from unittest import mock

import campaign as c

class CampaignTests(unittest.TestCase):
    def test_wait_does_not_sleep_negative_when_clock_crosses_bound(self):
        with tempfile.TemporaryDirectory() as d:
            def checked_sleep(seconds):
                if seconds<0:raise ValueError('sleep length must be non-negative')
            with mock.patch.object(c.time,'time',side_effect=[100,100,102,102]),mock.patch.object(c.time,'sleep',side_effect=checked_sleep):
                self.assertTrue(c.wait({'deadlineEpoch':1000},Path(d),1))

    def test_main_failure_stops_idle_workers_and_retains_original_deadline(self):
        script='''from pathlib import Path
import json,tempfile,time
from unittest import mock
import campaign as c
with tempfile.TemporaryDirectory() as d:
    root=Path(d);c.setup(root)
    deadline=time.time()+3600
    c.save(root/'config.json',{'startedAt':c.utc(),'deadlineEpoch':deadline,'targetUniqueGames':1,'workers':1})
    try:
        with mock.patch.object(c,'status',side_effect=RuntimeError('injected heartbeat failure')):c.run(root)
    except RuntimeError as error:assert str(error)=='injected heartbeat failure'
    else:raise AssertionError('main-loop error must propagate')
    assert json.loads((root/'collector-error.json').read_text())['errorType']=='RuntimeError'
    assert json.loads((root/'config.json').read_text())['deadlineEpoch']==deadline
    assert not (root/'STOP').exists()
'''
        result=subprocess.run([sys.executable,'-c',script],cwd=Path(c.__file__).parent,text=True,capture_output=True,timeout=8)
        self.assertEqual(result.returncode,0,result.stderr)

    def test_nested_identity_redaction(self):
        result=c.clean({'r_info':'{"user_id":123,"token":"abc","project_id":"456"}'})
        self.assertEqual(result['r_info']['user_id'],'[REDACTED]')
        self.assertEqual(result['r_info']['project_id'],'456')

    def test_concurrent_blob_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);c.setup(root);body=b'var game = "same shared source";'*5000
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                refs=list(pool.map(lambda _:c.blob(root,body),range(32)))
            self.assertEqual(len(set(refs)),1)
            self.assertEqual(gzip.decompress((root/refs[0][1]).read_bytes()),body)
            self.assertFalse(any(p.name.endswith('.tmp') for p in (root/'blobs').rglob('*')))

    def test_base_fetch_and_worker_edges(self):
        base='https://example.com/game/index.html'
        edges,document=c.dependencies('<base href="./asset/game/"><script src="scripts/main.js"></script><link rel="stylesheet" href="style.css">',base,base,True)
        self.assertEqual(document,'https://example.com/game/asset/game/')
        self.assertIn(('https://example.com/game/asset/game/scripts/main.js','html-src'),edges)
        self.assertIn(('https://example.com/game/asset/game/style.css','html-src'),edges)
        js='await fetch("asset_map.json"); const cfg={workerMainUrl:"workermain.js"}; import("./extra.js");'
        edges,_=c.dependencies(js,'https://example.com/game/asset/game/scripts/main.js',document)
        self.assertIn(('https://example.com/game/asset/game/asset_map.json','literal-fetch'),edges)
        self.assertIn(('https://example.com/game/asset/game/scripts/workermain.js','worker-main-config'),edges)
        self.assertIn(('https://example.com/game/asset/game/scripts/extra.js','dynamic-import'),edges)

    def test_no_vendor_mechanics_or_false_yiv_origin(self):
        body='cc.ENGINE_VERSION="Cocos2d-JS v3.10"; function jump(){}; /* MIT: copy, modify, merge */ var b64="AAAyivQQQ";'
        r=c.identify([('https://example.com/game.js',body)],{'description':'Match colored jelly pieces.'})
        self.assertEqual(r['engine']['primary'],'Cocos2d-JS')
        self.assertFalse(r['gameplay']['mechanicSignals'])
        self.assertFalse(r['provenance']['signals'])
        r=c.identify([('https://example.com/index.html','canvas.getContext("2d", {alpha:false});')],{'description':'Draw in a sandbox.'})
        self.assertEqual(r['engine']['primary'],'Canvas 2D')
        r=c.identify([('https://example.com/font.css','.fa-three-quarters:before{content:"x"}')],{'description':'A DOM game.'})
        self.assertNotIn('Three.js',r['engine']['detected'])

    def test_nullable_declared_file_list_does_not_break_entry_capture(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);c.setup(root);entry='https://example.com/index.html';body=b'<canvas></canvas><script>canvas.getContext("2d")</script>';sha,artifact=c.blob(root,body)
            metadata={'runtime_spec':{'file_info':{'files':None}},'description':'A canvas game'}
            with c.database(root) as db:
                db.execute("INSERT INTO games(project_id,version_id,title,entry_url,metadata_json,first_seen,last_seen,status)VALUES('1','1','test',?,?,?,?,'processing')",(entry,json.dumps(metadata),c.utc(),c.utc()))
                row=db.execute("SELECT * FROM games WHERE project_id='1'").fetchone()
            def asset(url,*args):
                if url.endswith('/manifest.json'):raise ValueError('HTTP Error 404: Not Found')
                return body,{'url':url,'sha256':sha,'artifact':artifact,'bytes':len(body),'content_type':'text/html'}
            with mock.patch.object(c,'asset',side_effect=asset):c.collect_game(row,{'profile':'test','maxSourcesPerGame':80},root)
            result=json.loads((root/'records/1/1/record.json').read_text())
            self.assertEqual(len(result['source']['files']),1)
            self.assertTrue(result['quality']['entryFetched'])

    def test_importmap_bare_modules(self):
        url='https://example.com/site/index.html';mapping={}
        text='<script type="importmap">{"imports":{"pixi.js":"https://cdn.example.com/pixi.mjs","pkg/":"./vendor/pkg/"}}</script><script type="module">import {Application} from "pixi.js";import("pkg/math.js")</script>'
        refs,_=c.dependencies(text,url,url,True,mapping)
        self.assertIn(('https://cdn.example.com/pixi.mjs','module-import'),refs)
        self.assertIn(('https://example.com/site/vendor/pkg/math.js','dynamic-import'),refs)
        refs,_=c.dependencies('import thing from "unknown-package";',url,url,False,mapping)
        self.assertIn(('unresolved-bare-module:unknown-package','unresolved-module'),refs)

    def test_structural_collection_does_not_pass_semantic_gate(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);c.setup(root);body=b'canvas.getContext("2d")'
            sha,artifact=c.blob(root,body)
            c.save(root/'config.json',{'startedAt':c.utc(),'deadlineEpoch':time.time()+3600,'targetUniqueGames':1})
            record={'analyzerVersion':c.ANALYZER_VERSION,'quality':{'engineClassified':True,'sourceGraphComplete':True},'overview':{'text':'A sourced game description'},'gameplay':{'reviewStatus':'needs semantic review'},'source':{'files':[{'sha256':sha,'artifact':artifact}],'graphPolicyVersion':c.GRAPH_POLICY}}
            c.save(root/'records/1/1/record.json',record)
            with c.database(root) as db:db.execute("INSERT INTO games(project_id,status,record_path) VALUES('1','collected','records/1/1/record.json')")
            args=argparse.Namespace(run_dir=str(root),min_games=1,require_finished=False,structural_only=False)
            with contextlib.redirect_stdout(io.StringIO()):result=c.audit(args)
            self.assertEqual(result,2)
            args.structural_only=True
            with contextlib.redirect_stdout(io.StringIO()):result=c.audit(args)
            self.assertEqual(result,0)

    def test_local_destinations_rejected(self):
        for url in ['http://127.0.0.1/test.js','http://localhost/test.js','file:///etc/passwd','https://demo.internal/test.js']:
            with self.assertRaises(ValueError):c.check_url(url)

    def test_review_must_match_hashes_and_preserves_original_description(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);c.setup(root);sha,artifact=c.blob(root,b'function drawPendulum(){}')
            record={'analyzerVersion':'2','source':{'files':[{'sha256':sha,'artifact':artifact}]},'gameplay':{'reviewStatus':'pending','summary':'Incorrect original API description'},'overview':{'text':'Incorrect original API description'},'quality':{}}
            path=root/'records/1/1/record.json';c.save(path,record)
            with c.database(root) as db:db.execute("INSERT INTO games(project_id,version_id,status,record_path) VALUES('1','1','collected','records/1/1/record.json')")
            review={'projectId':'1','versionId':'1','analyzerVersion':'2','reviewer':'unit-test','reviewedAt':c.utc(),'sourceHashes':[],'refs':[{'artifact':artifact,'sha256':sha}],'engineAssessment':'Canvas source','provenanceAssessment':'Unknown; not inferred','gameplay':{'coreLoop':'Drag and release a pendulum to draw trails','inputs':'Drag pointer','objective':'Explore pendulum patterns','scoring':'Not applicable in inspected source','endCondition':'No terminal state in inspected source'}}
            c.save(root/'review.json',review)
            with self.assertRaises(ValueError):c.apply_review(root,root/'review.json')
            review['sourceHashes']=[sha];c.save(root/'review.json',review)
            with contextlib.redirect_stdout(io.StringIO()):c.apply_review(root,root/'review.json')
            result=json.loads(path.read_text())
            self.assertEqual(result['overview']['text'],'Incorrect original API description')
            self.assertEqual(result['gameplay']['summary'],review['gameplay']['coreLoop'])
            self.assertTrue(result['overview']['reviewed'])

if __name__=='__main__':unittest.main()
