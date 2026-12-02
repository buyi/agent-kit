#!/usr/bin/env python3
"""Read-only local evidence dashboard. No start/stop or mutation endpoints."""
import argparse
import contextlib
import datetime as dt
import time
import gzip
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import sqlite3
import urllib.parse

PAGE='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>GameWave Hot / 实时采集</title><style>body{margin:0;background:#f5f5f0;color:#202b22;font:14px/1.6 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif}main{max-width:1500px;margin:auto;padding:32px}header{display:flex;justify-content:space-between;border-bottom:1px solid #d7ddcf;padding-bottom:18px}h1{font-size:25px;margin:25px 0 8px}p{color:#6a7665}.stats{display:flex;gap:36px;padding:22px 0}b{font:29px ui-monospace,monospace;display:block}.stats small{color:#6d7866}input{width:300px;max-width:70vw;padding:10px;background:transparent;border:1px solid #bbc8af}button{padding:10px;border:0;background:#d3e88b;cursor:pointer}table{border-collapse:collapse;width:100%;font-size:12px}td,th{border-bottom:1px solid #d7ddcf;padding:12px;text-align:left}th{background:#e8eddf}a{color:#42692d;text-underline-offset:3px}code{font:10px ui-monospace,monospace}.wrap{overflow:auto}#detail{background:#e8eee0;padding:20px;white-space:pre-wrap;word-break:break-word;font:12px/1.7 ui-monospace,monospace;max-height:600px;overflow:auto}.quality{color:#66745c;font-size:12px}.links a{margin-right:12px}.panel{border-top:1px solid #d7ddcf;padding-top:20px;margin-top:25px}footer{font-size:12px;margin:28px 0;color:#76816e}.stats{flex-wrap:wrap;gap:18px 32px}.live{display:flex;align-items:center;gap:10px;margin:16px 0}.dot{width:9px;height:9px;border-radius:50%;background:#568731}.warning .dot{background:#a33d23}.warning{color:#a33d23}.progress{height:5px;background:#e0e6d8;margin:14px 0}.progress span{display:block;height:100%;background:#60873c;transition:width .4s}#activity{font:12px/1.8 ui-monospace,monospace;color:#55634b}#recent{columns:2;column-gap:40px;padding-left:20px}#recent li{break-inside:avoid;padding:3px}#refresh{margin-left:auto}small{font-size:12px}button:disabled{opacity:.5}@media(max-width:700px){main{padding:20px}.stats b{font-size:25px}#recent{columns:1}header{gap:20px}}@media(prefers-reduced-motion:reduce){.progress span{transition:none}}</style><main><header><strong>GAMEWAVE / HOT CAMPAIGN</strong><a href="http://127.0.0.1:18770/" target="_blank">10 款深度证据网站 ↗</a></header><h1>Hot 入口实时采集</h1><p>目标 5000 个不同游戏 · 24 小时 · 每 5 秒更新。主列表只展示有源码和设备日志/API/截图的项目，按实际操作逐款添加。后台 API 发现数单独显示。</p><div class="live" id="live" role="status"><span class="dot"></span><strong id="heartbeat">正在连接采集器…</strong><span id="checked"></span><button id="refresh">立即刷新</button></div><div class="stats" id="stats"></div><div class="progress"><span id="progress"></span></div><p id="state"></p><div id="activity"></div><details><summary>后台候选队列（未计入完成）</summary><ol id="recent"></ol></details><div class="quality">引擎与玩法当前由源码标记和项目描述提取，未审核的会明确标记。来源未知不编造；模型标签不能证明整款由 AI 生成。</div><div class="panel"><input id="query" placeholder="搜索标题或项目 ID"><button id="search">搜索</button> <a href="/api/pages" target="_blank">逐页 API 回执 ↗</a> · <a href="/api/status" target="_blank">原始状态 ↗</a><div class="wrap"><table><thead><tr><th>项目 / 游戏</th><th>进度</th><th>引擎 / 线索</th><th>源码</th><th>概述 / 玩法依据</th><th>来源 / 制作渠道</th><th>打开</th></tr></thead><tbody id="games"></tbody></table></div></div><section class="panel" id="inspector" hidden><h2 id="title"></h2><div class="links" id="sources"></div><pre id="detail"></pre></section><footer>本机只读仪表盘。API/静态收集不等于设备已运行；未满足 5000 款和质量条件时不会显示任务完成。</footer></main><script>
const $=s=>document.querySelector(s),esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let query='',busy=false,lastRead=0,snapshot=null,lastError='';
async function readJson(url){const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),10000);try{const r=await fetch(url,{cache:'no-store',signal:controller.signal});if(!r.ok)throw Error('HTTP '+r.status);return await r.json()}finally{clearTimeout(timer)}}
function tick(){if(lastRead)$('#checked').textContent='页面 '+Math.floor((Date.now()-lastRead)/1000)+' 秒前刷新';if(!snapshot)return;const age=Math.max(0,Math.floor((Date.now()-Date.parse(snapshot.updatedAt))/1000));const stale=age>30;$('#live').classList.toggle('warning',stale||!!lastError||snapshot.stopped);$('#heartbeat').textContent=lastError?'连接失败 · '+lastError:snapshot.stopped?'采集器已停止':snapshot.deadlineReached?'采集窗口已结束':stale?'后台源码采集心跳延迟 '+age+' 秒':'后台源码采集心跳正常 · '+age+' 秒前';}
async function refresh(){if(busy)return;busy=true;$('#refresh').disabled=true;try{
 const s=await readJson('/api/status');snapshot=s;lastRead=Date.now();lastError='';
 $('#stats').innerHTML=[[s.runtimeEvidenceGames,'已入表 / 目标 '+s.targetUniqueGames],[s.uniqueGames,'后台发现 / 未计入完成'],[s.archivedRecords||0,'后台源码归档'],[s.states?.pending||0,'静态采集排队']].map(([v,l])=>'<div><b>'+v+'</b><small>'+l+'</small></div>').join('');
 $('#progress').style.width=Math.min(100,s.runtimeEvidenceGames/s.targetUniqueGames*100)+'%';
 $('#state').textContent='设备证据入表进度 '+(100*s.runtimeEvidenceGames/s.targetUniqueGames).toFixed(1)+'% · 截止 '+new Date(s.deadline).toLocaleString()+' · 已下载 '+(s.downloadBytes/1048576).toFixed(1)+' MiB · 可用 '+s.freeGiB+' GiB';
 $('#activity').textContent='最近 60 秒：新增 '+s.recentMinute.newGames+' 款，发起 '+s.recentMinute.requests+' 次请求，下载 '+(s.recentMinute.bytes/1048576).toFixed(1)+' MiB，'+s.recentMinute.errors+' 次请求错误。 最近请求 '+(s.latestRequest?new Date(s.latestRequest.at).toLocaleTimeString()+' · HTTP '+(s.latestRequest.status||'失败')+' · '+s.latestRequest.resource:'暂无')+' · API 已到第 '+(s.highestPage||0)+' 页';
 $('#recent').innerHTML=s.recentGames.map(g=>'<li><a href="#inspector" data-id="'+g.project_id+'">'+esc(g.title||g.project_id)+'</a> <small>'+new Date(g.first_seen).toLocaleTimeString()+' · '+esc(g.status)+'</small></li>').join('');
 const rows=await readJson('/api/verified-games?q='+encodeURIComponent(query));
 $('#games').innerHTML=rows.map(g=>'<tr><td>'+esc(g.title)+'<br><code>'+g.id+'</code></td><td>'+esc(g.status)+'</td><td>'+esc(g.engine||'待提取')+'</td><td>'+g.files+' 个文件</td><td>'+esc((g.overview||'待提取').slice(0,85))+'<br><small>玩法语义审核：'+esc(g.review||'未审核')+'</small></td><td>'+esc(g.origin||'待提取')+'<br><small>'+esc(g.channel||'待核实')+'</small></td><td><a href="'+esc(g.url)+'" target="_blank" rel="noopener">游戏 ↗</a> · <a href="'+esc(g.evidenceUrl)+'" target="_blank" rel="noopener">分析 / 日志 / API ↗</a></td></tr>').join('');
 document.querySelectorAll('[data-id]').forEach(a=>a.onclick=()=>inspect(a.dataset.id));
 }catch(e){lastError=e.message}finally{busy=false;$('#refresh').disabled=false;tick()}}
