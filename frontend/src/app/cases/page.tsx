"use client";
import Link from "next/link";
import {useEffect,useState} from "react";
import {api,type CasePage,type Case} from "@/lib/client";
import {money} from "@/lib/money";
export default function Cases(){
  const [page,setPage]=useState<CasePage|null>(null);const [error,setError]=useState("");
  const [financial,setFinancial]=useState("");const [workflow,setWorkflow]=useState("");
  async function load(cursor?:string){setError("");try{setPage(await api<CasePage>("cases?limit=25"+(cursor?"&cursor="+encodeURIComponent(cursor):"")));}catch(e){setError(String(e));}}
  useEffect(()=>{let active=true;api<CasePage>("cases?limit=25").then(result=>{if(active)setPage(result);}).catch(e=>{if(active)setError(String(e));});return()=>{active=false;};},[]);
  const rows=(page?.items??[]).filter((c:Case)=>(!financial||c.observation.financial_classification===financial)&&(!workflow||c.workflow_state===workflow));
  return <><h1>Exception cases</h1><section><div className="grid2"><div><label htmlFor="financial">Financial state (current page)</label><select id="financial" value={financial} onChange={e=>setFinancial(e.target.value)}><option value="">All</option>{[...new Set(page?.items.map(c=>c.observation.financial_classification))].map(x=><option key={x}>{x}</option>)}</select></div><div><label htmlFor="workflow">Workflow state (current page)</label><select id="workflow" value={workflow} onChange={e=>setWorkflow(e.target.value)}><option value="">All</option>{[...new Set(page?.items.map(c=>c.workflow_state))].map(x=><option key={x}>{x}</option>)}</select></div></div><table><thead><tr><th>Case</th><th>Financial</th><th>Workflow</th><th>Difference</th></tr></thead><tbody>{rows.map(c=><tr key={c.case_id}><td><Link href={"/cases/"+c.case_id}>{c.entity_key}</Link></td><td>{c.observation.financial_classification}</td><td>{c.workflow_state}</td><td>{money(c.observation.difference_minor)}</td></tr>)}</tbody></table><button onClick={()=>load()}>Refresh</button><button disabled={!page?.next_cursor} onClick={()=>load(page?.next_cursor??undefined)}>Next page</button></section>{error&&<p role="alert" className="error">{error}</p>}</>;
}
