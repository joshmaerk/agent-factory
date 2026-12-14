"""Native DEV metadata bootstrap. No credentials in this file. Plan is read-only.
Requires Microsoft's local Dataverse-skills scripts/auth.py and Python SDK.
Run from workspace root; see HANDOVER.md. Never use against production.
"""
import argparse, json, os, re, subprocess, sys, time
from pathlib import Path
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parents[1]
CONFIG=json.loads((ROOT/'config/dataverse-schema.json').read_text(encoding='utf-8'))
S=CONFIG['solution']; PREFIX=S['prefix']+'_af_'; SOL=S['unique_name']
TYPES={'string':'String','memo':'Memo','int':'Integer','bool':'Boolean','datetime':'DateTime'}

def table(t): return PREFIX+t['name']
def col(name): return S['prefix']+'_'+name
def logical(name): return name.lower()
def exact_url(value):
    p=urlsplit(value)
    if p.scheme!='https' or not p.hostname or p.username or p.password or p.port or p.path not in ('','/') or p.query or p.fragment:
        raise ValueError('Provide only the HTTPS organization origin.')
    return 'https://'+p.hostname.lower()
def rows(client, entity, **kw): return list(client.records.list(entity, **kw))
def one(client, entity, **kw):
    rr=rows(client,entity,**kw)
    if len(rr)>1: raise RuntimeError(f'Ambiguous {entity}')
    return rr[0] if rr else None

def current(client):
    pub=one(client,'publisher',filter=f"uniquename eq '{S['publisher']}'",select=['publisherid','uniquename','customizationprefix','customizationoptionvalueprefix'])
    if not pub or pub['customizationprefix']!=S['prefix']:
        raise RuntimeError('Expected existing publisher/prefix not found; no new publisher will be created.')
    if int(pub['customizationoptionvalueprefix'])!=S['option_value_prefix_observed']:
        raise RuntimeError('Publisher option value prefix differs; confirm configuration before continuing.')
    sol=one(client,'solution',filter=f"uniquename eq '{SOL}'",select=['solutionid','uniquename','ismanaged','_publisherid_value','version'])
    if sol and (sol['ismanaged'] or str(sol['_publisherid_value']).lower()!=str(pub['publisherid']).lower()):
        raise RuntimeError('Existing solution is managed or has another publisher.')
    return pub,sol

def component_ids(client,sol):
    if not sol: return set()
    return {(int(x['componenttype']),str(x['objectid']).lower()) for x in rows(client,'solutioncomponent',filter=f"_solutionid_value eq {sol['solutionid']}",select=['componenttype','objectid'])}

def columns(client,name):
    return {x['LogicalName']:x['AttributeType'] for x in client.tables.list_columns(name,select=['LogicalName','AttributeType'])}

def inspect_table(client,t,members):
    name=table(t); info=client.tables.get(name)
    if not info: return None
    if (1,str(info.metadata_id).lower()) not in members:
        raise RuntimeError(f'Collision: {name} exists but is not part of {SOL}. No adoption.')
    actual=columns(client,name)
    expected={logical(col('Name')):'String',**{logical(col(k)):TYPES[v] for k,v in t['columns'].items()}}
    diff={k:(typ,actual.get(k)) for k,typ in expected.items() if actual.get(k)!=typ}
    if diff: raise RuntimeError(f'Schema drift/partial creation {name}: {diff}. Review in solution; no automatic overwrite.')
    return info

def plan(client):
    pub,sol=current(client); members=component_ids(client,sol)
    print(f"Publisher={pub['uniquename']} prefix={pub['customizationprefix']} Solution={sol['version'] if sol else 'missing'}")
    for t in CONFIG['tables']:
        info=inspect_table(client,t,members)
        print(('EXISTS' if info else 'CREATE'),table(t))
    return pub,sol

def verify_relationship(client,t,label,target):
    name=table(t); field=logical(col(label)); target_name=PREFIX+target
    rels=client.tables.list_table_relationships(name)
    hits=[r for r in rels if r.get('ReferencingEntity')==name and r.get('ReferencingAttribute')==field]
    if hits:
        if len(hits)!=1 or hits[0].get('ReferencedEntity')!=target_name:
            raise RuntimeError(f'Lookup collision {name}.{field}')
        if hits[0].get('CascadeConfiguration',{}).get('Delete') not in ('RemoveLink','Restrict'):
            raise RuntimeError(f'Unsafe/unknown delete behavior {name}.{field}; inspect metadata.')
        return True
    if field in columns(client,name): raise RuntimeError(f'Column collision {name}.{field}')
    return False