async function inspect(id){try{const r=await readJson('/api/game/'+id);$('#inspector').hidden=false;$('#title').textContent=(r.title||'待归档')+' / '+id;$('#detail').textContent=JSON.stringify(r,null,2);$('#sources').innerHTML=(r.source?.files||[]).map(s=>'<a href="/api/source/'+s.sha256+'" target="_blank" rel="noopener">'+esc(s.url.split('/').pop().slice(0,60))+' ↗</a>').join(' ');$('#inspector').scrollIntoView({behavior:'smooth'})}catch(e){lastError=e.message;tick()}}
$('#refresh').onclick=refresh;$('#search').onclick=()=>{query=$('#query').value;refresh()};$('#query').onkeydown=e=>{if(e.key==='Enter')$('#search').click()};refresh();setInterval(refresh,5000);setInterval(tick,1000);document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh()});
</script></html>'''

def main():
    p=argparse.ArgumentParser();p.add_argument('--run-dir',required=True);p.add_argument('--port',type=int,default=18771);args=p.parse_args();root=Path(args.run_dir).resolve()
    @contextlib.contextmanager
    def db():
        c=sqlite3.connect('file:'+str(root/'catalog.sqlite3')+'?mode=ro',uri=True,timeout=10);c.row_factory=sqlite3.Row
        try:yield c
        finally:c.close()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def send(self,data,ctype='application/json; charset=utf-8',status=200):
            if isinstance(data,(dict,list)):data=json.dumps(data,ensure_ascii=False).encode()
            elif isinstance(data,str):data=data.encode()
            self.send_response(status);self.send_header('Content-Type',ctype);self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(data)
        def do_GET(self):
            u=urllib.parse.urlsplit(self.path);params=urllib.parse.parse_qs(u.query)
            try:
                if u.path=='/':return self.send(PAGE,'text/html; charset=utf-8')
                if u.path=='/api/status':
                    result=json.loads((root/'status.json').read_text())
                    with db() as c:
                        states={r[0]:r[1] for r in c.execute('SELECT status,count(*) FROM games GROUP BY status')}
                        result['uniqueGames']=sum(states.values());result['states']=states
                        result['archivedRecords']=c.execute('SELECT count(*) FROM games WHERE record_path IS NOT NULL').fetchone()[0]
                        result['backfillRecords']=c.execute("SELECT count(*) FROM games WHERE record_path IS NOT NULL AND status IN ('pending','processing')").fetchone()[0]
                        since=(dt.datetime.now(dt.timezone.utc)-dt.timedelta(seconds=60)).isoformat()
                        minute=c.execute('SELECT count(*),coalesce(sum(bytes),0),sum(CASE WHEN status IS NULL OR status>=400 THEN 1 ELSE 0 END) FROM requests WHERE at>=?',(since,)).fetchone()
                        result['recentMinute']={'newGames':c.execute('SELECT count(*) FROM games WHERE first_seen>=?',(since,)).fetchone()[0],'requests':minute[0],'bytes':minute[1],'errors':minute[2] or 0}
                        latest=c.execute('SELECT at,status,url FROM requests ORDER BY id DESC LIMIT 1').fetchone()
                        result['latestRequest']={'at':latest['at'],'status':latest['status'],'resource':urllib.parse.urlsplit(latest['url']).path.rsplit('/',1)[-1][:100]} if latest else None
                        result['recentGames']=[dict(r) for r in c.execute('SELECT project_id,title,status,first_seen FROM games ORDER BY first_seen DESC LIMIT 10')]
                        totals=c.execute('SELECT count(*),coalesce(sum(bytes),0) FROM requests').fetchone()
                        result['requests']=totals[0];result['downloadBytes']=totals[1]
                    result['runtimeEvidenceGames']=len(json.loads(Path('/private/tmp/gamewave-2.9.1/gamewave-evidence-site/dist/data.json').read_text())['games'])
                    result['servedAt']=dt.datetime.now(dt.timezone.utc).isoformat()
                    return self.send(result)
                if u.path=='/api/pages':
                    with db() as c:pages=[dict(r) for r in c.execute('SELECT * FROM pages ORDER BY id DESC LIMIT 100')]
                    for row in pages:
                        if row.get('artifact'):row['openReceipt']='/api/page/'+Path(row['artifact']).name
                    return self.send(pages)
                if u.path.startswith('/api/page/'):
                    name=u.path.rsplit('/',1)[1]
                    if not re.fullmatch(r'epoch-\d+-page-\d+-\d+\.json\.gz',name):return self.send({'error':'invalid receipt'},status=400)
                    return self.send(json.loads(gzip.decompress((root/'api'/name).read_bytes())))
                if u.path=='/api/verified-games':
                    q=params.get('q',[''])[0].casefold();result=[]
                    data=json.loads(Path('/private/tmp/gamewave-2.9.1/gamewave-evidence-site/dist/data.json').read_text())
                    for game in data['games']:
                        if q not in (game['title']+' '+game['id']).casefold():continue
                        a=game['analysis']
                        result.append({'id':game['id'],'title':game['title'],'status':'有设备证据 · '+a.get('runtimeStatus','见详情'),'url':game['entryUrl'],'files':len(game['sources']),'engine':a.get('engine'),'overview':a.get('gameplaySummary') or a.get('runtimeStatus'),'review':'操作范围见证据；不等于完整通关','origin':a.get('origin'),'channel':a.get('productionChannel') or game.get('importStatus'),'evidenceUrl':'http://127.0.0.1:18770/#game-'+game['id']})
                    return self.send(result)
                if u.path=='/api/games':
                    q=params.get('q',[''])[0][:150];result=[]
                    with db() as c:rows=c.execute('SELECT * FROM games WHERE title LIKE ? OR project_id LIKE ? ORDER BY first_seen DESC LIMIT 100',('%'+q+'%','%'+q+'%')).fetchall()
                    for row in rows:
                        record=json.loads((root/row['record_path']).read_text()) if row['record_path'] else {}
                        origins=record.get('provenance',{});confirmed=origins.get('confirmedImports',[])
                        result.append({'id':row['project_id'],'title':row['title'],'status':row['status'],'url':row['entry_url'],'files':len(record.get('source',{}).get('files',[])),'engine':record.get('engine',{}).get('primary'),'overview':record.get('overview',{}).get('reviewedText') or record.get('overview',{}).get('text'),'review':record.get('gameplay',{}).get('reviewStatus'),'origin':', '.join(str(x.get('provider')) for x in confirmed) if confirmed else origins.get('status'),'channel':origins.get('productionChannel')})
                    return self.send(result)
                if re.fullmatch(r'/api/game/\d+',u.path):
                    with db() as c:row=c.execute('SELECT record_path,metadata_json FROM games WHERE project_id=?',(u.path.rsplit('/',1)[1],)).fetchone()
                    if not row:return self.send({'error':'unknown game'},status=404)
                    return self.send(json.loads((root/row[0]).read_text()) if row[0] else {'metadata':json.loads(row[1]),'status':'pending'})
                if re.fullmatch(r'/api/source/[a-f0-9]{64}',u.path):
                    sha=u.path.rsplit('/',1)[1]
                    with db() as c:row=c.execute('SELECT artifact,content_type FROM assets WHERE sha256=? LIMIT 1',(sha,)).fetchone()
                    if not row:return self.send({'error':'unknown source'},status=404)
                    path=root/row['artifact'];body=gzip.decompress(path.read_bytes())
                    if 'wasm'in row['content_type']:return self.send(body,'application/octet-stream')
                    text=body.decode('utf-8',errors='replace')
                    try:
                        from campaign import clean
                        text=json.dumps(clean(json.loads(text)),ensure_ascii=False,indent=2)
                    except ValueError:pass
                    return self.send(text,'text/plain; charset=utf-8')
                return self.send({'error':'not found'},status=404)
            except (OSError,ValueError,sqlite3.Error) as error:return self.send({'error':type(error).__name__},status=503)
    print('GameWave live dashboard http://127.0.0.1:'+str(args.port),flush=True)
    ThreadingHTTPServer(('127.0.0.1',args.port),Handler).serve_forever()
if __name__=='__main__':main()
