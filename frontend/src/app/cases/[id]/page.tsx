"use client";
import {useEffect,useState,useRef,useCallback} from "react";
import {useParams} from "next/navigation";
import {api,ApiError,type Case,type User,type Job,type Proposal,type History,type Evidence,type RankedLeads} from "@/lib/client";
import {money} from "@/lib/money";
const ACTIVE=new Set(["QUEUED","RUNNING"]);
const modes=["RULES","FIXTURE","FIXED_LIVE","AGENT_LIVE"];
export default function Detail(){
  const {id}=useParams<{id:string}>();
  const path="cases/"+encodeURIComponent(id);
  const [item,setItem]=useState<Case|null>(null);
  const [user,setUser]=useState<User|null>(null);
  const [history,setHistory]=useState<History|null>(null);
  const [evidence,setEvidence]=useState<Evidence|null>(null);
  const [query,setQuery]=useState(""),[leads,setLeads]=useState<RankedLeads|null>(null);
  const [job,setJob]=useState<Job|null>(null);
  const [proposal,setProposal]=useState<Proposal|null>(null);
  const [mode,setMode]=useState("FIXTURE"),[reason,setReason]=useState("");
  const [error,setError]=useState(""),[busy,setBusy]=useState(false),[pollPaused,setPollPaused]=useState(false);
  const [stale,setStale]=useState(false);
  const pending=useRef<{intent:string;key:string}|null>(null);
  const refresh=useCallback(async()=>{
    const [c,u,h]=await Promise.all([api<Case>(path),api<User>("auth/me"),api<History>(path+"/history")]);
    setItem(c);setUser(u);setHistory(h);
    const first=h.jobs[0];
    const j=first?await api<Job>("investigations/"+first.investigation_id):null;
    setJob(j);
    setProposal(j?.proposal_id?await api<Proposal>("proposals/"+j.proposal_id):null);
    setStale(false);
  },[path]);
  useEffect(()=>{const timer=setTimeout(()=>{refresh().catch(e=>setError(String(e)));},0);return()=>clearTimeout(timer);},[refresh]);
  const jid=job?.investigation_id,active=!!job&&ACTIVE.has(job.status);
  useEffect(()=>{
    if(!jid||!active||pollPaused)return;
    let stopped=false,timer:ReturnType<typeof setTimeout>,failures=0;
    async function poll(){
      try{
        const j=await api<Job>("investigations/"+jid);
        if(stopped)return;
        setJob(j);failures=0;
        if(ACTIVE.has(j.status))timer=setTimeout(poll,1200);
        else await refresh();
      }catch(e){
        if(stopped)return;
        failures++;
        setError(String(e));
        if(failures>=3||e instanceof ApiError&&e.status===401)setPollPaused(true);
        else timer=setTimeout(poll,1200*2**failures);
      }
    }
    timer=setTimeout(poll,600);
    return()=>{stopped=true;clearTimeout(timer);};
  },[jid,active,pollPaused,refresh]);
  async function source(key:string){setError("");setEvidence(null);try{setEvidence(await api<Evidence>(path+"/evidence/"+encodeURIComponent(key)));}catch(e){setError(String(e));}}
  async function rank(){setError("");try{setLeads(await api<RankedLeads>(path+"/ranked-leads?"+new URLSearchParams({query,limit:"3"})));}catch(e){setError(String(e));}}
  async function start(){setBusy(true);setError("");try{await api(path+"/investigations",{mode});setPollPaused(false);await refresh();}catch(e){setError(String(e));}finally{setBusy(false);}}
  async function action(operation:"approve"|"reject"|"apply"){
    if(!proposal||stale)return;
    const body=operation==="apply"?{expected_proposal_digest:proposal.proposal_digest}:{expected_proposal_digest:proposal.proposal_digest,reason};
    const intent=JSON.stringify([proposal.proposal_id,operation,body]);
    if(pending.current&&pending.current.intent!==intent){setError("An unresolved request exists. Refresh and explicitly discard it before a new intent.");return;}
    if(!pending.current)pending.current={intent,key:crypto.randomUUID()};
    setBusy(true);setError("");
    try{
      await api("proposals/"+proposal.proposal_id+"/"+operation,body,pending.current.key);
      pending.current=null;
      await refresh();
    }catch(e){
      setError(String(e));
      if(e instanceof ApiError&&e.status===409){setStale(true);pending.current=null;}
    }finally{setBusy(false);}
  }
  return <><h1>Case {item?.entity_key??""}</h1><button disabled={busy} onClick={()=>{setError("");setPollPaused(false);refresh().catch(e=>setError(String(e)));}}>Refresh case</button>
    {user&&<p className="muted">Signed in as {user.role} · {user.email}</p>}
    {item&&<><section><div className="grid2"><div>Financial state <strong>{item.observation.financial_classification}</strong></div><div>Workflow <strong>{item.workflow_state}</strong></div><div>Computed <strong>{money(item.observation.computed_minor)}</strong></div><div>Declared {money(item.observation.declared_minor)}</div><div>Bank {money(item.observation.actual_minor)}</div><div>Difference <strong>{money(item.observation.difference_minor)}</strong></div></div><p>As of {item.as_of}</p><p className="muted">Revision {item.revision_id} · evidence version {item.evidence_version} · workflow version {item.workflow_version}</p><p>Calculation reasons: {item.observation.reasons.join(", ")||"None"}</p><p>Episode {item.episode} · observation digest <code>{item.observation.relevant_digest}</code></p><h2>Source coverage at pinned revision</h2><dl>{Object.entries(item.coverage_readiness).map(([kind,ready])=><div key={kind}><dt>{kind}</dt><dd>{ready?"COMPLETE":"INCOMPLETE"}</dd></div>)}</dl><p className="muted">Coverage is a declared synthetic source contract, not proof of real-world completeness.</p></section>
    <section><h2>Source evidence</h2>{item.evidence_keys.map(k=><button key={k} onClick={()=>source(k)}>{k}</button>)}{evidence&&<div><strong>{evidence.authority}</strong>{evidence.authority==="UNTRUSTED_NOTE"&&<p>Unverified note — navigation only, not authorization.</p>}<p>{evidence.filename} · row {evidence.row_number}</p><pre>{JSON.stringify(evidence.fields,null,2)}</pre><code>{evidence.payload_digest}</code></div>}</section>
    <section><h2>Ranked evidence navigation</h2><p>Read-only search of case-scoped notes. A navigation score is not financial evidence or authority.</p><label htmlFor="lead-query">Note search</label><input id="lead-query" value={query} maxLength={128} onChange={e=>setQuery(e.target.value)}/><button disabled={!query.trim()} onClick={rank}>Rank notes</button>{leads&&<><p>{leads.ranking.policy} · {leads.ranking.score_type}</p><p>Model digest: <code>{leads.ranking.model_digest??"Unavailable"}</code></p><p>Fallback: {leads.ranking.fallback_reason??"None — frozen policy"}</p><p>Delivered {leads.ranks.length} of {leads.ranking.candidate_count} leads (budget 3); {leads.remaining_count} remaining.</p>{leads.ranks.map(r=><p key={r.stable_key}>#{r.rank} <button onClick={()=>source(r.stable_key)}>{r.stable_key}</button> score {r.score??"unscored"}</p>)}</>}</section>
    <section><h2>Investigation</h2><p>FIXTURE is scripted offline evidence retrieval, not live AI. RULES is deterministic. Live modes are disabled.</p>
      {user?.role==="ANALYST"&&<><label htmlFor="mode">Mode</label><select id="mode" value={mode} onChange={e=>setMode(e.target.value)}>{modes.map(m=><option key={m}>{m}</option>)}</select><button disabled={busy||active||!["OPEN","NEEDS_EVIDENCE"].includes(item.workflow_state)} onClick={start}>Start investigation</button></>}
      {job&&<><p><strong>{job.mode} · {job.status}</strong> · attempt {job.attempt}</p><pre>{JSON.stringify(job.counters,null,2)}</pre>{job.error&&<p role="alert">{job.error.code}</p>}{pollPaused&&<p>Polling paused after repeated errors. Refresh to resume.</p>}{!proposal&&job.finding!=null&&<pre>{JSON.stringify(job.finding,null,2)}</pre>}</>}
      {proposal&&<><h2>Verified proposal · {proposal.state}</h2><p>Verifier: {proposal.verification.diagnosis_status} / {proposal.verification.action_status}</p><p>Proposal digest: <code>{proposal.proposal_digest}</code></p>
        <details><summary>Candidate hypotheses (untrusted until verified)</summary><pre>{JSON.stringify(proposal.candidate,null,2)}</pre></details>
        <details open><summary>Independent predicate results</summary><pre>{JSON.stringify(proposal.verification.checks,null,2)}</pre></details>
        {proposal.simulation&&<div><h2>{proposal.state==="APPLIED"?"Historical counterfactual — correction applied":"Counterfactual — not an applied correction"}</h2><p>Before {money(proposal.simulation.before?.computed_minor??null)} → projected {money(proposal.simulation.after?.computed_minor??null)}</p><p>{proposal.simulation.eligible_counterfactual?"Verified eligible simulation":"Ineligible simulation"}</p><pre>{JSON.stringify(proposal.simulation.violations,null,2)}</pre></div>}
        <details><summary>Delivered evidence manifest</summary><pre>{JSON.stringify(proposal.manifest,null,2)}</pre></details>
        {user?.role==="REVIEWER"&&<><h2>Reviewer controls</h2>{proposal.state==="PROPOSED"&&<><label htmlFor="reason">Decision reason</label><textarea id="reason" maxLength={1024} value={reason} onChange={e=>setReason(e.target.value)}/><div><button disabled={busy||stale||!reason.trim()} onClick={()=>action("approve")}>Approve</button><button disabled={busy||stale||!reason.trim()} onClick={()=>action("reject")}>Reject</button></div></>}{proposal.state==="APPROVED"&&<button disabled={busy||stale} onClick={()=>action("apply")}>Apply verified correction</button>}{stale&&<p role="alert">Conflict or stale proposal. Refresh before another decision.</p>}<button disabled={busy} onClick={()=>{pending.current=null;setError("");refresh().catch(e=>setError(String(e)));}}>Discard pending intent and refresh</button></>}
      </>}
    </section><section><h2>Audit timeline</h2>{history?.audit.map(e=><div key={e.id}><p><strong>{e.action}</strong> · {e.subject_type} · {e.occurred_at}</p>{e.after_digest&&<code>{e.after_digest}</code>}</div>)}{history?.audit_truncated&&<p>Most recent 100 events shown.</p>}</section></>}
    {error&&<p role="alert" className="error">{error}</p>}</>;
}
