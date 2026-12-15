type Option={id:string;name:string;version:number};
export function DelegationGraph({supervisor,options,selected,status}:{supervisor:string;options:Option[];selected?:string|null;status?:string}){
 return <section aria-label="Supervisor-Aufrufpfade" className="rounded-lg border border-slate-200 p-3 space-y-3">
   <h3>Supervisor-Aufrufpfade</h3>
   <div className="mx-auto max-w-sm rounded-lg border border-teal-700 p-3 text-center"><small>Supervisor · Schritt 1</small><p className="font-semibold break-words">{supervisor}</p></div>
   <p className="text-center text-xs text-slate-600">↓ Wählt genau einen erlaubten Spezialisten ↓</p>
   <div className="grid gap-2 sm:grid-cols-2">{options.map((o,i)=><div key={o.id} className={"rounded-lg border p-3 "+(selected===o.id?"border-teal-600 bg-teal-50":"border-slate-200")}>
     <small>Option {i+1} · v{o.version}</small><p className="font-semibold break-words">{o.name}</p>
     <p className="text-xs">{selected===o.id?"Aufgerufen · "+(status??"Status unbekannt"):selected?"Nicht aufgerufen":"Möglicher Aufruf"}</p>
   </div>)}</div>
   <p className="text-center text-xs text-slate-600">↓ Ergebnis des gewählten Spezialisten · menschliche Endfreigabe ↓</p>
   <small>Begrenzte Delegation: kein freier rekursiver Agentenaufruf. Auswahl basiert auf der gespeicherten Job-Zuordnung, nicht auf einer Vermutung.</small>
 </section>
}
