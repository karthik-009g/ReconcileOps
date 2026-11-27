"use client";
import {useEffect,useState} from "react";
import {useParams} from "next/navigation";
import {api,type Case} from "@/lib/client";
import {money} from "@/lib/money";
export default function Detail(){
  const {id}=useParams<{id:string}>();const [item,setItem]=useState<Case|null>(null);const [evidence,setEvidence]=useState<unknown>(null);const [error,setError]=useState("");
  useEffect(()=>{api<Case>("cases/"+encodeURIComponent(id)).then(setItem).catch(e=>setError(String(e)));},[id]);
  async function source(key:string){try{setEvidence(await api("cases/"+encodeURIComponent(id)+"/evidence/"+encodeURIComponent(key)));}catch(e){setError(String(e));}}
  return <><h1>Case {item?.entity_key??""}</h1>{item&&<><section><div className="grid2"><div>Financial state <strong>{item.observation.financial_classification}</strong></div><div>Workflow <strong>{item.workflow_state}</strong></div><div>Computed {money(item.observation.computed_minor)}</div><div>Declared {money(item.observation.declared_minor)}</div><div>Bank {money(item.observation.actual_minor)}</div><div>Difference {money(item.observation.difference_minor)}</div></div><p>As of {item.as_of}</p><p className="muted">Revision {item.revision_id}</p></section><section><h2>Source evidence</h2>{item.evidence_keys.map(k=><button key={k} onClick={()=>source(k)}>{k}</button>)}{evidence!==null&&<pre>{JSON.stringify(evidence,null,2)}</pre>}</section></>}{error&&<p role="alert" className="error">{error}</p>}</>;
}
