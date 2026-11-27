import {test,expect} from "@playwright/test";
import {readFileSync} from "node:fs";
import {join} from "node:path";
const fixture=JSON.parse(readFileSync(process.env.E2E_FIXTURE!,"utf8"));
const data=fixture.directory;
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
  await expect(page.getByRole("alert")).toBeVisible();
  for(const [kind,name] of Object.entries(fixture.files) as [string,string][]){
    await page.getByLabel("Source type").selectOption(kind);
    await page.getByLabel("Source file").setInputFiles(join(data,name));
    const response=page.waitForResponse(r=>r.url().endsWith("/api/proxy/imports")&&r.request().method()==="POST");
    await upload.click();
    expect((await response).status()).toBe(201);
    await expect(page.getByText('"filename": "'+name+'"',{exact:false})).toBeVisible();
    await expect(page.getByText('"status": "SUCCEEDED"',{exact:false})).toBeVisible();
  }
  await page.getByRole("button",{name:"Run CURRENT"}).click();
  await expect(page.getByText('"observation_count"',{exact:false})).toBeVisible();
  await page.goto("/cases");
  await page.getByRole("link",{name:"PO-1001",exact:true}).click();
  const caseURL=page.url();
  await expect(page.getByText("AMOUNT_MISMATCH",{exact:true})).toBeVisible();
  await expect(page.getByText("−₹50.00",{exact:true})).toBeVisible();
  await page.getByRole("button",{name:"EVIDENCE:MAP-1",exact:true}).click();
  await expect(page.getByText("TYPED_PROVIDER_MAP",{exact:true})).toBeVisible();
  await page.getByRole("button",{name:"EVIDENCE:NOTE-1",exact:true}).click();
  await expect(page.getByText("UNTRUSTED_NOTE",{exact:true})).toBeVisible();
  await expect(page.getByText("<img src=x onerror=alert(1)>",{exact:false})).toBeVisible();
  expect(await page.locator('img[src="x"]').count()).toBe(0);
  const missing=await page.request.get(caseURL.replace("/cases/","/api/proxy/cases/")+"/evidence/EVENT:OTHER");
  expect(missing.status()).toBe(404);
  await page.getByLabel("Mode").selectOption("AGENT_LIVE");
  await page.getByRole("button",{name:"Start investigation"}).click();
  await expect(page.getByRole("alert")).toContainText("LIVE_DISABLED");
  await page.getByLabel("Mode").selectOption("FIXTURE");
  await page.getByRole("button",{name:"Start investigation"}).click();
  await expect(page.getByText("FIXTURE · COMPLETED",{exact:true})).toBeVisible({timeout:45000});
  await expect(page.getByText("Verified proposal · PROPOSED",{exact:true})).toBeVisible();
  await expect(page.getByRole("button",{name:"Approve",exact:true})).toHaveCount(0);
  const history=await (await page.request.get(caseURL.replace("/cases/","/api/proxy/cases/")+"/history")).json();
  const pid=history.jobs[0].proposal_id;
  const p=await (await page.request.get("/api/proxy/proposals/"+pid)).json();
  const body={expected_proposal_digest:p.proposal_digest,reason:"browser negative control"};
  async function post(path:string,data:unknown,key:string){
    const {csrf}=await (await page.request.get("/api/csrf")).json();
    return page.request.post("/api/proxy/"+path,{data,headers:{origin:"http://127.0.0.1:3000","x-csrf-token":csrf,"idempotency-key":key}});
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
  await expect(page.getByText("₹15,650.00",{exact:true})).toBeVisible();
  await expect(page.getByText("APPLIED",{exact:true})).toBeVisible();
  await page.screenshot({path:"/tmp/reconcileops-browser-results/resolved.png",fullPage:true});
});
