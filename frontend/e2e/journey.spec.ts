import {test,expect} from "@playwright/test";
import {readFileSync,writeFileSync} from "node:fs";
import {dirname,join,resolve} from "node:path";
const frontendOrigin=process.env.FRONTEND_ORIGIN??`http://127.0.0.1:${process.env.FRONTEND_PORT??"3100"}`;
const fixturePath=resolve(process.env.E2E_FIXTURE!);
const fixture=JSON.parse(readFileSync(fixturePath,"utf8"));
// Resolve copied synthetic files relative to the actual fixture location, not a container path.
const data=join(dirname(fixturePath),"sources");
test("actual analyst-to-reviewer correction and refusal controls",async({page})=>{
  async function login(email:string,password:string,role:string){
    await page.goto("/login");
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Password").fill(password);
    await page.getByRole("button",{name:"Sign in"}).click();
    await expect(page.getByText(role,{exact:true})).toBeVisible();
    // Browser must not possess readable access tokens.
    expect(await page.evaluate(()=>Object.keys(localStorage))).toEqual([]);
    expect(await page.evaluate(()=>document.cookie.includes("reconcile_session"))).toBe(false);
  }
  await login(fixture.analyst_email,fixture.analyst_password,"ANALYST");
  await page.goto("/imports");
  const upload=page.getByRole("button",{name:"Upload",exact:true});
  await page.getByLabel("Source type").selectOption("EVENTS");
  await page.getByLabel("Source file").setInputFiles({name:"bad.csv",mimeType:"text/csv",buffer:Buffer.from("broken_header\nbad\n")});
  await upload.click();
  await expect(page.locator("main p[role=alert].error")).toBeVisible();
  await expect(upload).toBeEnabled();
  for(const [kind,name] of Object.entries(fixture.files) as [string,string][]){
    await page.getByLabel("Source type").selectOption(kind);
    await page.getByLabel("Source file").setInputFiles(join(data,name));
    const response=page.waitForResponse(r=>r.url().endsWith("/api/proxy/imports")&&r.request().method()==="POST");
    await upload.click();
    const received=await response;
    const outcome=await received.json();
    expect(received.status(),kind+" import returned "+(outcome.error?.code??"success")).toBe(201);
    await expect(page.getByText('"filename": "'+name+'"',{exact:false})).toBeVisible();
    await expect(page.getByText('"status": "SUCCEEDED"',{exact:false})).toBeVisible();
  }
  await page.getByRole("button",{name:"Run CURRENT"}).click();
  await expect(page.getByText('"observation_count"',{exact:false})).toBeVisible();
  await page.goto("/cases");
  await Promise.all([page.waitForURL(/\/cases\/[0-9a-f-]{36}$/),page.getByRole("link",{name:"PO-1001",exact:true}).click()]);
  await expect(page.getByRole("heading",{name:"Case PO-1001",exact:true})).toBeVisible();
  const caseURL=page.url();
  await expect(page.getByText("AMOUNT_MISMATCH",{exact:true})).toBeVisible();
  await expect(page.getByText("−₹50.00",{exact:true})).toBeVisible();
  await expect(page.getByRole("heading",{name:"Source coverage at pinned revision"})).toBeVisible();
  await expect(page.locator("dd").filter({hasText:/^COMPLETE$/})).toHaveCount(4);
  const state=await (await page.request.get(caseURL.replace("/cases/","/api/proxy/cases/"))).json();
  expect(state.coverage_readiness).toEqual({PAYOUTS:true,EVENTS:true,BANK:true,EVIDENCE:true});
  await page.getByRole("button",{name:"EVIDENCE:MAP-1",exact:true}).click();
  await expect(page.getByText("TYPED_PROVIDER_MAP",{exact:true})).toBeVisible();
  await page.getByRole("button",{name:"EVIDENCE:NOTE-1",exact:true}).click();
  await expect(page.getByText("UNTRUSTED_NOTE",{exact:true})).toBeVisible();
  await expect(page.getByText("<img src=x onerror=alert(1)>",{exact:false})).toBeVisible();
  expect(await page.locator('img[src="x"]').count()).toBe(0);
  await page.getByLabel("Note search").fill("RSV-1");
  await page.getByRole("button",{name:"Rank notes"}).click();
  await expect(page.getByText("HEURISTIC · NAVIGATION_RELEVANCE_NOT_AUTHORITY",{exact:true})).toBeVisible();
  const multiple=process.env.E2E_MULTI_RANK_CONTROL==="true";
  await expect(page.getByText(multiple?"Delivered 3 of 4 leads (budget 3); 1 remaining.":"Delivered 1 of 1 leads (budget 3); 0 remaining.",{exact:true})).toBeVisible();
  const rankURL=caseURL.replace("/cases/","/api/proxy/cases/")+"/ranked-leads?query=RSV-1";
  const ranked=await (await page.request.get(rankURL+"&limit=3")).json();
  const rankingSection=page.getByRole("heading",{name:"Ranked evidence navigation"}).locator("..");
  const assertRendered=async(result:typeof ranked)=>{
    await expect(rankingSection.locator("p").filter({hasText:/^#[0-9]+ /})).toHaveText(
      result.ranks.map((x:{rank:number;stable_key:string;score:string|null})=>"#"+x.rank+" "+x.stable_key+" score "+(x.score??"unscored")));
    await expect(rankingSection.getByText(result.ranking.model_digest??"Unavailable",{exact:true})).toBeVisible();
  };
  await assertRendered(ranked);
  const complete=await (await page.request.get(rankURL+"&limit=20")).json();
  expect(complete.ranks.length).toBe(multiple?4:1);
  expect(ranked.ranks).toEqual(complete.ranks.slice(0,3));
  expect(ranked.order_digest).toBe(complete.order_digest);
  expect(ranked.truncated).toBe(multiple);
  expect(ranked.remaining_count).toBe(multiple?1:0);
  expect(complete.ranks.some((x:{stable_key:string})=>x.stable_key==="EVIDENCE:NOTE-1")).toBe(true);
  expect(complete.ranks.every((x:{stable_key:string})=>x.stable_key.startsWith("EVIDENCE:NOTE-"))).toBe(true);
  if(multiple){
    expect(new Set(complete.ranks.map((x:{score:string})=>x.score)).size).toBeGreaterThan(1);
    expect(complete.ranks.map((x:{score:string})=>Number(x.score))).toEqual(
      complete.ranks.map((x:{score:string})=>Number(x.score)).sort((a:number,b:number)=>b-a));
  }
  await page.screenshot({path:join(process.env.E2E_OUTPUT??"/tmp/reconcileops-browser-results","ranked-notes.png"),fullPage:true});
  if(process.env.E2E_FALLBACK_CONTROL==="true"){
    // This modifies only a disposable CI checkout, never the frozen Git blob
    // or deployed model. Restore exact bytes in finally.
    const path=resolve("../../artifacts/models/ranker-v1/manifest.json");
    const original=readFileSync(path);
    try{
      writeFileSync(path,'{"schema_version":1,"selected_policy":"LEARNED"}');
      await page.getByRole("button",{name:"Rank notes"}).click();
      await expect(page.getByText("Fallback: MODEL_UNAVAILABLE_OR_INVALID",{exact:true})).toBeVisible();
      const corrupt=await (await page.request.get(caseURL.replace("/cases/","/api/proxy/cases/")+"/ranked-leads?query=RSV-1&limit=3")).json();
      expect(corrupt.ranking.fallback_reason).toBe("MODEL_UNAVAILABLE_OR_INVALID");
      expect(corrupt.ranks.length).toBe(multiple?3:1);
      await assertRendered(corrupt);
      if(multiple)writeFileSync(join(process.env.E2E_OUTPUT??"/tmp/reconcileops-browser-results","ranking-api.json"),JSON.stringify({ranked,complete,corrupt},null,2)+"\n");
      await page.screenshot({path:join(process.env.E2E_OUTPUT??"/tmp/reconcileops-browser-results","ranker-fallback.png"),fullPage:true});
    }finally{writeFileSync(path,original);}
    await page.getByRole("button",{name:"Rank notes"}).click();
    await expect(page.getByText("Fallback: None — frozen policy",{exact:true})).toBeVisible();
  }
  const missing=await page.request.get(caseURL.replace("/cases/","/api/proxy/cases/")+"/evidence/EVENT:OTHER");
  expect(missing.status()).toBe(404);
  await page.getByLabel("Mode").selectOption("AGENT_LIVE");
  await page.getByRole("button",{name:"Start investigation"}).click();
  await expect(page.locator("main p[role=alert].error")).toContainText("LIVE_DISABLED");
  await expect(page.getByRole("button",{name:"Start investigation"})).toBeEnabled();
  await page.getByLabel("Mode").selectOption("FIXTURE");
  await page.getByRole("button",{name:"Start investigation"}).click();
  await expect(page.getByText("FIXTURE · COMPLETED",{exact:true})).toBeVisible({timeout:45000});
  await expect(page.getByText("Verified proposal · PROPOSED",{exact:true})).toBeVisible();
  let terminalPolls=0;
  const watch=(r:{url:()=>string})=>{if(r.url().includes("/api/proxy/investigations/"))terminalPolls++;};
  page.on("request",watch);
  await page.waitForTimeout(1800);
  page.off("request",watch);
  expect(terminalPolls).toBe(0);
  await expect(page.getByRole("button",{name:"Approve",exact:true})).toHaveCount(0);
  const history=await (await page.request.get(caseURL.replace("/cases/","/api/proxy/cases/")+"/history")).json();
  const pid=history.jobs[0].proposal_id;
  const p=await (await page.request.get("/api/proxy/proposals/"+pid)).json();
  const body={expected_proposal_digest:p.proposal_digest,reason:"browser negative control"};
  async function post(path:string,data:unknown,key:string){
    const {csrf}=await (await page.request.get("/api/csrf")).json();
    return page.request.post("/api/proxy/"+path,{data,headers:{origin:frontendOrigin,"x-csrf-token":csrf,"idempotency-key":key}});
  }
  expect((await post("proposals/"+pid+"/approve",body,"analyst-refused")).status()).toBe(403);
  await page.goto("/login");
  await page.getByRole("button",{name:"Log out"}).click();
  await expect(page.getByRole("button",{name:"Sign in"})).toBeVisible();
  await login(fixture.reviewer_email,fixture.reviewer_password,"REVIEWER");
  await page.goto(caseURL);
  await expect(page.getByText("Verified proposal · PROPOSED",{exact:true})).toBeVisible();
  await page.getByLabel("Decision reason").fill("Reviewed typed source and exact arithmetic");
  await page.getByRole("button",{name:"Approve",exact:true}).click();
  await expect(page.getByText("Verified proposal · APPROVED",{exact:true})).toBeVisible();
  const applyResponse=page.waitForResponse(r=>r.url().endsWith("/apply")&&r.request().method()==="POST");
  await page.getByRole("button",{name:"Apply verified correction"}).click();
  const applied=await applyResponse;
  expect(applied.status()).toBe(200);
  const key=applied.request().headers()["idempotency-key"];
  expect(key).toBeTruthy();
  const repeat=await post("proposals/"+pid+"/apply",{expected_proposal_digest:p.proposal_digest},key);
  expect(repeat.status()).toBe(200);
  expect(await repeat.json()).toEqual(await applied.json());
  await expect(page.getByText("MATCHED",{exact:true})).toBeVisible();
  await expect(page.getByText("RESOLVED_BY_ACTION",{exact:true})).toBeVisible();
  await expect(page.locator("main section").first().getByText("₹15,650.00",{exact:true})).toBeVisible();
  await expect(page.getByText("Verified proposal · APPLIED",{exact:true})).toBeVisible();
  await expect(page.getByRole("heading",{name:"Historical counterfactual — correction applied"})).toBeVisible();
  await expect(page.getByText("APPLIED",{exact:true})).toBeVisible();
  await page.screenshot({path:join(process.env.E2E_OUTPUT??"/tmp/reconcileops-browser-results","resolved.png"),fullPage:true});
});


test("stale reviewer view refuses correction after actual source revision change",async({browser})=>{
  const staleDirectory=join(data,"..","stale");
  const stale=JSON.parse(readFileSync(join(staleDirectory,"fixture.json"),"utf8"));
  const analyst=await browser.newContext();
  const reviewer=await browser.newContext();
  try{
    const a=await analyst.newPage(),r=await reviewer.newPage();
    async function login(page:typeof a,email:string,password:string,role:string){
      await page.goto(`${frontendOrigin}/login`);
      await page.getByLabel("Email").fill(email);await page.getByLabel("Password").fill(password);
      await page.getByRole("button",{name:"Sign in"}).click();
      await expect(page.getByText(role,{exact:true})).toBeVisible();
    }
    await login(a,stale.analyst_email,stale.analyst_password,"ANALYST");
    async function post(path:string,body:unknown,multipart=false){
      const {csrf}=await (await a.request.get(`${frontendOrigin}/api/csrf`)).json();
      const headers={origin:frontendOrigin,"x-csrf-token":csrf};
      return a.request.post(`${frontendOrigin}/api/proxy/`+path,multipart?{headers,multipart:body as Record<string,string|{name:string;mimeType:string;buffer:Buffer}>}:{headers,data:body});
    }
    for(const [kind,name] of Object.entries(stale.files) as [string,string][]){
      const response=await post("imports",{source_type:kind,file:{name,mimeType:kind==="COVERAGE"?"application/json":"text/csv",buffer:readFileSync(join(staleDirectory,"sources",name))}},true);
      expect(response.status(),kind).toBe(201);
    }
    expect((await post("reconciliation-runs",{mode:"CURRENT",as_of:"2026-11-24T12:00:00+05:30"})).status()).toBe(201);
    const cases=await (await a.request.get(`${frontendOrigin}/api/proxy/cases`)).json();
    const cid=cases.items[0].case_id;
    const url=`${frontendOrigin}/cases/`+cid;
    await a.goto(url);
    await a.getByRole("button",{name:"Start investigation"}).click();
    await expect(a.getByText("Verified proposal · PROPOSED",{exact:true})).toBeVisible({timeout:45000});
    await login(r,stale.reviewer_email,stale.reviewer_password,"REVIEWER");
    await r.goto(url);
    await expect(r.getByText("Verified proposal · PROPOSED",{exact:true})).toBeVisible();
    await r.getByLabel("Decision reason").fill("Review from previously loaded context");
    const late=await post("imports",{source_type:"EVIDENCE",file:{name:"late-note.csv",mimeType:"text/csv",buffer:readFileSync(join(staleDirectory,"sources","late-note.csv"))}},true);
    expect(late.status()).toBe(201);
    const response=r.waitForResponse(x=>x.url().endsWith("/approve")&&x.request().method()==="POST");
    await r.getByRole("button",{name:"Approve",exact:true}).click();
    expect((await response).status()).toBe(409);
    await expect(r.getByText("Conflict or stale proposal. Refresh before another decision.",{exact:true})).toBeVisible();
    await expect(r.getByRole("button",{name:"Approve",exact:true})).toBeDisabled();
    await r.getByRole("button",{name:"Refresh case"}).click();
    await expect(r.getByText("Verified proposal · STALE",{exact:true})).toBeVisible();
    await expect(r.getByRole("button",{name:"Apply verified correction"})).toHaveCount(0);
  }finally{await analyst.close();await reviewer.close();}
});


test("expired signed session and integrated proxy security refusals",async({browser})=>{
  const base=frontendOrigin;
  const ctx=await browser.newContext({baseURL:base});
  try{
    // Signed by the actual disposable API secret; expired in the past, never
    // emitted in a trace or artifact. Browser cookie itself is not expired.
    await ctx.addCookies([{name:"reconcile_session",value:fixture.expired_token,url:base,httpOnly:true,sameSite:"Lax"}]);
    const page=await ctx.newPage();
    const expired=page.waitForResponse(r=>r.url().endsWith("/api/proxy/auth/me"));
    await page.goto("/login");
    expect((await expired).status()).toBe(401);
    await expect(page.getByText("Session expired or invalid. Sign in again.",{exact:true})).toBeVisible();
    expect((await ctx.cookies()).some(c=>c.name==="reconcile_session")).toBe(false);
    await page.getByLabel("Email").fill(fixture.analyst_email);
    await page.getByLabel("Password").fill(fixture.analyst_password);
    await page.getByRole("button",{name:"Sign in"}).click();
    await expect(page.getByText("ANALYST",{exact:true})).toBeVisible();
    const {csrf}=await (await page.request.get("/api/csrf")).json();
    const path="/api/proxy/reconciliation-runs";
    const body={mode:"CURRENT",as_of:"2026-11-24T12:00:00+05:30"};
    for(const headers of [
      {origin:base},
      {origin:"https://untrusted.invalid","x-csrf-token":csrf},
      {origin:base,"x-csrf-token":csrf+"x"},
    ]) expect((await page.request.post(path,{data:body,headers})).status()).toBe(403);
    const cases=await (await page.request.get("/api/proxy/cases")).json();
    const cid=cases.items[0].case_id;
    expect((await page.request.get("/api/proxy/cases/"+cid+"/evidence/EVENT%3A%2Fetc%2Fpasswd")).status()).toBe(404);
    expect((await page.request.get("/api/proxy/export")).status()).toBe(404);
    expect((await page.request.post("/api/proxy/imports?source_type=EVENTS",{data:{},headers:{origin:base,"x-csrf-token":csrf}})).status()).toBe(404);
    // Another authenticated tenant may not read either case or evidence.
    const stale=JSON.parse(readFileSync(join(data,"..","stale","fixture.json"),"utf8"));
    const other=await browser.newContext({baseURL:base});
    try{
      const otherPage=await other.newPage();
      await otherPage.goto("/login");
      await otherPage.getByLabel("Email").fill(stale.analyst_email);
      await otherPage.getByLabel("Password").fill(stale.analyst_password);
      await otherPage.getByRole("button",{name:"Sign in"}).click();
      await expect(otherPage.getByText("ANALYST",{exact:true})).toBeVisible();
      expect((await otherPage.request.get("/api/proxy/cases/"+cid)).status()).toBe(404);
      expect((await otherPage.request.get("/api/proxy/cases/"+cid+"/evidence/EVENT:EV-1")).status()).toBe(404);
    }finally{await other.close();}
  }finally{await ctx.close();}
});


test("reviewer rejection is terminal for the proposal and leaves original mismatch",async({browser})=>{
  const base=frontendOrigin;
  const folder=join(data,"..","rejected");
  const f=JSON.parse(readFileSync(join(folder,"fixture.json"),"utf8"));
  const analyst=await browser.newContext({baseURL:base});
  const reviewer=await browser.newContext({baseURL:base});
  try{
    const a=await analyst.newPage(),r=await reviewer.newPage();
    async function login(page:typeof a,email:string,password:string,role:string){
      await page.goto("/login");
      await page.getByLabel("Email").fill(email);
      await page.getByLabel("Password").fill(password);
      await page.getByRole("button",{name:"Sign in"}).click();
      await expect(page.getByText(role,{exact:true})).toBeVisible();
    }
    await login(a,f.analyst_email,f.analyst_password,"ANALYST");
    const {csrf}=await (await a.request.get("/api/csrf")).json();
    const headers={origin:base,"x-csrf-token":csrf};
    for(const [kind,name] of Object.entries(f.files) as [string,string][]){
      const upload=await a.request.post("/api/proxy/imports",{headers,multipart:{
        source_type:kind,file:{name,mimeType:kind==="COVERAGE"?"application/json":"text/csv",
          buffer:readFileSync(join(folder,"sources",name))}
      }});
      expect(upload.status(),kind).toBe(201);
    }
    expect((await a.request.post("/api/proxy/reconciliation-runs",{headers,
      data:{mode:"CURRENT",as_of:"2026-11-24T12:00:00+05:30"}})).status()).toBe(201);
    const cases=await (await a.request.get("/api/proxy/cases")).json();
    const cid=cases.items[0].case_id;
    await a.goto("/cases/"+cid);
    await a.getByRole("button",{name:"Start investigation"}).click();
    await expect(a.getByText("Verified proposal · PROPOSED",{exact:true})).toBeVisible({timeout:45000});
    const history=await (await a.request.get("/api/proxy/cases/"+cid+"/history")).json();
    const pid=history.jobs[0].proposal_id;
    const proposal=await (await a.request.get("/api/proxy/proposals/"+pid)).json();
    await login(r,f.reviewer_email,f.reviewer_password,"REVIEWER");
    await r.goto("/cases/"+cid);
    await expect(r.getByText("Verified proposal · PROPOSED",{exact:true})).toBeVisible();
    await r.getByLabel("Decision reason").fill("Reviewer declines this synthetic correction");
    const rejected=r.waitForResponse(x=>x.url().endsWith("/reject")&&x.request().method()==="POST");
    await r.getByRole("button",{name:"Reject",exact:true}).click();
    expect((await rejected).status()).toBe(200);
    await expect(r.getByText("Verified proposal · REJECTED",{exact:true})).toBeVisible();
    await expect(r.getByText("AMOUNT_MISMATCH",{exact:true})).toBeVisible();
    await expect(r.getByRole("button",{name:"Apply verified correction"})).toHaveCount(0);
    const token=await (await r.request.get("/api/csrf")).json();
    const denied=await r.request.post("/api/proxy/proposals/"+pid+"/apply",{
      headers:{origin:base,"x-csrf-token":token.csrf,"idempotency-key":"rejected-apply-control"},
      data:{expected_proposal_digest:proposal.proposal_digest}
    });
    expect(denied.status()).toBe(409);
  }finally{await analyst.close();await reviewer.close();}
});
