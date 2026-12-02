#!/usr/bin/env python3
"""Bounded, resumable Hot-feed evidence collector. Does not execute game code."""
import argparse
import concurrent.futures
import contextlib
import datetime as dt
import fcntl
import gzip
import hashlib
from html.parser import HTMLParser
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

API='https://api.neon-arcade.ai/loomix/discover/for_category_v2'
ANALYZER_VERSION='2'
SECRET=re.compile(r'token|password|cookie|authorization|secret|phone|email|device.?id|user.?id|signature|session|account|credential|api.?key|player.?id|sharedByPlayer|shareId',re.I)
SOURCE=re.compile(r'\.(?:html?|m?js|json|wasm|css|svg|glsl|vert|frag)(?:\.(?:br|gz))?$',re.I)
GRAPH_POLICY='literal-source-edges-with-css-2'
HEADERS={'content-type':'application/json','platform':'android','app-id':'ai.fungen.android','app-tag':'1','app-version':'2.9.1','app-build':'57','app-channel':'googlePlay','env':'prod','locale':'en-US','device-id':'gamewave-public-research-20261109','user-agent':'GameWave-public-evidence-research/1.0'}
LOCAL=threading.local(); RATE_LOCK=threading.Lock(); NEXT_REQUEST=0.0

def utc():return dt.datetime.now(dt.timezone.utc).isoformat()
def clean(value):
    if isinstance(value,dict):return {k:'[REDACTED]' if SECRET.search(k) else clean(v) for k,v in value.items()}
    if isinstance(value,list):return [clean(v) for v in value]
    if isinstance(value,str):
        if re.search(r'eyJ[\w-]+\.[\w-]+\.',value):return '[REDACTED]'
        if value.startswith(('https://','http://')):
            u=urllib.parse.urlsplit(value);return urllib.parse.urlunsplit((u.scheme,u.netloc,u.path,urllib.parse.urlencode([(k,'[REDACTED]' if SECRET.search(k) else v) for k,v in urllib.parse.parse_qsl(u.query)]),''))
        if value.lstrip().startswith(('{','[')):
            try:return clean(json.loads(value))
            except ValueError:pass
    return value
def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    descriptor,name=tempfile.mkstemp(prefix=path.name+'.',suffix='.tmp',dir=path.parent)
    os.close(descriptor);temporary=Path(name)
    temporary.write_text(json.dumps(clean(value),ensure_ascii=False,indent=2));temporary.chmod(0o600);os.replace(temporary,path)
@contextlib.contextmanager
def database(root):
    conn=sqlite3.connect(root/'catalog.sqlite3',timeout=30)
    conn.row_factory=sqlite3.Row;conn.execute('PRAGMA busy_timeout=30000')
    try:
        with conn:yield conn
    finally:conn.close()
