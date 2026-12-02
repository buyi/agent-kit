#!/usr/bin/env python3
"""Project existing native runtime events and SLS transports; never operates a game."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import re

NATIVE = re.compile(r'\s*(\d+\.\d+)\s+(\d+)\s+(\d+)\s+([VDIWEF])\s+([^:]+):\s?(.*)')
EVENT = re.compile(r'\bsls game runtime event: event=(\w+) event_timestamp=(\d+) game_runtime_info=(\{.*\})\s*$')
FIELDS = {'project_id','project_version','source_type','game_type','launch_source','ready_ms','load_ms','result','is_ingame','level_id','mode','difficulty','score','duration_ms','step_id','action'}
SLS_HOST = 'us-playwave-tracedata.neon-arcade.ai'

def epoch(value):
    return dt.datetime.fromisoformat(value.replace('Z','+00:00')).timestamp()

def native_events(lines, project, version, pid, start, end):
    rows=[];bad=0
    for n,line in enumerate(lines,1):
        m=NATIVE.match(line)
        if not m or int(m[2])!=pid or not start<=float(m[1])<=end:continue
        q=EVENT.search(m[6])
        if not q:continue
        try:info=json.loads(q[3])
        except json.JSONDecodeError:bad+=1;continue
        if not isinstance(info,dict):bad+=1;continue
        if str(info.get('project_id'))!=project or str(info.get('project_version'))!=version:continue
        timestamp=int(q[2])
        if not start<=timestamp/1000<=end:continue
        rows.append({'event':q[1],'eventTimestamp':timestamp,'nativeAt':float(m[1]),'sourceLine':n,'sourceLineSha256':hashlib.sha256(line.rstrip('\n').encode()).hexdigest(),'runtimeInfo':info})
    rows.sort(key=lambda x:(x['eventTimestamp'],x['nativeAt'],x['sourceLine']))
    sessions={};runs={}
    def group(value,groups,prefix):
        if value is None or str(value)in {'','-1'}:return 'unassigned'
        value=str(value)
        if value not in groups:groups[value]=prefix+'-'+str(len(groups)+1)
        return groups[value]
    for row in rows:
        info=row['runtimeInfo'];clean={k:v for k,v in info.items()if k in FIELDS and isinstance(v,(str,int,float,bool))}
        clean['sessionGroup']=group(info.get('session_id'),sessions,'session');clean['runGroup']=group(info.get('run_id'),runs,'run');row['runtimeInfo']=clean
    return {'status':'observed'if rows else 'not-observed','scope':'Exact PID/project/version/native window. Runtime IDs projected as stable groups; original private logcat retained. Native receipt does not prove hook provenance or server consumption.','malformedInWindow':bad,'events':rows}

def sls_uploads(lines,start,end):
    rows=[];bad=0
    for line in lines:
        try:x=json.loads(line)
        except json.JSONDecodeError:bad+=1;continue
        if not isinstance(x,dict):bad+=1;continue
        at=x.get('requestAt')
        if not isinstance(at,(int,float))or not start<=at<=end or x.get('host')!=SLS_HOST:continue
        rows.append({k:x.get(k)for k in ['id','requestAt','responseAt','host','path','status','requestBytes','responseBytes','contentType']}|{'requestJsonAvailable':x.get('requestJson')is not None,'responseJsonAvailable':x.get('responseJson')is not None})
    return {'scope':'SLS transport in action window only; not per-event attribution or delivery proof. Headers/query/bodies omitted. Compressed requests remain undecoded.','count':len(rows),'malformedCaptureLines':bad,'rows':rows}

def read(path):return json.loads(path.read_text())

def save(path,value):
    data=json.dumps(value,ensure_ascii=False,indent=2)+'\n'
    if path.exists()and path.read_text()!=data:raise ValueError('Preserve existing evidence; choose another --output-prefix: '+str(path))
    path.write_text(data);path.chmod(0o600)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run-dir',required=True);p.add_argument('--game-dir',required=True);p.add_argument('--output-prefix',default='runtime-event');a=p.parse_args()
    if not re.fullmatch(r'[a-zA-Z0-9_-]+',a.output_prefix):p.error('Invalid output prefix')
    run=Path(a.run_dir).resolve();game=Path(a.game_dir).resolve()
    if not game.is_relative_to(run/'games'):p.error('game-dir must belong to run-dir/games')
    review=read(game/'review.json');metadata=read(game/'metadata.json');project=str(metadata['project_id']);version=str(metadata['version_id'])
    if str(review['projectId'])!=project or str(review['versionId'])!=version:raise ValueError('Review metadata mismatch')
    receipts=[read(run/'receipts'/(x['receipt']+'.json'))for x in review['actions']]
    if not receipts or any(x['exit_code']!=0 for x in receipts):raise ValueError('Successful native action receipts required')
    start=min(epoch(x['startedAt'])for x in receipts);snapshot=read(run/'capture'/review['cdpSnapshot']);end=epoch(snapshot['capturedAt'])
    if end<=start or not any(x.get('url')==metadata['entry_url']for x in snapshot['targets']):raise ValueError('Wrong final snapshot/window')
    identity={'projectId':project,'versionId':version,'appPid':review['appPid'],'window':{'start':start,'end':end}}
    with (run/'logcat-all.raw.txt').open(errors='replace')as f:events=native_events(f,project,version,review['appPid'],start,end)
    with (run/'capture/network.ndjson').open()as f:uploads=sls_uploads(f,start,end)
    save(game/(a.output_prefix+'s.json'),identity|events);save(game/(a.output_prefix+'-uploads.json'),identity|uploads)
    print(json.dumps({'events':len(events['events']),'status':events['status'],'slsTransports':uploads['count'],'mainListUnchanged':True}))

if __name__=='__main__':main()
