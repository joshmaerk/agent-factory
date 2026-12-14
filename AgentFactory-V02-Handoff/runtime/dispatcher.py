"""Pure reference logic, not a deployed workflow. Storage and runtime are adapters.
No external calls. Only trusted dispatcher events may drive state changes.
"""
from dataclasses import dataclass, replace
from pathlib import Path
import json, hashlib, re
POLICY=json.loads((Path(__file__).resolve().parents[1]/'config/runtime-policy.json').read_text())
PHASES=tuple(x['id'] for x in POLICY['phases'])
BUDGET={x['id']:x['budget'] for x in POLICY['phases']}
@dataclass(frozen=True)
class Work:
    request:str
    phase:str
    status:str='QUEUED'
    attempts:int=0
    lease:str=''
    digest:str=''
    @property
    def key(self): return f'{self.request}-{self.phase}'

def make_plan(request, data_class):
    if data_class not in POLICY['allowed_data_classes']: raise ValueError('Data class denied')
    if not re.fullmatch(r'[A-Za-z0-9-]{1,60}',request): raise ValueError('Invalid request key')
    return tuple(Work(request,p,'QUEUED' if i==0 else 'BLOCKED') for i,p in enumerate(PHASES))

def claim(work,lease):
    if work.status!='QUEUED' or not lease or work.attempts>=POLICY['max_attempts']: raise ValueError('Cannot claim')
    return replace(work,status='RUNNING',attempts=work.attempts+1,lease=lease)

def checkpoint(work,lease,result,calls_observed):
    if work.status!='RUNNING' or lease!=work.lease: raise ValueError('Stale or duplicate run')
    if type(calls_observed) is not int or not 0<=calls_observed<=BUDGET[work.phase]: raise ValueError('Budget unknown/exceeded')
    if not isinstance(result,dict) or result.get('phase')!=work.phase or result.get('request_id')!=work.request or result.get('status')!='completed': raise ValueError('Invalid result')
    artifacts=result.get('artifacts')
    if not isinstance(artifacts,list) or not artifacts: raise ValueError('Missing artifacts')
    if result.get('blocking_issues')!=[]: raise ValueError('Blockers or missing blocker check')
    for a in artifacts:
        if not isinstance(a,dict) or not isinstance(a.get('sha256'),str) or not re.fullmatch(r'[a-f0-9]{64}',a['sha256']): raise ValueError('Missing trusted artifact hash')
        if not isinstance(a.get('ref'),str) or not a['ref']: raise ValueError('Missing artifact reference')
    digest=hashlib.sha256(json.dumps(result,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    return replace(work,status='COMPLETED',lease='',digest=digest)

def unblock(previous,next_work):
    if previous.status!='COMPLETED' or not previous.digest or previous.request!=next_work.request or next_work.status!='BLOCKED' or PHASES.index(next_work.phase)!=PHASES.index(previous.phase)+1: raise ValueError('Invalid phase transition')
    return replace(next_work,status='QUEUED')

def retry(work,lease,retryable):
    if work.status!='RUNNING' or lease!=work.lease: raise ValueError('Stale run')
    return replace(work,status='QUEUED' if retryable and work.attempts<POLICY['max_attempts'] else 'FAILED',lease='')

def release_ready(work_items,request):
    return len(work_items)==len(PHASES) and {w.phase for w in work_items}==set(PHASES) and all(w.request==request and w.status=='COMPLETED' and w.digest for w in work_items)
