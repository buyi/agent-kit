#!/usr/bin/env python3
"""Claim non-overlapping, evidence-pinned semantic review batches."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import time

from campaign import ANALYZER_VERSION, GRAPH_POLICY, save, utc

def claim(root,output,reviewer,count,partition,partitions):
    if not re.fullmatch(r'[a-zA-Z0-9_-]+',reviewer):raise ValueError('safe reviewer ID required')
    if not 0<=partition<partitions or not 1<=count<=100:raise ValueError('invalid batch bounds')
    if output.exists():raise ValueError('do not overwrite an existing batch')
    output.mkdir(parents=True,mode=0o700)
    claims=root/'review-claims';claims.mkdir(exist_ok=True,mode=0o700)
    connection=sqlite3.connect('file:'+str(root/'catalog.sqlite3')+'?mode=ro',uri=True,timeout=20)
    connection.row_factory=sqlite3.Row
    selected=[]
    try:
        for row in connection.execute("SELECT project_id,version_id,record_path FROM games WHERE status='collected' AND record_path IS NOT NULL ORDER BY first_seen,project_id"):
            if int(row['project_id'])%partitions!=partition:continue
            record=json.loads((root/row['record_path']).read_text())
            if record.get('analyzerVersion')!=ANALYZER_VERSION or record['source'].get('graphPolicyVersion')!=GRAPH_POLICY:continue
            if record['gameplay'].get('reviewStatus')=='reviewed':continue
            directory=claims/row['project_id']/row['version_id']
            directory.parent.mkdir(exist_ok=True,mode=0o700)
            try:directory.mkdir(mode=0o700)
            except FileExistsError:continue
            hashes=sorted({s['sha256'] for s in record['source']['files']})
            item={'projectId':row['project_id'],'versionId':row['version_id'],'title':record['title'],'record':str(root/row['record_path']),'sourceHashes':hashes,'sourceFiles':record['source']['files'],'engineCandidate':record['engine'],'metadataOverview':record['overview'],'provenanceCandidate':record['provenance'],'claimAt':utc(),'reviewer':reviewer,'receipt':str(output/(row['project_id']+'.json'))}
            save(directory/'owner.json',{'reviewer':reviewer,'claimedAt':utc(),'batchDirectory':str(output),'sourceHashes':hashes,'note':'No time-based stealing. Resolve abandoned claims only after inspecting agent and review output.'})
            selected.append(item)
            if len(selected)>=count:break
    finally:connection.close()
    manifest={'schema':'gamewave-review-batch/1','createdAt':utc(),'reviewer':reviewer,'runDir':str(root),'analyzerVersion':ANALYZER_VERSION,'graphPolicyVersion':GRAPH_POLICY,'partition':partition,'partitions':partitions,'requested':count,'selected':len(selected),'items':selected,'instructions':'Read actual business source; no execution. Exact source hash and current version required. Unknown remains unknown. Do not infer source/gameplay from vendors or model tags.'}
    save(output/'batch.json',manifest)
    return {'batch':str(output/'batch.json'),'selected':len(selected),'projects':[r['projectId'] for r in selected]}

def main():
    p=argparse.ArgumentParser();p.add_argument('--run-dir',required=True);p.add_argument('--output',required=True);p.add_argument('--reviewer',required=True);p.add_argument('--count',type=int,default=20);p.add_argument('--partition',type=int,required=True);p.add_argument('--partitions',type=int,default=3);a=p.parse_args()
    print(json.dumps(claim(Path(a.run_dir).resolve(),Path(a.output).resolve(),a.reviewer,a.count,a.partition,a.partitions)))
if __name__=='__main__':main()
