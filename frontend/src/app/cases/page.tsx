"use client";
import Link from "next/link";
import {useEffect,useState,useCallback} from "react";
import {api,type CasePage} from "@/lib/client";
import {money} from "@/lib/money";
const FINANCIAL=["AMOUNT_MISMATCH","MISSING_BANK_ENTRY","AMBIGUOUS_MATCH","TIMING_DIFFERENCE","UNMATCHED_BANK_CREDIT","INCOMPLETE_SOURCE","DATA_INTEGRITY_ERROR","PENDING_NOT_DUE","MATCHED"];
const WORKFLOW=["OPEN","INVESTIGATING","NEEDS_EVIDENCE","AWAITING_REVIEW","APPROVED","RESOLVED_BY_DATA","RESOLVED_BY_ACTION"];
export default function Cases(){
  const [page,setPage]=useState<CasePage|null>(null);const [error,setError]=useState("");
  const [financial,setFinancial]=useState("");const [workflow,setWorkflow]=useState("");
  const url=useCallback((cursor?:string)=>{
    const q=new URLSearchParams({limit:"25"});
    if(financial)q.set("financial",financial);
    if(workflow)q.set("workflow",workflow);
    if(cursor)q.set("cursor",cursor);
    return "cases?"+q.toString();
  },[financial,workflow]);
  async function load(cursor?:string){setError("");try{setPage(await api<CasePage>(url(cursor)));}catch(e){setError(String(e));}}
  useEffect(()=>{let active=true;api<CasePage>(url()).then(result=>{if(active){setPage(result);setError("");}}).catch(e=>{if(active)setError(String(e));});return()=>{active=false;};},[url]);
  return <><h1>Exception cases</h1><section><div className="grid2"><div><label htmlFor="financial">Financial state</label><select id="financial" value={financial} onChange={e=>setFinancial(e.target.value)}><option value="">All</option>{FINANCIAL.map(x=><option key={x}>{x}</option>)}</select></div><div><label htmlFor="workflow">Workflow state</label><select id="workflow" value={workflow} onChange={e=>setWorkflow(e.target.value)}><option value="">All</option>{WORKFLOW.map(x=><option key={x}>{x}</option>)}</select></div></div><table><thead><tr><th>Case</th><th>Financial</th><th>Workflow</th><th>Difference</th><th>Coverage</th></tr></thead><tbody>{page?.items.map(c=><tr key={c.case_id}><td><Link href={"/cases/"+c.case_id}>{c.entity_key}</Link></td><td>{c.observation.financial_classification}</td><td>{c.workflow_state}</td><td>{money(c.observation.difference_minor)}</td><td>{Object.values(c.coverage_readiness).filter(Boolean).length}/4 complete</td></tr>)}</tbody></table>{page?.items.length===0&&<p>No matching cases.</p>}<button onClick={()=>load()}>Refresh</button><button disabled={!page?.next_cursor} onClick={()=>load(page?.next_cursor??undefined)}>Next page</button></section>{error&&<p role="alert" className="error">{error}</p>}</>;
}
