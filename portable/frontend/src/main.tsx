import React, {useEffect,useState} from "react";
import {createRoot} from "react-dom/client";
import "./style.css";

type Output={summary:string;content:string;blockers:string[];candidate?:{name:string;instructions:string}};
type Phase={seq:number;code:string;status:string;attempts:number;output:Output|null;error:string|null};
type Run={id:string;seq:number;attempt:number;status:string;call_reservations:number;error:string|null};
type Job={id:string;title:string;kind:string;status:string;mode:string;model:string;completed:number;total:number};
type Detail=Job & {requirement:string;phases:Phase[];runs:Run[];digest:string|null;review_note:string|null};
type Agent={id:string;name:string;instructions:string;mode:string;version:number;model:string};
type Skill={id:string;name:string;method:string;version:string};
type Config={mode:string;model:string;max_attempts:number;external_tools:boolean;skill_version:string};
const statusNames:Record<string,string>={queued:"Warteschlange",running:"In Arbeit",pending:"Ausstehend",done:"Erledigt",review:"Freigabe",approved:"Freigegeben",rejected:"Abgelehnt",failed:"Fehlgeschlagen",blocked:"Blockiert",retry:"Wiederholung"};
function State({value}:{value:string}) {return <span className={"status "+value}>{statusNames[value]||value}</span>}
function App(){
 const [token,setToken]=useState(""),[draftToken,setDraftToken]=useState(""),[config,setConfig]=useState<Config|null>(null);
 const [jobs,setJobs]=useState<Job[]>([]),[agents,setAgents]=useState<Agent[]>([]),[skills,setSkills]=useState<Skill[]>([]);
 const [selected,setSelected]=useState(""),[detail,setDetail]=useState<Detail|null>(null);
 const [title,setTitle]=useState(""),[task,setTask]=useState(""),[agentId,setAgentId]=useState(""),[dataClass,setDataClass]=useState("SYNTHETIC");
 const [note,setNote]=useState(""),[error,setError]=useState(""),[busy,setBusy]=useState(false);
 const [tab,setTab]=useState<"jobs"|"agents"|"skills">("jobs");
 async function api<T>(path:string,method="GET",body?:unknown,auth=token):Promise<T>{
  const r=await fetch("/api/"+path,{method,headers:{"Authorization":"Bearer "+auth,...(body===undefined?{}:{"Content-Type":"application/json"})},body:body===undefined?undefined:JSON.stringify(body)});
  if(!r.ok) throw new Error("API "+r.status+" – "+(r.status===401?"Token prüfen":r.status===409?"Zustand aktualisieren":"Anfrage fehlgeschlagen"));
  return r.json() as Promise<T>;
 }
 useEffect(()=>{
  if(!token)return;
  let active=true,loading=false;
  async function refresh(){
   if(loading)return;loading=true;
   try{
    const [j,a,s,c,d]=await Promise.all([api<Job[]>("jobs"),api<Agent[]>("agents"),api<Skill[]>("skills"),api<Config>("config"),selected?api<Detail>("jobs/"+selected):Promise.resolve(null)]);
    if(active){setJobs(j);setAgents(a);setSkills(s);setConfig(c);setDetail(d);setError("");}
   }catch(e){if(active)setError(String(e));}finally{loading=false;}
  }
  void refresh();const timer=window.setInterval(refresh,2000);
  return ()=>{active=false;window.clearInterval(timer)};
 },[token,selected]);
 async function create(e:React.FormEvent){
  e.preventDefault();setBusy(true);setError("");
  try{const j=await api<Detail>("jobs","POST",{title,requirement:task,data_class:dataClass,agent_id:agentId||null});setSelected(j.id);setDetail(j);setTitle("");setTask("");setNote("");}
  catch(e){setError(String(e))}finally{setBusy(false)}
 }
 async function review(decision:"approve"|"reject"){
  if(!detail?.digest)return;setBusy(true);
  try{const d=await api<Detail>("jobs/"+detail.id+"/review","POST",{decision,digest:detail.digest,note});setDetail(d);setNote("");}
  catch(e){setError(String(e))}finally{setBusy(false)}
 }
 if(!token)return <main className="login"><div className="panel"><div className="eyebrow">SELF-HOSTED / V0.1</div><h1>Agent Factory</h1><p>Lokales Control Center. Token aus deiner privaten .env-Datei eingeben.</p><form onSubmit={e=>{e.preventDefault();setToken(draftToken);setDraftToken("")}}><label>Factory Token<input type="password" autoComplete="off" value={draftToken} onChange={e=>setDraftToken(e.target.value)} required minLength={24}/></label><button>Anmelden</button></form></div></main>;
 return <><header><div><div className="eyebrow">CONTROL CENTER / V0.1</div><h1>Agent Factory</h1><p>{config?config.mode+" · "+config.model:"Verbindung wird geprüft"}</p></div><button className="secondary" onClick={()=>{setToken("");setConfig(null);setJobs([]);setAgents([]);setSkills([]);setSelected("");setDetail(null);setTitle("");setTask("");setAgentId("");setNote("");setError("")}}>Abmelden</button></header>
 <main>{error&&<div className="error" role="alert">{error}</div>}
 {config?.mode==="mock"&&<p className="notice">Demo-Modus: deterministische Platzhalter, keine echte KI-Ausführung und keine fachliche Testevidenz.</p>}
 <div className="metrics"><article><small>Aufträge (letzte 100)</small><strong>{jobs.length}</strong></article><article><small>Offen / in Arbeit</small><strong>{jobs.filter(j=>["queued","running"].includes(j.status)).length}</strong></article><article><small>Freigaben offen</small><strong>{jobs.filter(j=>j.status==="review").length}</strong></article><article><small>Registrierte Agenten</small><strong>{agents.length}</strong></article></div>
 <nav aria-label="Ansicht">{(["jobs","agents","skills"] as const).map(x=><button key={x} className={tab===x?"active":"secondary"} onClick={()=>setTab(x)}>{({jobs:"Aufträge",agents:"Agent Registry",skills:"Skill Library"})[x]}</button>)}</nav>
 {tab==="jobs"&&<div className="layout"><section className="panel"><h2>Neuer Auftrag</h2><form onSubmit={create}><label>Ausführung<select value={agentId} onChange={e=>setAgentId(e.target.value)}><option value="">Factory – neuen Agenten entwickeln</option>{agents.map(a=><option key={a.id} value={a.id} disabled={a.mode==="mock"&&config?.mode!=="mock"}>{a.name} ({a.mode})</option>)}</select></label><label>Titel<input value={title} onChange={e=>setTitle(e.target.value)} required maxLength={100}/></label><label>Aufgabenbeschreibung<textarea rows={6} value={task} onChange={e=>setTask(e.target.value)} required maxLength={12000}/></label><label>Datenklasse<select value={dataClass} onChange={e=>setDataClass(e.target.value)}><option>SYNTHETIC</option><option>PUBLIC</option></select></label><small>Keine personenbezogenen Daten oder Zugangsdaten eingeben. Die Datenklasse ist eine Selbsterklärung.</small><button disabled={busy}>Auftrag erstellen</button></form><hr/><h2>Auftragsliste</h2>{jobs.map(j=><button key={j.id} className={"job "+(selected===j.id?"chosen":"")} onClick={()=>{setSelected(j.id);setDetail(null);setNote("")}}><span>{j.title}<small>{j.completed}/{j.total} Phasen · {j.mode}</small></span><State value={j.status}/></button>)}</section>
 <section className="panel">{detail?<><div className="heading"><h2>{detail.title}</h2><State value={detail.status}/></div><p>{detail.requirement}</p><small>{detail.mode} · {detail.model} · {detail.id}</small><h3>Pipeline</h3>{detail.phases.map(p=><article className="phase" key={p.seq}><div className="heading"><b>{p.code} · {skills.find(s=>s.id===p.code)?.name}</b><State value={p.status}/></div><small>Versuche: {p.attempts}</small>{p.error&&<p className="error">{p.error}</p>}{p.output&&<details><summary>{p.output.summary}</summary><pre>{p.output.content}</pre>{p.output.blockers.map((b,i)=><p key={i} className="error">{b}</p>)}{p.output.candidate&&<><h4>{p.output.candidate.name}</h4><pre>{p.output.candidate.instructions}</pre></>}</details>}</article>)}<h3>Ausführungshistorie</h3>{detail.runs.map(r=><div key={r.id} className="run"><span>{detail.phases[r.seq]?.code} · Versuch {r.attempt} · reservierte Modellaufrufe {r.call_reservations}</span><State value={r.status}/></div>)}{detail.status==="review"&&<form onSubmit={e=>e.preventDefault()}><h3>Menschliche Freigabe</h3><small>Prüfe alle Phasen und den Kandidaten. Freigabe registriert nur einen textbasierten Agenten, kein Deployment.</small><label>Prüfvermerk<textarea value={note} onChange={e=>setNote(e.target.value)} required maxLength={1000}/></label><div className="actions"><button disabled={busy||!note.trim()} onClick={()=>void review("approve")}>Freigeben</button><button className="secondary" disabled={busy||!note.trim()} onClick={()=>void review("reject")}>Ablehnen</button></div></form>}{detail.review_note&&<p>Prüfvermerk: {detail.review_note}</p>}</>:<p>Wähle einen Auftrag oder erstelle einen neuen.</p>}</section></div>}
 {tab==="agents"&&<section className="panel"><h2>Freigegebene Agenten</h2>{!agents.length&&<p>Nach einer Factory-Freigabe erscheinen Agenten hier.</p>}{agents.map(a=><article className="phase" key={a.id}><div className="heading"><h3>{a.name}</h3><small>v{a.version} · {a.mode}</small></div><details><summary>Instruktionen ansehen</summary><pre>{a.instructions}</pre></details><button disabled={a.mode==="mock"&&config?.mode!=="mock"} onClick={()=>{setAgentId(a.id);setTab("jobs")}}>Auftrag mit Agent erstellen</button></article>)}</section>}
 {tab==="skills"&&<section className="panel"><h2>Engineering Skills</h2><div className="skillgrid">{skills.map(s=><article className="phase" key={s.id}><small>{s.id} · v{s.version}</small><h3>{s.name}</h3><p>{s.method}</p></article>)}</div></section>}
 </main></>;
}
createRoot(document.getElementById("root")!).render(<App/>);
