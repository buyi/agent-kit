#!/usr/bin/env python3
"""Package already-observed device evidence; never drives UI or invents review results."""
import argparse
import collections
import datetime as dt
import gzip
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
import campaign as c

def read(path):return json.loads(Path(path).read_text())
def epoch(value):return dt.datetime.fromisoformat(value.replace('Z','+00:00')).timestamp()
def stamp(value):return dt.datetime.fromtimestamp(value,dt.timezone.utc).isoformat()
def public_clean(value,preserve_fields=False):
    def embedded_urls(item):
        if isinstance(item,list):return [embedded_urls(x)for x in item]
        if isinstance(item,dict):
            result={k:embedded_urls(v)for k,v in item.items()}
            if 'sha256'in item and 'excerpt'in item and result['excerpt']!=item['excerpt']:
                result['publicationRedacted']=True
                result['excerptScope']='sanitized presentation; exact quote retained in private review and original archive'
            return result
        if isinstance(item,str):
            def replace(match):
                url=match[0]
                try:
                    query=urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query)
                    return c.clean(url)if any(c.SECRET.search(k)for k,v in query)else url
                except ValueError:return url
            return re.sub(r'https?://[^\s\"\'<>\\)]+',replace,item)
        return item
    return embedded_urls(value if preserve_fields else c.clean(value))
def write(path,value,identity=False):
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    path.write_text(json.dumps(value if identity else public_clean(value),ensure_ascii=False,indent=2));path.chmod(0o600)
def validate_action_windows(actions,receipt,end):
    for action in actions:
        started=epoch(receipt(action['receipt'])['startedAt'])
        for key in ['receipt','uiReceipt','screenReceipt']:
            row=receipt(action[key])
            assert row['exit_code']==0,'Unsuccessful action/UI/screenshot receipt: '+action[key]
            finished=epoch(row['finishedAt'])
            assert started<=finished<=end,'Final CDP snapshot must follow every action/UI/screenshot receipt: '+action[key]

def trace_provider(action_receipts):
    native=any(row.get('arguments',[''])[0]=='native-touch-path'for row in action_receipts)
    return 'agent-device-0.21.1'+(' + Android native touch adapter'if native else '')+' + logcat/mitmproxy/CDP'

def publish_source(body,name,destination):
    if name.endswith('.json'):write(destination,json.loads(body))
    else:destination.write_bytes(body);destination.chmod(0o600)
    published=destination.read_bytes()
    return {'publishedSha256':hashlib.sha256(published).hexdigest(),
            'publishedBytes':len(published),'publishedTransformed':published!=body,
            'sha256Scope':'original private archive bytes; JSON publication is sanitized and formatted'}

def source(run,game):
    metadata=read(game/'metadata.json');store=run/'source-store';c.setup(store)
    config=read(run.parent/'run/config.json');config['profile']='observed-device-hot-project-detail';config['maxFileBytes']=64*1024*1024
    c.save(store/'config.json',config)
    with c.database(store) as db:
        db.execute('INSERT OR IGNORE INTO games(project_id,version_id,title,entry_url,metadata_json,first_seen,last_seen,page_num,status) VALUES(?,?,?,?,?,?,?,?,?)',(metadata['project_id'],metadata['version_id'],metadata['title'],metadata['entry_url'],json.dumps(metadata),c.utc(),c.utc(),0,'processing'))
        row=db.execute('SELECT * FROM games WHERE project_id=?',(metadata['project_id'],)).fetchone()
    c.collect_game(row,config,store)
    with c.database(store) as db:record_path=db.execute('SELECT record_path FROM games WHERE project_id=?',(metadata['project_id'],)).fetchone()[0]
    record=read(store/record_path);record['discovery']['endpoint']='https://api.neon-arcade.ai/loomix/playable/project/detail';record['discovery']['basis']='actual captured device detail; not the fixed public noauth feed';c.save(store/record_path,record)
    print(json.dumps({'projectId':metadata['project_id'],'sourceStore':str(store),'deviceRequests':'captured separately'}))
