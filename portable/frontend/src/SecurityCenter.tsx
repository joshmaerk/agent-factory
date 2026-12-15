import {useState} from "react";
type Finding={name:string;high:number;critical:number;fixable:number};
type Report={run_id:string;commit:string;date:string;images:Finding[]};
const historical:Report={run_id:"49467414243",commit:"3cdb92fe6eff5299852d4fc96994b99d428beef3",date:"2026-12-15",images:[{name:"Backend",high:47,critical:0,fixable:0},{name:"Frontend",high:0,critical:0,fixable:0},{name:"Qdrant",high:97,critical:3,fixable:54},{name:"PostgreSQL",high:28,critical:1,fixable:29}]};
function validate(x:unknown):Report{
 if(typeof x!=="object"||!x)throw Error("Ungültiges Format");
 const r=x as Report;
 if(!/^\d{1,20}$/.test(r.run_id)||!/^[a-f0-9]{40}$/.test(r.commit)||!/^\d{4}-\d{2}-\d{2}$/.test(r.date)||!Array.isArray(r.images)||r.images.length!==4)throw Error("Ungültige Audit-Metadaten");
 const names=["Backend","Frontend","Qdrant","PostgreSQL"];
 if(new Set(r.images.map(i=>i.name)).size!==4||r.images.some(i=>!names.includes(i.name)||![i.high,i.critical,i.fixable].every(n=>Number.isSafeInteger(n)&&n>=0&&n<=100000)||i.fixable>i.high+i.critical))throw Error("Ungültige Befunde");
 return r
}
export function SecurityCenter(){
 const [report,setReport]=useState(historical),[imported,setImported]=useState(false),[error,setError]=useState("");
 const total=report.images.reduce((n,r)=>n+r.high+r.critical,0),critical=report.images.reduce((n,r)=>n+r.critical,0);
 async function load(file?:File){if(!file)return;setError("");try{if(file.size>65536)throw Error("Datei zu groß");setReport(validate(JSON.parse(await file.text())));setImported(true)}catch(e){setError(String(e))}}
 return <div className="space-y-5"><p className="notice">Security Center · versionsgebundene Audit-Evidenz, keine Live-Sicherheitsfreigabe. Ein historischer oder lokal geladener Bericht belegt nicht den Zustand des laufenden Containers.</p>{error&&<p className="error">{error}</p>}
 <div className="grid gap-3 md:grid-cols-3">{[["Hohe Befunde",total-critical],["Kritische Befunde",critical],["Container geprüft",report.images.length]].map(([label,n])=><article key={label} className="panel"><div className="eyebrow">{label}</div><div className="mt-2 text-3xl font-semibold">{n}</div></article>)}</div>
 <section className="panel space-y-3"><div className="heading"><h2>Container Security Audit</h2><span className="status">{imported?"Lokal importiert · ungeprüft":"Historischer CI-Bericht"}</span></div><p className="text-sm">Audit-Datum {report.date} · Commit {report.commit.slice(0,12)}</p><a className="text-sm underline text-teal-700" href={"https://github.com/joshmaerk/agent-factory/actions/runs/"+report.run_id} target="_blank" rel="noopener noreferrer">Audit-Quelle in GitHub öffnen</a>{report.images.map(i=><article className="phase" key={i.name}><div className="heading"><h3>{i.name}</h3><span className="status">{i.high+i.critical===0?"Keine HIGH/CRITICAL-Befunde":"Befunde offen"}</span></div><div className="grid grid-cols-3 gap-2 text-sm"><span>{i.high} hoch</span><span>{i.critical} kritisch</span><span>{i.fixable} mit Fixangabe</span></div></article>)}<small>Scanner-Zeilen, keine eindeutigen CVEs oder Exploitabilitätsbewertung. Keine automatische Risikoakzeptanz.</small><label>Audit-Zusammenfassung lokal laden<input type="file" accept=".json,application/json" onChange={e=>void load(e.target.files?.[0])}/></label><small>Nur im Browser verarbeitet, nicht gespeichert oder hochgeladen. Die Dateiquelle ist nicht authentifiziert.</small><button className="secondary" onClick={()=>{setReport(historical);setImported(false);setError("")}}>Historischen Bericht anzeigen</button></section>
 <section className="panel space-y-2"><h2>Release Guardrails</h2><p className="text-sm">Der CI-Audit bleibt für HIGH und CRITICAL Befunde strikt. Kein automatischer Produktionsrelease. Web-Container ohne Root-Rechte, Datenbanken im internen Docker-Netz, keine veröffentlichten Datenbankports in der Standardkonfiguration. Änderungen am lokalen Stack müssen separat geprüft werden.</p><small>Benutzerrechte, Host-Sicherheit, tatsächliche Image-Digests und externe Anbieter werden hier nicht live verifiziert.</small></section></div>
}