def setup(root):
    root.mkdir(parents=True,exist_ok=True,mode=0o700)
    with database(root) as c:
        c.execute('PRAGMA journal_mode=WAL')
        c.executescript('''CREATE TABLE IF NOT EXISTS games(project_id TEXT PRIMARY KEY,version_id TEXT,title TEXT,entry_url TEXT,metadata_json TEXT,first_seen TEXT,last_seen TEXT,page_num INTEGER,status TEXT DEFAULT 'pending',attempts INTEGER DEFAULT 0,record_path TEXT,error TEXT);
        CREATE TABLE IF NOT EXISTS pages(id INTEGER PRIMARY KEY,at TEXT,epoch INTEGER,page_num INTEGER,item_count INTEGER,new_count INTEGER,fingerprint TEXT,http_status INTEGER,business_code TEXT,artifact TEXT,error TEXT);
        CREATE TABLE IF NOT EXISTS requests(id INTEGER PRIMARY KEY,at TEXT,project_id TEXT,url TEXT,method TEXT,status INTEGER,bytes INTEGER,sha256 TEXT,artifact TEXT,error TEXT,content_type TEXT,duration_ms INTEGER);
        CREATE TABLE IF NOT EXISTS assets(url TEXT PRIMARY KEY,sha256 TEXT,artifact TEXT,status INTEGER,bytes INTEGER,content_type TEXT);
        CREATE TABLE IF NOT EXISTS observations(id INTEGER PRIMARY KEY,at TEXT,kind TEXT,detail_json TEXT);''')
        c.execute('CREATE TABLE IF NOT EXISTS versions(project_id TEXT,version_id TEXT,entry_url TEXT,metadata_json TEXT,first_seen TEXT,last_seen TEXT,status TEXT,record_path TEXT,PRIMARY KEY(project_id,version_id))')
        c.execute('INSERT OR IGNORE INTO versions SELECT project_id,version_id,entry_url,metadata_json,first_seen,last_seen,status,record_path FROM games')
    for name in ['api','records','blobs','logs','http']: (root/name).mkdir(exist_ok=True,mode=0o700)
    if not (root/'request-profile.json').exists():
        save(root/'request-profile.json',{'createdAt':utc(),'profile':'fixed-public-noauth-android-2.9.1-enUS','headers':HEADERS,'headerPolicy':'device-id is a fixed synthetic research profile; redacted in presentation','collectorSha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()})
def check_url(url):
    u=urllib.parse.urlsplit(url)
    if u.scheme not in ['https','http'] or u.username or u.password or not u.hostname:raise ValueError('not a public HTTP URL')
    host=u.hostname.lower()
    if host=='localhost' or host.endswith(('.local','.internal')):raise ValueError('local host excluded')
    addresses={a[4][0] for a in socket.getaddrinfo(host,u.port or (443 if u.scheme=='https' else 80),type=socket.SOCK_STREAM)}
    if not addresses or any(not ipaddress.ip_address(a).is_global for a in addresses):raise ValueError('non-public destination excluded')
    return u
class Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        check_url(newurl)
        return super().redirect_request(req,fp,code,msg,headers,newurl)
OPENER=urllib.request.build_opener(Redirects)
def wait(config,root,seconds):
    until=min(time.time()+seconds,config['deadlineEpoch'])
    while True:
        if (root/'STOP').exists():return False
        remaining=until-time.time()
        if remaining<=0:break
        time.sleep(min(1,remaining))
    return time.time()<config['deadlineEpoch'] and not (root/'STOP').exists()
def rate(config,root):
    global NEXT_REQUEST
    with RATE_LOCK:
        tick=time.monotonic();delay=max(0,NEXT_REQUEST-tick)
        NEXT_REQUEST=max(tick,NEXT_REQUEST)+1/config['requestsPerSecond']
    if delay and not wait(config,root,delay):raise RuntimeError('deadline or STOP')
def fetch(url,config,root,project_id=None,payload=None):
    check_url(url)
    for attempt in range(5):
        if time.time()>=config['deadlineEpoch'] or (root/'STOP').exists():raise RuntimeError('deadline or STOP')
        if shutil.disk_usage(root).free<config['minFreeBytes']:raise RuntimeError('disk free-space floor reached')
        rate(config,root);started=time.monotonic();at=utc()
        headers=HEADERS if payload is not None else {'User-Agent':HEADERS['user-agent'],'Accept-Encoding':'identity'}
        request=urllib.request.Request(url,data=json.dumps(payload).encode() if payload is not None else None,headers=headers)
        try:
            with OPENER.open(request,timeout=35) as response:
                body=response.read(config['maxFileBytes']+1)
                if len(body)>config['maxFileBytes']:raise ValueError('file exceeds per-file bound')
                content_type=response.headers.get('content-type','');status=response.status
                final_url=response.geturl();response_headers={k:response.headers[k] for k in ['Content-Type','Content-Length','Content-Encoding','ETag','Last-Modified','Cache-Control'] if k in response.headers}
            digest=hashlib.sha256(body).hexdigest()
            with database(root) as c:
                cur=c.execute('INSERT INTO requests(at,project_id,url,method,status,bytes,sha256,content_type,duration_ms) VALUES(?,?,?,?,?,?,?,?,?)',(at,project_id,clean(url),'POST' if payload else 'GET',status,len(body),digest,content_type,round((time.monotonic()-started)*1000)))
                request_id=cur.lastrowid;artifact='http/'+str(request_id)+'.json'
                c.execute('UPDATE requests SET artifact=? WHERE id=?',(artifact,request_id))
            LOCAL.receipt={'requestId':request_id,'at':at,'projectId':project_id,'url':url,'finalUrl':final_url,'method':'POST' if payload else 'GET','status':status,'responseHeaders':response_headers,'bodySha256':digest,'bodyBytes':len(body),'profileArtifact':'request-profile.json' if payload else None,'bodyArtifact':None}
            save(root/artifact,LOCAL.receipt)
            return body,content_type,status
        except urllib.error.HTTPError as error:
            retry=error.headers.get('Retry-After','')
            with database(root) as c:c.execute('INSERT INTO requests(at,project_id,url,method,status,error,duration_ms) VALUES(?,?,?,?,?,?,?)',(at,project_id,clean(url),'POST' if payload else 'GET',error.code,str(error),round((time.monotonic()-started)*1000)))
            if error.code==429 or error.code>=500:
                delay=float(retry) if retry.isdigit() else min(300,10*2**attempt)
                save(root/'backoff.json',{'at':at,'host':urllib.parse.urlsplit(url).hostname,'status':error.code,'retrySeconds':delay})
                if not wait(config,root,delay):raise RuntimeError('deadline during backoff')
                continue
            raise
        except (urllib.error.URLError,TimeoutError,OSError) as error:
            with database(root) as c:c.execute('INSERT INTO requests(at,project_id,url,method,error,duration_ms) VALUES(?,?,?,?,?,?)',(at,project_id,clean(url),'POST' if payload else 'GET',type(error).__name__,round((time.monotonic()-started)*1000)))
            if attempt==4:raise
            if not wait(config,root,min(60,2**attempt)):raise RuntimeError('deadline during retry')
    raise RuntimeError('retry budget exhausted')
def blob(root,body):
    sha=hashlib.sha256(body).hexdigest();path=root/'blobs'/sha[:2]/(sha+'.gz')
    if not path.exists():
        path.parent.mkdir(exist_ok=True,mode=0o700)
        fd,name=tempfile.mkstemp(prefix=sha+'.',dir=path.parent);os.close(fd)
        temporary=Path(name)
        try:
            with gzip.GzipFile(filename=str(temporary),mode='wb',mtime=0) as out:out.write(body)
            temporary.chmod(0o600);os.replace(temporary,path)
        finally:
            if temporary.exists():temporary.unlink()
    return sha,str(path.relative_to(root))
def asset(url,config,root,project):
    with database(root) as c:cached=c.execute('SELECT * FROM assets WHERE url=?',(url,)).fetchone()
    if cached and cached['artifact'] and (root/cached['artifact']).exists():
        return gzip.decompress((root/cached['artifact']).read_bytes()),dict(cached)
    body,ctype,status=fetch(url,config,root,project)
    sha,path=blob(root,body)
    info={'url':url,'sha256':sha,'artifact':path,'status':status,'bytes':len(body),'content_type':ctype,'requestId':LOCAL.receipt['requestId']}
    LOCAL.receipt['bodyArtifact']=path;save(root/'http'/f"{LOCAL.receipt['requestId']}.json",LOCAL.receipt)
    with database(root) as c:c.execute('INSERT OR REPLACE INTO assets VALUES(?,?,?,?,?,?)',(url,sha,path,status,len(body),ctype))
    return body,info
class References(HTMLParser):
    def __init__(self):super().__init__();self.urls=[];self.text=[];self.base=None;self.imports={};self._import_map=False
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='script':self._import_map=a.get('type')in ['importmap','systemjs-importmap']
        if tag=='base' and a.get('href') and self.base is None:self.base=a['href']
        if tag in ['script','iframe'] and a.get('src'):self.urls.append(a['src'])
        if tag=='link' and a.get('href') and (a.get('rel')in ['modulepreload','preload','stylesheet']):self.urls.append(a['href'])
    def handle_data(self,data):
        if self._import_map:
            try:
                parsed=json.loads(data)
                self.imports.update({k:v for k,v in (parsed.get('imports')or{}).items() if isinstance(v,str)})
            except (ValueError,AttributeError):pass
        if len(data)<1000 and data.strip():self.text.append(data.strip())
    def handle_endtag(self,tag):
        if tag=='script':self._import_map=False
def dependencies(text,url,document_base,is_html=False,module_map=None):
    if module_map is None:module_map={}
    found=[];resolved_base=document_base
    if is_html:
        parser=References();parser.feed(text)
        resolved_base=urllib.parse.urljoin(url,parser.base) if parser.base else url
        module_map.update({key:urllib.parse.urljoin(resolved_base,value) for key,value in parser.imports.items()})
        found.extend((urllib.parse.urljoin(resolved_base,name),'html-src') for name in parser.urls)
    patterns=[(r'\bimport\s*\(\s*[\x22\x27]([^\x22\x27]+)[\x22\x27]','dynamic-import',url),
              (r'\bimport\s+(?:[^;\n]*?\bfrom\s*)?[\x22\x27]([^\x22\x27]+)[\x22\x27]','module-import',url),
              (r'\bimportScripts\s*\(\s*[\x22\x27]([^\x22\x27]+)[\x22\x27]','worker-import',url),
              (r'\bnew\s+URL\s*\(\s*[\x22\x27]([^\x22\x27]+)[\x22\x27]','url-import',url),
              (r'\bfetch\s*\(\s*[\x22\x27]([^\x22\x27]+)[\x22\x27]','literal-fetch',resolved_base),
              (r'\bnew\s+(?:Shared)?Worker\s*\(\s*[\x22\x27]([^\x22\x27]+)[\x22\x27]','literal-worker',resolved_base),
              (r'\bworkerMainUrl\s*:\s*[\x22\x27]([^\x22\x27]+)[\x22\x27]','worker-main-config',url)]
    for pattern,kind,base in patterns:
        for name in re.findall(pattern,text):
            mapped=name
            if kind in ['module-import','dynamic-import'] and not name.startswith(('./','../','/','http:','https:','data:')):
                if name in module_map:mapped=module_map[name]
                else:
                    prefix=next((key for key in sorted(module_map,key=len,reverse=True) if key.endswith('/') and name.startswith(key)),None)
                    if prefix:mapped=module_map[prefix]+name[len(prefix):]
                    else:
                        found.append(('unresolved-bare-module:'+name,'unresolved-module'));continue
            found.append((urllib.parse.urljoin(base,mapped),kind))
    return [(target,kind) for target,kind in found if kind=='unresolved-module' or SOURCE.search(urllib.parse.urlsplit(target).path)],resolved_base
def identify(documents,metadata):
    evidence=[];texts='\n'.join(text[:3_000_000] for _,text in documents)
    markers=[('Unity WebGL',r'createUnityInstance|UnityLoader\.instantiate'),('Fancade / Emscripten WASM',r'fancade\.css|DRIVE_MAD_ASSET_BASE'),('Construct 3',r'Generated by Construct 3|C3_CreateRuntime|[\x22\x27]Construct 3[\x22\x27]'),('Construct 2',r'Construct 2|cr_createRuntime'),('Cocos2d-JS',r'ENGINE_VERSION\s*=\s*[\x22\x27]Cocos2d-JS\b'),('Cocos Creator',r'cc\._RF\.|cc\._decorator|Cocos Creator v\d'),('Phaser',r'new Phaser\.Game|Phaser\.AUTO'),('PixiJS',r'new PIXI\.Application|PIXI\.VERSION'),('Babylon.js',r'new BABYLON\.Engine'),('Three.js',r'THREE\.WebGLRenderer|isWebGLRenderer|three\.js r\d+|\bthree(?:\.min)?[a-zA-Z0-9._-]*\.m?js\b'),('Canvas 2D',r'getContext\s*\(\s*[\x22\x27]2d[\x22\x27]\s*[,)]')]
    engines=[]
    for label,pattern in markers:
        for url,text in documents:
            if urllib.parse.urlsplit(url).path.lower().endswith(('.css','.json','.svg','.glsl','.vert','.frag')):continue
            m=re.search(pattern,text,re.I)
            if m:
                engines.append(label);evidence.append({'engine':label,'sourceUrl':url,'offset':m.start(),'excerpt':text[max(0,m.start()-60):m.end()+100]});break
    if not engines:engines=['DOM / unclassified JavaScript']
    origins=[]
    for url,text in documents:
        if urllib.parse.urlsplit(url).path.endswith('.json'):
            try:
                item=json.loads(text)
                if isinstance(item,dict) and item.get('provider') and any(isinstance(item.get(k),str) and item[k].startswith(('https://','http://')) for k in ['source','shareUrl','playableUrl']):
                    origins.append({'provider':item['provider'],'source':item.get('source') or item.get('shareUrl') or item.get('playableUrl'),'evidenceUrl':url,'basis':'public import manifest'})
            except ValueError:pass
    signals=[]
    for label,pattern in [('Loopit',r'__LoopitRuntime__|__LeapBridge|cdn-cf\.loopit\.me/public/game/'),('Aippy',r'Aippy Runtime|aippyListener|share\.aippy\.ai'),('Astrocade',r'Localized from Astrocade|astrocade\.com/games/'),('YYG/Yiv',r'\bYYGGames\b|https?://(?:www\.)?yiv\.com\b'),('Fancade',r'fancade\.css|DRIVE_MAD_ASSET_BASE')]:
        m=re.search(pattern,texts,re.I)
        if m:signals.append({'name':label,'basis':'source fingerprint, not by itself proof of download origin','excerpt':texts[max(0,m.start()-45):m.end()+90]})
    info=(metadata.get('runtime_spec')or{}).get('file_info')or{}
    channel='external_import (metadata)' if info.get('git_publish_status')=='source_imported' or origins else 'unconfirmed production channel'
    description=metadata.get('description')or info.get('desc')or info.get('game_design_summary')or''
    mechanics=[]
    for label,pattern in [('跳跃',r'\bjump(?:ing)?\b|跳跃'),('碰撞/物理',r'\bphysics\b|物理|碰撞'),('得分',r'\bscore\b|得分'),('关卡',r'\blevels?\b|关卡'),('触屏控制',r'\bjoystick\b|触屏|摇杆'),('合成/合并',r'\bmerg(?:e|ing)\b|合并|合成'),('多人联网线索',r'\bmultiplayer\b|多人')]:
        m=re.search(pattern,description,re.I)
        if m:mechanics.append({'mechanic':label,'basis':'API description wording only; not source/runtime verification','excerpt':description[max(0,m.start()-40):m.end()+70]})
    return {'engine':{'primary':engines[0],'detected':engines,'evidence':evidence,'confidence':'source-marker' if evidence else 'unclassified'},'overview':{'text':description,'basis':'API description / project metadata','reviewed':False},'gameplay':{'summary':description,'basis':'metadata-backed preliminary extraction','mechanicSignals':mechanics,'reviewStatus':'needs semantic review; no fabricated completion rules'},'provenance':{'confirmedImports':origins,'signals':signals,'status':'import-record' if origins else 'source-clues' if signals else 'unknown','productionChannel':channel,'modelMetadata':(metadata.get('runtime_spec')or{}).get('model'),'caveat':'model label is not proof the full game was generated or rewritten; provenance does not establish licensing'}}
def collect_game(row,config,root):
    project=row['project_id'];metadata=json.loads(row['metadata_json']);entry=row['entry_url'];info=(metadata.get('runtime_spec')or{}).get('file_info')or{}
    wanted=[entry]
    wanted.extend(urllib.parse.urljoin(entry,name) for name in (info.get('files')or[]) if isinstance(name,str) and SOURCE.search(name))
    wanted.append(urllib.parse.urljoin(entry,'manifest.json'))
    todo=list(dict.fromkeys(wanted));seen=set();files=[];documents=[];failures=[];edges=[];document_base=entry;module_map={};unresolved_modules=[]
    while todo and len(seen)<config['maxSourcesPerGame']:
        url=urllib.parse.urldefrag(todo.pop(0))[0]
        if url in seen:continue
        seen.add(url)
        try:
            body,receipt=asset(url,config,root,project);files.append(receipt)
            if 'wasm' not in urllib.parse.urlsplit(url).path.lower():
                text=body.decode('utf-8',errors='replace');documents.append((url,text))
                found,base=dependencies(text,url,document_base,url==entry or '.html' in urllib.parse.urlsplit(url).path,module_map)
                if url==entry:document_base=base
                for target,kind in found:
                    edges.append({'from':url,'to':target,'reason':kind})
                    if kind=='unresolved-module':unresolved_modules.append({'from':url,'specifier':target.removeprefix('unresolved-bare-module:')});continue
                    if target not in seen:todo.append(target)
        except Exception as error:
            if any(s in str(error) for s in ['deadline or STOP','disk free-space']):raise
            failures.append({'url':clean(url),'error':str(error)[:250]})
            if url==entry:raise RuntimeError('entry fetch failed: '+str(error))
    analysis=identify(documents,metadata)
    unresolved=[target for target in todo if target not in seen]+['unresolved-bare-module:'+r['specifier'] for r in unresolved_modules]
    source_complete=not unresolved and not [f for f in failures if not f['url'].endswith('/manifest.json')]
    record={'schema':'gamewave-evidence/1','analyzerVersion':ANALYZER_VERSION,'projectId':project,'versionId':row['version_id'],'title':row['title'],'entryUrl':entry,'coverUrl':metadata.get('cover_url'),'collectedAt':utc(),'discovery':{'endpoint':API,'profile':config['profile'],'page':row['page_num'],'firstSeenAt':row['first_seen']},'metadata':metadata,'source':{'files':files,'failures':failures,'dependencyEdges':edges,'documentBaseUrl':document_base,'graphPolicyVersion':GRAPH_POLICY,'truncated':bool(unresolved),'unresolvedDiscoveredUrls':unresolved,'completeDeclaredSourceGraph':source_complete,'sourceCodeExecuted':False},**analysis,'runtime':{'status':'not-device-executed','trace':None,'nativeLog':None,'apiCapture':'discovery and public source-fetch receipts only; device game APIs are a separate source'},'quality':{'entryFetched':True,'hasSourceHash':True,'sourceGraphComplete':source_complete,'engineClassified':analysis['engine']['confidence']!='unclassified','gameplayReview':'pending','provenanceKnown':analysis['provenance']['status']=='import-record'}}
    version=re.sub(r'[^a-zA-Z0-9_-]','_',row['version_id']or'unknown')
    path=root/'records'/project/version/'record.json'
    if path.exists():
        old=json.loads(path.read_text());review=old.get('review',{})
        if review.get('sourceHashes')==sorted({s['sha256'] for s in files}) and review.get('analyzerVersion')==ANALYZER_VERSION and old.get('versionId')==row['version_id']:
            record['review']=review;record['gameplay']=old['gameplay'];record['overview']=old['overview'];record['quality']['gameplayReview']='reviewed'
            if review.get('engineOverride'):record['engine']=old['engine'];record['quality']['engineClassified']=True
    save(path,record)
    with database(root) as c:
        c.execute('UPDATE games SET status=?,record_path=?,error=NULL WHERE project_id=? AND version_id=?',('collected' if source_complete else 'partial',str(path.relative_to(root)),project,row['version_id']))
        c.execute('UPDATE versions SET status=?,record_path=? WHERE project_id=? AND version_id=?',('collected' if source_complete else 'partial',str(path.relative_to(root)),project,row['version_id']))
def worker(config,root,stop_event=None):
    while time.time()<config['deadlineEpoch'] and not (root/'STOP').exists() and not (stop_event and stop_event.is_set()):
        with database(root) as c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute("SELECT * FROM games WHERE status='pending' ORDER BY first_seen LIMIT 1").fetchone()
            if row:c.execute("UPDATE games SET status='processing',attempts=attempts+1 WHERE project_id=?",(row['project_id'],))
        if not row:
            wait(config,root,1);continue
        try:collect_game(row,config,root)
        except Exception as error:
            interrupted='deadline or STOP'in str(error)
            with database(root) as c:c.execute('UPDATE games SET status=?,error=? WHERE project_id=?',('pending' if interrupted or (row['attempts']<2 and 'disk'not in str(error)) else 'failed',str(error)[:400],row['project_id']))
            if 'disk'in str(error):save(root/'storage-blocker.json',{'at':utc(),'error':str(error)});wait(config,root,60)
def walk_games(value):
    if isinstance(value,dict):
        if value.get('project_id') and value.get('entry_url'):yield value
        else:
            for child in value.values():yield from walk_games(child)
    elif isinstance(value,list):
        for child in value:yield from walk_games(child)
def status(root,config=None):
    config=config or json.loads((root/'config.json').read_text())
    with database(root) as c:
        counts={r[0]:r[1] for r in c.execute('SELECT status,count(*) FROM games GROUP BY status')}
        page=c.execute('SELECT count(*),max(page_num),sum(new_count) FROM pages').fetchone()
        requests=c.execute('SELECT count(*),sum(bytes) FROM requests').fetchone()
    result={'schema':'gamewave-campaign-status/1','updatedAt':utc(),'startedAt':config['startedAt'],'deadline':dt.datetime.fromtimestamp(config['deadlineEpoch'],dt.timezone.utc).isoformat(),'targetUniqueGames':config['targetUniqueGames'],'uniqueGames':sum(counts.values()),'states':counts,'pages':page[0],'highestPage':page[1],'requests':requests[0],'downloadBytes':requests[1]or 0,'freeGiB':round(shutil.disk_usage(root).free/1024**3,2),'coverage':{'apiAndStatic':'catalog records','deviceExecuted':'separate explicit trace required','semanticGameplayReview':'pending per record until reviewed'},'stopped':(root/'STOP').exists(),'deadlineReached':time.time()>=config['deadlineEpoch']}
    save(root/'status.json',result);return result
def run(root):
    config=json.loads((root/'config.json').read_text());setup(root)
    lock=(root/'.worker.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    with database(root) as c:
        c.execute("UPDATE games SET status='pending' WHERE status='processing'")
        for row in c.execute('SELECT project_id,record_path FROM games WHERE record_path IS NOT NULL').fetchall():
            try:old=json.loads((root/row['record_path']).read_text())
            except (OSError,ValueError):old={}
            if old.get('analyzerVersion')!=ANALYZER_VERSION or old.get('source',{}).get('graphPolicyVersion')!=GRAPH_POLICY:c.execute("UPDATE games SET status='pending',attempts=0 WHERE project_id=?",(row['project_id'],))
    pool=concurrent.futures.ThreadPoolExecutor(max_workers=config['workers'])
    stop_workers=threading.Event()
    workers=[pool.submit(worker,config,root,stop_workers) for _ in range(config['workers'])]
    checkpoint_path=root/'checkpoint.json'
    checkpoint=json.loads(checkpoint_path.read_text()) if checkpoint_path.exists() else {'epoch':1,'page':1,'empty':0,'noNew':0}
    last_status=0
    try:
        while time.time()<config['deadlineEpoch'] and not (root/'STOP').exists():
            if time.time()-last_status>5:status(root,config);last_status=time.time()
            with database(root) as c:pending=c.execute("SELECT count(*) FROM games WHERE status IN ('pending','processing')").fetchone()[0]
            if pending>config['queueLimit']:wait(config,root,3);continue
            page=checkpoint['page'];payload={'category_id':'hot','page_num':page,'scene':'discover','include_collections':False}
            path=root/'api'/f"epoch-{checkpoint['epoch']:03d}-page-{page:06d}-{int(time.time())}.json.gz"
            try:
                body,ctype,http=fetch(API,config,root,payload=payload);response=json.loads(body);code=response.get('code')
                evidence={'at':utc(),'request':{'method':'POST','url':API,'body':payload,'profile':config['profile'],'headers':HEADERS},'httpReceipt':LOCAL.receipt,'httpStatus':http,'response':response}
                with gzip.open(path,'wt') as out:json.dump(clean(evidence),out,ensure_ascii=False)
                path.chmod(0o600)
                LOCAL.receipt['bodyArtifact']=str(path.relative_to(root));save(root/'http'/f"{LOCAL.receipt['requestId']}.json",LOCAL.receipt)
                if code not in [0,'0']:raise RuntimeError('API business code '+str(code))
                items=list(walk_games(response.get('data')));new=0
                with database(root) as c:
                    for game in items:
                        game=clean(game);project=str(game['project_id']);at=utc()
                        cur=c.execute('INSERT OR IGNORE INTO games(project_id,version_id,title,entry_url,metadata_json,first_seen,last_seen,page_num) VALUES(?,?,?,?,?,?,?,?)',(project,str(game.get('version_id','')),game.get('title',''),game['entry_url'],json.dumps(game,ensure_ascii=False),at,at,page))
                        new+=cur.rowcount
                        version=str(game.get('version_id',''))
                        c.execute('INSERT OR IGNORE INTO versions VALUES(?,?,?,?,?,?,?,?)',(project,version,game['entry_url'],json.dumps(game,ensure_ascii=False),at,at,'pending',None))
                        previous=c.execute('SELECT version_id FROM games WHERE project_id=?',(project,)).fetchone()
                        if previous and previous['version_id']!=version:
                            c.execute("UPDATE games SET version_id=?,entry_url=?,metadata_json=?,status='pending',attempts=0,record_path=NULL WHERE project_id=?",(version,game['entry_url'],json.dumps(game,ensure_ascii=False),project))
                        c.execute('UPDATE games SET last_seen=? WHERE project_id=?',(at,project))
                    fingerprint=hashlib.sha256(','.join(g['project_id'] for g in items).encode()).hexdigest()
                    c.execute('INSERT INTO pages(at,epoch,page_num,item_count,new_count,fingerprint,http_status,business_code,artifact) VALUES(?,?,?,?,?,?,?,?,?)',(utc(),checkpoint['epoch'],page,len(items),new,fingerprint,http,str(code),str(path.relative_to(root))))
                checkpoint['empty']=checkpoint['empty']+1 if not items else 0
                checkpoint['noNew']=checkpoint['noNew']+1 if not new else 0
                print(json.dumps({'at':utc(),'page':page,'items':len(items),'new':new,'epoch':checkpoint['epoch']}),flush=True)
                checkpoint['page']+=1
                if checkpoint['empty']>=3 or checkpoint['noNew']>=50 or checkpoint['page']>config['maxPagesPerEpoch']:
                    save(root/f"exhaustion-epoch-{checkpoint['epoch']:03d}.json",{'at':utc(),'checkpoint':checkpoint,'basis':'3 consecutive empty pages / 50 zero-new pages / declared page bound','uniqueAtObservation':status(root,config)['uniqueGames'],'targetIsNotGuaranteed':True})
                    wait(config,root,config['refreshSeconds']);checkpoint={'epoch':checkpoint['epoch']+1,'page':1,'empty':0,'noNew':0}
                save(checkpoint_path,checkpoint)
                wait(config,root,1)
            except Exception as error:
                with database(root) as c:c.execute('INSERT INTO pages(at,epoch,page_num,error) VALUES(?,?,?,?)',(utc(),checkpoint['epoch'],page,str(error)[:400]))
                save(root/'last-error.json',{'at':utc(),'page':page,'error':str(error)[:400]})
                if 'business code 401'in str(error) or 'business code 403'in str(error):
                    save(root/'access-blocker.json',{'at':utc(),'error':str(error),'note':'No identity rotation or access bypass attempted'})
                    wait(config,root,config['refreshSeconds'])
                else:wait(config,root,30)
    finally:
        # Workers obey the same fixed deadline/STOP. Do not turn failed collection into success.
        failure=sys.exc_info()[1]
        if failure:save(root/'collector-error.json',{'at':utc(),'errorType':type(failure).__name__,'error':str(failure)[:400],'scope':'collector main loop; not a game failure'})
        stop_workers.set()
        pool.shutdown(wait=True)
        result=status(root,config);result['finishedAt']=utc();save(root/'final-status.json',result)
def start(args):
    root=Path(args.run_dir).resolve();setup(root)
    config_path=root/'config.json'
    if config_path.exists():
        raise RuntimeError('campaign already configured; use run to resume original deadline, or choose a new run directory')
    now=time.time()
    config={'startedAt':utc(),'deadlineEpoch':now+args.hours*3600,'targetUniqueGames':args.target,'profile':'fixed-public-noauth-android-2.9.1-enUS','workers':2,'requestsPerSecond':2,'queueLimit':100,'maxSourcesPerGame':80,'maxFileBytes':16*1024**2,'minFreeBytes':20*1024**3,'maxPagesPerEpoch':2000,'refreshSeconds':900,'source':'Hot category only; no identity rotation; public APIs and assets'}
    save(config_path,config)
    with (root/'logs/worker.log').open('ab') as log:
        process=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),'run','--run-dir',str(root)],stdout=log,stderr=log,start_new_session=True)
    sleep_guard=None
    if shutil.which('caffeinate'):
        sleep_guard=subprocess.Popen(['caffeinate','-i','-w',str(process.pid)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True).pid
    save(root/'process.json',{'pid':process.pid,'startedAt':utc(),'entrypoint':str(Path(__file__).resolve()),'sleepGuardPid':sleep_guard,'note':'bounded data collection process, not model/agent continuation'})
    time.sleep(1)
    if process.poll() is not None:raise RuntimeError('collector exited; inspect worker.log')
    print(json.dumps({'pid':process.pid,'runDir':str(root),'status':str(root/'status.json'),'deadline':dt.datetime.fromtimestamp(config['deadlineEpoch'],dt.timezone.utc).isoformat(),'target':args.target}))
def resume(root):
    config=json.loads((root/'config.json').read_text())
    if time.time()>=config['deadlineEpoch']:raise RuntimeError('original deadline reached; not extended by resume')
    lock=(root/'.worker.lock').open('a')
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:raise RuntimeError('existing collector still active; observe it before resuming')
    if (root/'STOP').exists():(root/'STOP').unlink()
    if (root/'final-status.json').exists():os.replace(root/'final-status.json',root/f'final-status-maintenance-{int(time.time())}.json')
    if (root/'process.json').exists():shutil.copyfile(root/'process.json',root/f'process-previous-{int(time.time())}.json')
    fcntl.flock(lock,fcntl.LOCK_UN);lock.close()
    with (root/'logs/worker.log').open('ab') as log:
        process=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),'run','--run-dir',str(root)],stdout=log,stderr=log,start_new_session=True)
    guard=subprocess.Popen(['caffeinate','-i','-w',str(process.pid)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True).pid if shutil.which('caffeinate') else None
    save(root/'process.json',{'pid':process.pid,'startedAt':utc(),'entrypoint':str(Path(__file__).resolve()),'sleepGuardPid':guard,'resumeKeepsOriginalDeadline':True})
    time.sleep(1)
    if process.poll() is not None:raise RuntimeError('resumed collector exited; inspect worker.log')
    print(json.dumps({'resumed':True,'pid':process.pid,'deadline':dt.datetime.fromtimestamp(config['deadlineEpoch'],dt.timezone.utc).isoformat()}))
def audit(args):
    root=Path(args.run_dir).resolve();s=status(root);complete=s['states'].get('collected',0)
    quality=0;accepted=0;bad_hashes=0;unclassified=0;reviewed=0
    with database(root) as c:
        for row in c.execute("SELECT record_path FROM games WHERE record_path IS NOT NULL"):
            record=json.loads((root/row[0]).read_text())
            engine_ok=record['quality']['engineClassified'];unclassified+=not engine_ok
            reviewed+=record['gameplay']['reviewStatus']=='reviewed'
            correct=True
            for source in record['source']['files']:
                try:
                    raw=gzip.decompress((root/source['artifact']).read_bytes())
                    if hashlib.sha256(raw).hexdigest()!=source['sha256']:raise ValueError('hash mismatch')
                except (OSError,ValueError,EOFError):correct=False;bad_hashes+=1
            structural=bool(correct and record['quality']['sourceGraphComplete'] and engine_ok and record['overview']['text'] and record.get('analyzerVersion')==ANALYZER_VERSION and record['source'].get('graphPolicyVersion')==GRAPH_POLICY)
            quality+=structural
            receipt=record.get('review',{})
            valid_review=record['gameplay']['reviewStatus']=='reviewed' and receipt.get('sourceHashes')==sorted({s['sha256'] for s in record['source']['files']}) and receipt.get('analyzerVersion')==ANALYZER_VERSION
            accepted+=bool(structural and valid_review)
    finished=(root/'final-status.json').exists() and s['deadlineReached']
    passed_count=quality if args.structural_only else accepted
    result={'status':'pass' if passed_count>=args.min_games and (not args.require_finished or finished) else 'incomplete','auditScope':'structural-only' if args.structural_only else 'task-quality-including-source-bound-semantic-review','uniqueGames':s['uniqueGames'],'declaredSourceGraphComplete':complete,'structuralQualityRecords':quality,'qualityRecords':accepted,'sourceHashFailures':bad_hashes,'unclassifiedEngineRecords':unclassified,'minGames':args.min_games,'finished':finished,'semanticGameplayReviewed':reviewed,'deviceCoverage':'see explicit device harness traces; never inferred from static data'}
    print(json.dumps(result));return 0 if result['status']=='pass' else 2
def apply_review(root,path):
    review=json.loads(Path(path).read_text());project=str(review['projectId']);version=str(review['versionId'])
    with database(root) as c:row=c.execute('SELECT record_path,version_id FROM games WHERE project_id=?',(project,)).fetchone()
    if not row or row['version_id']!=version:raise ValueError('review does not match current project version')
    record_path=root/row['record_path'];record=json.loads(record_path.read_text())
    hashes=sorted({s['sha256'] for s in record['source']['files']})
    if review.get('sourceHashes')!=hashes:raise ValueError('review source hashes do not exactly match current evidence')
    if review.get('analyzerVersion')!=ANALYZER_VERSION:raise ValueError('stale analyzer version')
    if not review.get('reviewer') or not review.get('reviewedAt') or not review.get('refs'):raise ValueError('reviewer/time/explicit evidence required')
    fields=['coreLoop','inputs','objective','scoring','endCondition']
    if not all(isinstance(review.get('gameplay',{}).get(k),str) and review['gameplay'][k].strip() for k in fields):raise ValueError('review must address gameplay loop/input/objective/scoring/end, explicitly unknown where not supported')
    if not review.get('provenanceAssessment') or not review.get('engineAssessment'):raise ValueError('origin and engine review required')
    known={s['artifact'] for s in record['source']['files']}
    for ref in review['refs']:
        if ref.get('artifact')not in known or ref.get('sha256')not in hashes:raise ValueError('foreign review reference')
        if hashlib.sha256(gzip.decompress((root/ref['artifact']).read_bytes())).hexdigest()!=ref['sha256']:raise ValueError('review evidence hash failed')
    override=review.get('engineOverride')
    if override:
        if not override.get('primary') or not override.get('evidence'):raise ValueError('engine correction needs explicit source evidence')
        review_pairs={(r['artifact'],r['sha256']) for r in review['refs']}
        if any((r.get('artifact'),r.get('sha256'))not in review_pairs for r in override['evidence']):raise ValueError('engine correction references unreviewed source')
        record['engine']=override;record['quality']['engineClassified']=True
    record['gameplay'].update(review['gameplay']);record['gameplay']['summary']=review['gameplay'].get('summary') or review['gameplay']['coreLoop'];record['gameplay']['reviewStatus']='reviewed';record['quality']['gameplayReview']='reviewed';record['review']=review
    record['overview']['reviewed']=True;record['overview']['reviewedText']=review.get('overviewText') or review['gameplay']['coreLoop'];record['overview']['reviewBasis']='source-hash-bound semantic review; original API text retained separately'
    save(record_path,record);save(record_path.parent/'review.json',review)
    print(json.dumps({'applied':True,'projectId':project,'versionId':version,'record':str(record_path)}))
def main():
    p=argparse.ArgumentParser();p.add_argument('command',choices=['start','resume','run','status','audit','stop','review']);p.add_argument('--run-dir',required=True);p.add_argument('--hours',type=float,default=24);p.add_argument('--target',type=int,default=5000);p.add_argument('--min-games',type=int,default=5000);p.add_argument('--require-finished',action='store_true');p.add_argument('--structural-only',action='store_true');p.add_argument('--review');args=p.parse_args();root=Path(args.run_dir).resolve()
    if args.command=='start':start(args)
    elif args.command=='resume':resume(root)
    elif args.command=='run':run(root)
    elif args.command=='status':print(json.dumps(status(root),ensure_ascii=False,indent=2))
    elif args.command=='stop':save(root/'STOP',{'at':utc(),'reason':'explicit operator stop'});print('STOP requested; worker will checkpoint')
    elif args.command=='audit':return audit(args)
    elif args.command=='review':apply_review(root,args.review)
    return 0
if __name__=='__main__':raise SystemExit(main())