def bundle(run,game,site):
    review=read(game/'review.json');metadata=read(game/'metadata.json');project=metadata['project_id'];version=metadata['version_id'];entry=metadata['entry_url']
    case=read(game/'case.json');before=read(site/'data.json');rank=len(before['games'])+1
    assert all(g['id']!=project for g in before['games']),'Already in evidence list'
    store=run/'source-store';record=read(store/'records'/project/version/'record.json');hashes=sorted({f['sha256']for f in record['source']['files']})
    assert review['projectId']==project and review['versionId']==version and review['sourceHashes']==hashes,'Review is not bound to current exact source set'
    assert review.get('reviewer') and review.get('reviewedAt') and review.get('sourceRefs'),'Explicit source review required'
    texts={f['sha256']:gzip.decompress((store/f['artifact']).read_bytes()).decode(errors='replace') for f in record['source']['files']}
    for ref in review['sourceRefs']:
        assert ref['sha256']in texts and ref['excerpt']in texts[ref['sha256']],'Source quote must match archived bytes'
    for field in ['coreLoop','inputs','objective','scoring','endCondition']:assert review.get('gameplay',{}).get(field),'Missing gameplay field: '+field
    for field in ['origin','originConfidence','originEvidence','engine','engineEvidence','gameplaySummary','gameplayEvidence','implementation','runtimeStatus','runtimeNotes','performance','performanceBoundary','performanceSummary']:assert review['analysis'].get(field),field
    actions=review['actions'];declared={a['id']for a in case['actions']};assert {a['id']for a in actions}==declared
    def receipt(label):return read(run/'receipts'/(label+'.json'))
    for action in actions:assert receipt(action['receipt'])['exit_code']==0
    start=min(epoch(receipt(a['receipt'])['startedAt'])for a in actions)
    state=read(run/'capture'/review['cdpSnapshot']);assert any(t['url']==entry for t in state['targets']),'Wrong device WebView'
    end=epoch(state['capturedAt']);assert end>start
    validate_action_windows(actions,receipt,end)
    events=[json.loads(x)for x in (run/'capture/cdp-events.ndjson').read_text().splitlines()]
    events=[r for r in events if r.get('pageUrl')==entry and start<=epoch(r['at'])<=end]
    urls={r['url']for r in events if r.get('url')};base=entry.rsplit('/',1)[0]+'/'
    network=[];detail_bound=False
    for line in (run/'capture/network.ndjson').read_text().splitlines():
        row=json.loads(line);at=row.get('responseAt',row.get('requestAt',0))
        if not start<=at<=end:continue
        serialized=json.dumps(row);own_project=project in serialized;own_site=row.get('url','').startswith(base);correlated=row.get('url')in urls;common=row.get('host')=='api.neon-arcade.ai'
        if row.get('path')=='/loomix/playable/project/detail' and own_project and version in serialized and entry in serialized:detail_bound=True
        if own_project or own_site or correlated or common:
            row['gameAttribution']='project-id' if own_project else 'game-site' if own_site else 'WebView-CDP' if correlated else 'app-common-in-window';network.append(row)
    assert detail_bound,'No actual device detail request/response binding project, version and URL'
    native=[]
    for line in (run/'logcat-all.raw.txt').open(errors='replace'):
        m=re.match(r'\s*(\d+\.\d+)\s+(\d+)\s+(\d+)\s+([VDIWEF])\s+([^:]+):\s?(.*)',line)
        if not m or int(m[2])!=review['appPid'] or not start<=float(m[1])<=end:continue
        message=m[6]
        if c.SECRET.search(message) or re.search(r'eyJ[\w-]+\.[\w-]+\.',message):continue
        message=re.sub(r'https?://[^\s]+',lambda u:c.clean(u[0]),message)
        native.append({'at':float(m[1]),'pid':int(m[2]),'tid':int(m[3]),'level':m[4],'tag':m[5].strip(),'message':message})
    assert native and network and events,'Empty runtime evidence; not eligible'
    folder=site/'evidence'/f'{rank:02d}';folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    write(folder/'metadata.json',metadata);write(folder/'native-logs.json',native);write(folder/'api.json',network);write(folder/'webview-events.json',events);write(folder/'webview-state.json',state)
    sources=[]
    for f in record['source']['files']:
        body=gzip.decompress((store/f['artifact']).read_bytes());assert hashlib.sha256(body).hexdigest()==f['sha256']
        name=urllib.parse.urlsplit(f['url']).path.rsplit('/',1)[-1];destination=folder/'source'/(name if name.endswith('.json')else name+'.txt');destination.parent.mkdir(exist_ok=True)
        published=publish_source(body,name,destination)
        sources.append({'name':name,'url':f['url'],'artifact':str(destination.relative_to(site)),'sha256':f['sha256'],'bytes':len(body),**published})
    assert any(f['url']==entry for f in record['source']['files'])
    write(folder/'asset-downloads.json',{'scope':'supplemental public source GET; not device traffic','files':record['source']['files'],'failures':record['source']['failures'],'sourceGraphComplete':record['source']['completeDeclaredSourceGraph']})
    c.check_url(metadata['cover_url'])
    with c.OPENER.open(metadata['cover_url'],timeout=30)as response:body=response.read(8*1024*1024+1)
    assert 0<len(body)<=8*1024*1024;(folder/'cover.png').write_bytes(body)
    shutil.copyfile(game/review['finalScreen'],folder/'screen.png')
    for file in review.get('screenshots',[]):shutil.copyfile(game/file,folder/file)
    endpoints=collections.defaultdict(list)
    for row in network:
        if '/loomix/'in row.get('path',''):endpoints[row['host']+row['path']].append(row)
    api=[{'endpoint':key,'count':len(rows),'http':sorted({str(r.get('status'))for r in rows}),'businessCodes':sorted({str(r['responseJson']['code'])for r in rows if isinstance(r.get('responseJson'),dict)and'code'in r['responseJson']})}for key,rows in endpoints.items()]
    errors=[r for r in native if r['level']in['E','F']or re.search('Uncaught |Failed to load|ReferenceError|SyntaxError',r['message'])]
    for name in review.get('extraEvidence',{}).values():
        file=(game/name).resolve();assert file.is_relative_to(game)
        write(folder/file.name,read(file))
    prefix=str(folder.relative_to(site))+'/'
    candidate={'rank':rank,'id':project,'versionId':version,'title':metadata['title'],'entryUrl':entry,'coverUrl':metadata['cover_url'],'cover':prefix+'cover.png','screenshot':prefix+'screen.png','runtimeType':metadata['runtime_type'],'importStatus':metadata.get('runtime_spec',{}).get('file_info',{}).get('git_publish_status'),'window':{'start':stamp(start),'end':stamp(end)},'sources':sources,'evidence':{k:prefix+v for k,v in{'metadata':'metadata.json','api':'api.json','logs':'native-logs.json','cdp':'webview-state.json','events':'webview-events.json','downloads':'asset-downloads.json','actions':'actions.json','trace':'trace.json','report':'report.json','review':'source-review.json'}.items()},'counts':{'nativeLogs':len(native),'webviewEvents':len(events),'networkFlows':len(network),'apiRequests':sum(r.get('host')=='api.neon-arcade.ai'for r in network),'errors':len(errors)},'errors':errors[:12],'apiEndpoints':api,'globals':[t.get('data',{}).get('globals',{})for t in state['targets']],'analysis':review['analysis']}
    candidate['analysis']['gameplay']=review['gameplay']
    candidate['evidence'].update({key:prefix+Path(name).name for key,name in review.get('extraEvidence',{}).items()})
    candidate['analysis']['runtimeNotes'].append('网络归属计数：'+json.dumps(dict(collections.Counter(r['gameAttribution']for r in network)),ensure_ascii=False)+'；App 通用心跳不等于游戏自有业务 API。')
    write(game/'candidate-game.json',candidate);write(folder/'source-review.json',review);write(folder/'actions.json',{a['id']:receipt(a['receipt'])for a in actions})
    session=review['controllerSession'];trace_events=[]
    for action in actions:
        action_receipt=receipt(action['receipt']);at=epoch(action_receipt['startedAt']);trace_events.append({'kind':'action','id':action['id'],'receiptRef':action['receipt'],'receiptArtifactPath':str(run/'receipts'/(action['receipt']+'.json')),'outcome':'succeeded','sessionId':session,'at':action_receipt['startedAt']})
        logs=[r for r in native if r['at']>=at];flows=[r for r in network if r.get('responseAt',r.get('requestAt',0))>=at];assert logs and flows,'Action lacks subsequent native/network capture'
        refs=[]
        for source,path,observed in [('log',folder/'native-logs.json',stamp(logs[-1]['at'])),('network',folder/'api.json',stamp(flows[-1].get('responseAt',flows[-1]['requestAt']))),('ui',run/'receipts'/(action['uiReceipt']+'.json'),receipt(action['uiReceipt'])['finishedAt']),('screenshot',game/action['screenshot'],receipt(action['screenReceipt'])['finishedAt'])]:
            ref=action['id']+'-'+source;refs.append(ref);trace_events.append({'kind':'evidence','source':source,'ref':ref,'actionId':action['id'],'sessionId':session,'at':observed,'artifactPath':str(path)})
        check=next(x for x in case['checks']if x['afterAction']==action['id'])
        trace_events.append({'kind':'observation','check':check['id'],'outcome':action['reviewOutcome'],'refs':refs,'sessionId':session,'at':stamp(end),'basis':action['basis']})
    trace={'schema':'loopit-device-trace/2','caseId':case['id'],'platform':'android','app':'ai.fungen.android','provider':trace_provider([receipt(a['receipt'])for a in actions]),'sessionId':session,'deviceId':review['deviceId'],'buildId':review['buildId'],'condition':'verbose-debug-capture','startedAt':stamp(start),'finishedAt':stamp(end),'events':trace_events}
    write(game/'trace.json',trace,identity=True)
    print(json.dumps({'candidate':candidate['title'],'rank':rank,'runtimeCounts':candidate['counts'],'notYetInList':True},ensure_ascii=False))
