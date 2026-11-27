"use client";
import {useState,useEffect} from "react";
import {api,ApiError,type Batch,type Run,type User} from "@/lib/client";
const types=["PAYOUTS","EVENTS","BANK","EVIDENCE","COVERAGE"];
export default function Imports(){
  const [user,setUser]=useState<User|null>(null);const [kind,setKind]=useState(types[0]);const [file,setFile]=useState<File|null>(null);
  const [batch,setBatch]=useState<Batch|null>(null);const [run,setRun]=useState<Run|null>(null);
  const [stamp,setStamp]=useState("2026-11-24T12:00:00+05:30");const [error,setError]=useState("");const [busy,setBusy]=useState(false);
  useEffect(()=>{api<User>("auth/me").then(setUser).catch(e=>setError(String(e)));},[]);
  async function upload(e:React.FormEvent<HTMLFormElement>){e.preventDefault();if(!file)return;const form=new FormData(e.currentTarget);setBusy(true);setError("");setBatch(null);
    try{const result=await api<Batch>("imports",form);setBatch(await api<Batch>("imports/"+result.batch_id));}
    catch(e){setError(String(e));if(e instanceof ApiError&&typeof e.details?.batch_id==="string"){try{setBatch(await api<Batch>("imports/"+e.details.batch_id));}catch{setBatch(null);}}}finally{setBusy(false);}}
  async function reconcile(){setBusy(true);setError("");try{setRun(await api<Run>("reconciliation-runs",{mode:"CURRENT",as_of:stamp}));}catch(e){setError(String(e));}finally{setBusy(false);}}
  return <><h1>Import source files</h1><p className="muted">Only synthetic source files. Select source type explicitly; amounts are stored in paise.</p><section><form onSubmit={upload}><label htmlFor="type">Source type</label><select name="source_type" id="type" value={kind} onChange={e=>setKind(e.target.value)}>{types.map(t=><option key={t}>{t}</option>)}</select><label htmlFor="file">Source file</label><input name="file" id="file" type="file" onChange={e=>setFile(e.target.files?.[0]??null)} required/><div><button disabled={busy||user?.role!=="ANALYST"||!file}>Upload</button></div></form>{batch&&<div><h2>Import receipt</h2><pre>{JSON.stringify(batch,null,2)}</pre></div>}</section><section><h2>Current reconciliation</h2><label htmlFor="stamp">As of (ISO timestamp with offset)</label><input id="stamp" value={stamp} onChange={e=>setStamp(e.target.value)}/><div><button disabled={busy||user?.role!=="ANALYST"} onClick={reconcile}>Run CURRENT</button></div>{run&&<pre>{JSON.stringify(run,null,2)}</pre>}</section>{error&&<p role="alert" className="error">{error}</p>}</>;
}
