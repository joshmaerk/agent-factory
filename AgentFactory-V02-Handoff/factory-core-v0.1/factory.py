"""Offline draft engineering utilities. No network, LLM or deployment."""
import argparse
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SLUG = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*\Z')
VERSION = re.compile(r'\d+\.\d+\.\d+\Z')
DOCS = ['REQUIREMENTS.md','ARCHITECTURE.md','INSTRUCTIONS.md','GOVERNANCE.md']
ALLOWED_DATA = {'public','synthetic'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


def nonempty(x):
    return isinstance(x, str) and bool(x.strip())


def slug(x):
    return isinstance(x, str) and SLUG.fullmatch(x) is not None and len(x)<=64


def skill_check(path):
    require(path.is_file() and not path.is_symlink(), f'Missing or linked skill: {path}')
    content=path.read_text(encoding='utf-8')
    lines=content.splitlines()
    require(len(lines)>4 and lines[0]=='---', f'Invalid front matter: {path}')
    require(lines[3]=='---', f'Expected exactly name and quoted description: {path}')
    require(lines[1]==f'name: {path.parent.name}' and slug(path.parent.name), f'Name/folder mismatch: {path}')
    require(lines[2].startswith('description: '), f'Missing description: {path}')
    description=json.loads(lines[2].split(': ',1)[1])
    require(nonempty(description) and len(description)<=1024, f'Invalid description: {path}')
    require(nonempty('\n'.join(lines[4:])) and '[TODO]' not in content, f'Incomplete skill: {path}')
    return path.parent.name


def validate_tests(tests):
    require(isinstance(tests,list) and len(tests)>=6,'At least six test cases required')
    seen=set()
    for t in tests:
        require(isinstance(t,dict) and all(nonempty(t.get(k)) for k in ('id','input','expected')) and type(t.get('critical')) is bool,'Malformed test case')
        require(t['id'] not in seen,'Duplicate test id')
        seen.add(t['id'])
    require(any(t['critical'] for t in tests),'At least one critical test required')


def validate(path):
    require(path.is_dir() and not path.is_symlink(),'Draft directory required')
    require(not any(p.is_symlink() for p in path.rglob('*')),'Symbolic links forbidden')
    m=read_json(path/'manifest.json')
    require(isinstance(m,dict),'Manifest must be an object')
    require(slug(m.get('agent_id')) and m['agent_id']==path.name,'Invalid agent ID or directory name')
    require(all(nonempty(m.get(k)) for k in ('name','owner')), 'Name and owner required (OFFEN allowed)')
    require(isinstance(m.get('version'),str) and VERSION.fullmatch(m['version']), 'Invalid version')
    require(m.get('status')=='draft' and m.get('deployment_allowed') is False,'Draft-only; deployment must be false')
    require(m.get('data_class') in ALLOWED_DATA and m.get('target')=='copilot-studio-dev','Only public/synthetic DEV drafts')
    for doc in DOCS:
        text=(path/doc).read_text(encoding='utf-8')
        require(nonempty(text) and '[TODO]' not in text,f'Incomplete {doc}')
    tools=read_json(path/'TOOLS.json')
    require(isinstance(tools,list),'TOOLS.json must be a list')
    for t in tools:
        require(isinstance(t,dict) and all(nonempty(t.get(k)) for k in ('name','system','purpose')), 'Malformed tool')
        require(t.get('status') in ('proposed','disabled') and t.get('operation') in ('read','write') and t.get('data_class') in ALLOWED_DATA, 'Only disabled/proposed tools with approved pilot data classes')
    validate_tests(read_json(path/'TESTS.json'))
    skills=m.get('skills')
    require(isinstance(skills,list) and all(slug(s) for s in skills) and len(set(skills))==len(skills),'Invalid skill list')
    skill_dir=path/'skills'
    actual=set()
    allowed={'manifest.json','TOOLS.json','TESTS.json',*DOCS}
    if skill_dir.exists():
        for p in skill_dir.iterdir():
            require(p.is_dir(),'Only skill folders allowed')
            actual.add(skill_check(p/'SKILL.md'))
            allowed.add(f'skills/{p.name}/SKILL.md')
    require(actual==set(skills),'Skill manifest mismatch')
    # Starter permits only text files in this explicit allowlist. Extend by review, never blindly package attachments/scripts.
    found={p.relative_to(path).as_posix() for p in path.rglob('*') if p.is_file()}
    require(found==allowed,f'Unexpected/missing files: {sorted(found ^ allowed)}')
    return m


def zip_files(out, entries):
    require(not out.exists(),f'Output already exists: {out}')
    out.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(out,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for name, file in sorted(entries):
            info=zipfile.ZipInfo(name,date_time=(2026,1,1,0,0,0))
            info.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(info,file.read_bytes())


def package(path,out):
    validate(path)
    require(not out.resolve().is_relative_to(path.resolve()),'ZIP must be outside draft directory')
    zip_files(out,[(f'{path.name}/{p.relative_to(path).as_posix()}',p) for p in path.rglob('*') if p.is_file()])


def export_skills(out):
    files=sorted(ROOT.glob('skills/*/SKILL.md'))
    require(bool(files),'No factory skills')
    require(not out.exists() or not any(out.iterdir()),'Output must be absent or empty')
    for path in files:
        name=skill_check(path)
        folder=out/'markdown'
        folder.mkdir(parents=True,exist_ok=True)
        (folder/f'{name}.md').write_bytes(path.read_bytes())
        zip_files(out/'zip'/f'{name}.zip', [('SKILL.md',path)])


def new(request,out):
    req=read_json(request)
    require(isinstance(req,dict) and slug(req.get('agent_id')),'Invalid request agent_id')
    require(all(nonempty(req.get(k)) for k in ('name','owner','goal','output')), 'Missing request fields')
    require(req.get('data_class') in ALLOWED_DATA,'Only public/synthetic allowed')
    for key in ('non_goals','acceptance_criteria'):
        require(isinstance(req.get(key),list) and all(nonempty(v) for v in req[key]),f'Invalid {key}')
    require(len(req['acceptance_criteria'])>=3,'Three acceptance criteria required')
    path=out/req['agent_id']
    path.mkdir(parents=True,exist_ok=False)
    m={k:req[k] for k in ('agent_id','name','owner','data_class')}
    m.update(version='0.1.0',status='draft',target='copilot-studio-dev',deployment_allowed=False,skills=[])
    write_json(path/'manifest.json',m)
    (path/'REQUIREMENTS.md').write_text('# Requirements\n\n'+req['goal']+'\n\nOutput: '+req['output']+'\n\nNon-goals:\n'+'\n'.join('- '+v for v in req['non_goals'])+'\n\nAcceptance:\n'+'\n'.join('- '+v for v in req['acceptance_criteria'])+'\n\n[TODO] Review scope and assumptions.\n',encoding='utf-8')
    for doc in DOCS[1:]:
        (path/doc).write_text('# '+doc[:-3]+'\n\n[TODO] Complete using the appropriate Factory skill.\n',encoding='utf-8')
    write_json(path/'TOOLS.json',[])
    write_json(path/'TESTS.json',[])
    return path


def check():
    actual={skill_check(p) for p in ROOT.glob('skills/*/SKILL.md')}
    conf=read_json(ROOT/'agents/f00-factory/config.json')
    require(len(actual)==6 and set(conf['skills'])==actual,'Factory skill configuration mismatch')
    require(conf['deployment_allowed'] is False and conf['status']=='draft','Factory must be draft')
    require(all(conf[k]==[] for k in ('tools','connected_agents','knowledge_sources')),'Unexpected runtime integration')
    registry=read_json(ROOT/'registry/skills.json')
    require({s['skill_id'] for s in registry}==actual and len(registry)==6,'Skill registry mismatch')
    for s in registry:
        require(s['path']==f"skills/{s['skill_id']}/SKILL.md" and s['status']=='draft','Registry invalid')
    agents=read_json(ROOT/'registry/agents.json')
    require(len(agents)==1 and agents[0]['agent_id']==conf['agent_id'] and agents[0]['evaluation_status']=='NOT_RUN','Invalid initial agent registry')
    validate_tests(read_json(ROOT/'evaluations/factory-cases.json'))
    validate(ROOT/'examples/demo-report-agent')
    require((ROOT/'agents/f00-factory/INSTRUCTIONS.md').stat().st_size>100,'Missing instructions')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    commands=p.add_subparsers(dest='command',required=True)
    commands.add_parser('check')
    q=commands.add_parser('validate'); q.add_argument('path',type=Path)
    q=commands.add_parser('package'); q.add_argument('path',type=Path); q.add_argument('--out',type=Path,required=True)
    q=commands.add_parser('skills'); q.add_argument('--out',type=Path,required=True)
    q=commands.add_parser('new'); q.add_argument('request',type=Path); q.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    try:
        if a.command=='check': check()
        elif a.command=='validate': validate(a.path)
        elif a.command=='package': package(a.path,a.out)
        elif a.command=='skills': export_skills(a.out)
        elif a.command=='new': print('Incomplete scaffold:',new(a.request,a.out))
        print('OK:',a.command,'(offline only; no runtime validation or approval)')
    except (OSError,ValueError,TypeError,KeyError) as e:
        print('BLOCKED:',e,file=sys.stderr); return 1
    return 0

if __name__=='__main__':
    sys.exit(main())