def validate_candidate(candidate,site):
    site=site.resolve()
    for name in ['nativeLogs','networkFlows','webviewEvents','apiRequests']:
        assert candidate.get('counts',{}).get(name,0)>0,'Empty runtime evidence: '+name
    for name in ['origin','originEvidence','engine','engineEvidence','gameplaySummary','gameplayEvidence','runtimeStatus']:
        assert candidate.get('analysis',{}).get(name),'Missing reviewed analysis: '+name
    assert candidate.get('sources'),'Missing source archive'
    for name,key in [('nativeLogs','logs'),('networkFlows','api'),('webviewEvents','events')]:
        path=(site/candidate['evidence'][key]).resolve();assert path.is_relative_to(site)
        assert len(read(path))==candidate['counts'][name],'Counts differ from actual evidence: '+name
    for relative in [*candidate['evidence'].values(),*[f['artifact']for f in candidate['sources']],candidate['screenshot'],candidate['cover']]:
        path=(site/relative).resolve();assert path.is_relative_to(site)and path.is_file()and path.stat().st_size>0,relative

def accept(game,site):
    review=read(game/'review.json');case=read(game/'case.json');trace=read(game/'trace.json');report=read(game/'report.json');candidate=read(game/'candidate-game.json')
    verifier=Path('/Users/buyi/.codex/skills/loopit-device-harness/scripts');sys.path.insert(0,str(verifier));from verify import evaluate
    assert evaluate(case,trace)==report and report['status']=='pass'and not report['problems'],'Current evidence verification must pass'
    assert trace['deviceId']==review['deviceId']and trace['buildId']==review['buildId']
    path=site/'data.json';data=read(path);assert len(data['games'])+1==candidate['rank']and all(g['id']!=candidate['id']for g in data['games'])
    for kind in ['trace','report']:shutil.copyfile(game/(kind+'.json'),site/candidate['evidence'][kind])
    validate_candidate(candidate,site)
    metadata=read(game/'metadata.json');assert candidate['id']==metadata['project_id']and candidate['versionId']==metadata['version_id']and candidate['entryUrl']==metadata['entry_url']
    record=read(game.parents[1]/'source-store/records'/candidate['id']/candidate['versionId']/'record.json')
    assert review['sourceHashes']==sorted({f['sha256']for f in record['source']['files']})==sorted({f['sha256']for f in candidate['sources']})
    for f in record['source']['files']:
        body=gzip.decompress((game.parents[1]/'source-store'/f['artifact']).read_bytes());assert hashlib.sha256(body).hexdigest()==f['sha256']
    write(game/'site-data-before.json',data,identity=True)
    data['games'].append(candidate);data['collectedAt']=c.utc();data['scope']='首批 10 款设备实测保留，按实际操作逐款补齐后追加。后台 API/源码候选不计入本列表；每款的实际到达状态与缺口见详情。'
    temp=path.with_suffix('.next');write(temp,data,identity=True);temp.replace(path)
    write(game/'accepted.json',{'acceptedAt':c.utc(),'projectId':candidate['id'],'rank':candidate['rank'],'listGames':len(data['games']),'verdict':report['status']})
    # Pending milestone records never imply a conversation message was sent.
    queue_milestones(game.parents[2],len(data['games']))
    print(json.dumps({'accepted':candidate['title'],'total':len(data['games']),'url':'http://127.0.0.1:18770/#game-'+candidate['id']},ensure_ascii=False))
def queue_milestones(campaign,total):
    policy_path=campaign/'notification-policy.json'
    if not policy_path.exists():return
    policy=read(policy_path);interval=policy.get('interval',100);delivered=policy.get('lastDeliveredMilestone',0)
    for milestone in range((delivered//interval+1)*interval,total+1,interval):
        path=campaign/'notifications'/f'evidence-{milestone:06d}.json'
        if not path.exists():write(path,{'at':c.utc(),'milestone':milestone,'runtimeEvidenceGamesObserved':total,'delivery':'pending conversation notification','sent':False,'unit':'accepted runtime evidence games; no static candidates'})

def main():
    p=argparse.ArgumentParser();p.add_argument('command',choices=['source','bundle','accept']);p.add_argument('--run-dir',required=True);p.add_argument('--game-dir',required=True);p.add_argument('--site-dir');args=p.parse_args();run=Path(args.run_dir).resolve();game=Path(args.game_dir).resolve();assert game.is_relative_to(run),'game directory outside run'
    if args.command=='source':source(run,game)
    else:
        site=Path(args.site_dir).resolve()
        if args.command=='bundle':bundle(run,game,site)
        else:accept(game,site)
if __name__=='__main__':main()
