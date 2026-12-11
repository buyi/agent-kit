import json
import unittest
from runtime_events import native_events,sls_uploads

def line(event='run_start',at=101.1,pid=7,project='p',version='v',timestamp=101000,**info):
    payload={'project_id':project,'project_version':version,**info}
    return f' {at:.3f} {pid} 8 D SLS : sls game runtime event: event={event} event_timestamp={timestamp} game_runtime_info={json.dumps(payload)}\n'

class RuntimeEventsTests(unittest.TestCase):
    def collect(self,lines):return native_events(lines,'p','v',7,100,103)

    def test_requires_pid_project_version_and_two_timestamps(self):
        rows=[line(),line(pid=9),line(project='other'),line(version='old'),line(at=104),line(timestamp=99000)]
        result=self.collect(rows)
        self.assertEqual(len(result['events']),1)
        self.assertEqual(result['events'][0]['sourceLine'],1)

    def test_unassigned_ready_and_joined_run_without_identifiers(self):
        rows=[line('game_ready',timestamp=100100,session_id='-1',run_id='-1',ready_ms=707),line('item_purchase',timestamp=101000,session_id='private-session',run_id='-1'),line('run_start',timestamp=102000,session_id='private-session',run_id='private-run'),line('run_result',timestamp=102500,session_id='private-session',run_id='private-run',result='loss',score=5,duration_ms=4674,authorization='SECRET')]
        result=self.collect(rows);events=result['events']
        self.assertEqual(events[0]['runtimeInfo']['sessionGroup'],'unassigned')
        self.assertEqual(events[1]['runtimeInfo']['sessionGroup'],events[3]['runtimeInfo']['sessionGroup'])
        self.assertEqual(events[2]['runtimeInfo']['runGroup'],events[3]['runtimeInfo']['runGroup'])
        self.assertEqual(events[3]['runtimeInfo']['score'],5)
        text=json.dumps(result)
        for secret in ['private-session','private-run','authorization','SECRET']:self.assertNotIn(secret,text)

    def test_no_events_does_not_become_success(self):
        result=self.collect([line(project='foreign')])
        self.assertEqual(result['status'],'not-observed')
        self.assertEqual(result['events'],[])

    def test_malformed_event_is_retained_as_diagnostic(self):
        result=self.collect([' 101.100 7 8 D SLS : sls game runtime event: event=run_start event_timestamp=101000 game_runtime_info={bad}\n'])
        self.assertEqual(result['malformedInWindow'],1)
        self.assertEqual(result['status'],'not-observed')

    def test_sls_projection_does_not_publish_secrets_or_infer_delivery(self):
        upload={'id':'u','requestAt':101,'responseAt':102,'host':'us-playwave-tracedata.neon-arcade.ai','path':'/logstores/client-log-prod/shards/lb','url':'https://host/?token=SECRET','status':200,'requestBytes':100,'requestHeaders':{'Authorization':'SECRET'},'requestJson':None,'responseJson':{'secret':'SECRET'}}
        result=sls_uploads([json.dumps(upload)],100,103)
        self.assertEqual(result['count'],1)
        self.assertFalse(result['rows'][0]['requestJsonAvailable'])
        self.assertTrue(result['rows'][0]['responseJsonAvailable'])
        self.assertNotIn('SECRET',json.dumps(result))
        self.assertIn('not per-event attribution or delivery proof',result['scope'])

    def test_capture_control_foreign_hosts_and_incomplete_lines(self):
        rows=['{}','[]','{bad',json.dumps({'requestAt':101,'host':'api.neon-arcade.ai'}),json.dumps({'requestAt':99,'host':'us-playwave-tracedata.neon-arcade.ai'})]
        result=sls_uploads(rows,100,103)
        self.assertEqual(result['count'],0)
        self.assertEqual(result['malformedCaptureLines'],2)

if __name__=='__main__':unittest.main()