def keys(client,t):
    name=table(t); expected=logical(col('Name')); key_name=name+'_key'
    found=[k for k in client.tables.get_alternate_keys(name) if k.schema_name.lower()==key_name.lower()]
    if found and [v.lower() for v in found[0].key_attributes]!=[expected]:
        raise RuntimeError(f'Key collision {name}')
    return found[0] if found else None

def apply(client,phase):
    pub,sol=plan(client)
    if phase=='solution':
        if not sol:
            client.records.create('solution',{'uniquename':SOL,'friendlyname':S['display_name'],'version':S['version'],'publisherid@odata.bind':f"/publishers({pub['publisherid']})"})
        current(client); return
    if not sol: raise RuntimeError('Create solution first.')
    members=component_ids(client,sol)
    if phase=='tables':
        for t in CONFIG['tables']:
            if not inspect_table(client,t,members):
                client.tables.create(table(t),{col(k):v for k,v in t['columns'].items()},solution=SOL,primary_column=col('Name'),display_name=t['display'])
                print('CREATED',table(t),flush=True)
                time.sleep(15)
                members=component_ids(client,sol)
        return
    for t in CONFIG['tables']:
        if not inspect_table(client,t,members): raise RuntimeError('Create all tables first.')
    if phase=='lookups':
        for t in CONFIG['tables']:
            for label,target in t['lookups'].items():
                if not verify_relationship(client,t,label,target):
                    client.tables.create_lookup_field(referencing_table=table(t),lookup_field_name=col(label),referenced_table=PREFIX+target,display_name=label,cascade_delete='RemoveLink',solution=SOL)
                    print('CREATED LOOKUP',table(t),col(label),flush=True); time.sleep(15)
        return
    if phase=='keys':
        # SDK has no solution parameter for keys. Do not create outside solution.
        # Maker or an explicitly solution-scoped API is required for this step.
        missing=[]
        for t in CONFIG['tables']:
            k=keys(client,t)
            if not k:
                missing.append(table(t))
                print('CREATE IN MAKER SOLUTION',table(t),table(t)+'_key',logical(col('Name')))
            else: print('KEY',table(t),k.metadata_id,k.status)
        if missing: raise RuntimeError('Create listed keys in AgentFactory solution, then rerun verify.')
        return
    if phase=='verify':
        failures=[]
        for t in CONFIG['tables']:
            for label,target in t['lookups'].items():
                if not verify_relationship(client,t,label,target): failures.append(f'lookup missing {table(t)}.{label}')
            k=keys(client,t)
            if not k or str(k.status).lower()!='active': failures.append(f'key not Active {table(t)}')
        if failures: raise RuntimeError('; '.join(failures))
        print('Metadata verified; native export membership, roles and runtime still need acceptance.')

def main():
    p=argparse.ArgumentParser(); p.add_argument('--environment',required=True); p.add_argument('--phase',choices=['plan','solution','tables','lookups','keys','verify'],default='plan'); p.add_argument('--apply',action='store_true'); a=p.parse_args()
    if S['publisher']=='example_publisher' or S['prefix']=='afdemo' or not isinstance(S.get('option_value_prefix_observed'), int):
        raise SystemExit('Public template: confirm local publisher, prefix and option value prefix before live access.')
    if not re.fullmatch(r"[A-Za-z0-9_]+", S['publisher']) or not re.fullmatch(r"[a-z][a-z0-9]{1,7}", S['prefix']):
        raise SystemExit('Invalid publisher configuration.')
    env=exact_url(a.environment); configured=exact_url(os.environ.get('DATAVERSE_URL',''))
    if env!=configured: raise SystemExit('DATAVERSE_URL does not match explicit environment.')
    # No automatic auth setup or profile switching. PAC and SDK identities must be checked locally.
    pac=subprocess.run(['pac','org','who'],capture_output=True,text=True,check=True)
    if env not in {u.rstrip('/').lower() for u in re.findall(r'https://[^\s/]+/?',pac.stdout)}: raise SystemExit('PAC active organization does not match target; inspect pac org who.')
    if a.phase not in ('plan','keys','verify'):
        if not a.apply: raise SystemExit('Mutation requires --apply after plan and user confirmation.')
        if input(f'Type exact approved DEV URL {env}: ').strip()!=env: raise SystemExit('Not confirmed.')
    from auth import get_client
    with get_client('dv-metadata' if a.phase not in ('solution','plan') else 'dv-solution') as client:
        if a.phase=='plan': plan(client)
        else: apply(client,a.phase)
if __name__=='__main__': main()
