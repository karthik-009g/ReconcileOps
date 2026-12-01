import {test,expect} from "@playwright/test";
import {readFileSync,writeFileSync} from "node:fs";
import {dirname,join,resolve} from "node:path";
import type {CasePage,Case} from "../src/lib/client";

const frontendOrigin=process.env.FRONTEND_ORIGIN??`http://127.0.0.1:${process.env.FRONTEND_PORT??"3100"}`;
const fixturePath=resolve(process.env.E2E_FIXTURE!);
const fixture=JSON.parse(readFileSync(fixturePath,"utf8"));
const data=join(dirname(fixturePath),"sources");

test("T33 real case pages, filters and queued investigation transport recovery",async({page})=>{
  await page.goto("/login");
  await page.getByLabel("Email").fill(fixture.analyst_email);
  await page.getByLabel("Password").fill(fixture.analyst_password);
  await page.getByRole("button",{name:"Sign in"}).click();
  await expect(page.getByText("ANALYST",{exact:true})).toBeVisible();
  async function post(path:string,body:Record<string,unknown>,multipart=false){
    const {csrf}=await (await page.request.get("/api/csrf")).json();
    const headers={origin:frontendOrigin,"x-csrf-token":csrf};
    return page.request.post("/api/proxy/"+path,multipart?{
      headers,multipart:body as Record<string,string|{name:string;mimeType:string;buffer:Buffer}>
    }:{headers,data:body});
  }
  for(const [kind,name] of Object.entries(fixture.files) as [string,string][]){
    const response=await post("imports",{source_type:kind,file:{name,mimeType:kind==="COVERAGE"?"application/json":"text/csv",buffer:readFileSync(join(data,name))}},true);
    expect(response.status(),kind).toBe(201);
  }
  // Synthetic missing-bank payouts arrive Nov 20; the inclusive five-day grace ends Nov 25.
  // Nov 26 is after the grace period and within the declared coverage window.
  expect((await post("reconciliation-runs",{mode:"CURRENT",as_of:"2026-11-26T12:00:00+05:30"})).status()).toBe(201);
  const allResponse=await page.request.get("/api/proxy/cases?limit=100");
  expect(allResponse.status()).toBe(200);
  const all:CasePage=await allResponse.json();
  expect(all.items).toHaveLength(31);
  expect(all.next_cursor).toBeNull();
  const main=all.items.find(c=>c.entity_key==="PO-1001")!;
  expect(main.observation.financial_classification).toBe("AMOUNT_MISMATCH");
  const missing=all.items.filter(c=>c.observation.financial_classification==="MISSING_BANK_ENTRY");
  expect(missing,JSON.stringify(all.items.map(c=>({key:c.entity_key,classification:c.observation.financial_classification,reasons:c.observation.reasons})))).toHaveLength(30);
  const rows=page.locator("tbody tr");
  const assertRows=async(expected:Case[])=>{
    await expect(rows).toHaveCount(expected.length);
    await expect(rows.locator("td:first-child")).toHaveText(expected.map(c=>c.entity_key));
    await expect(rows.locator("td:nth-child(2)")).toHaveText(expected.map(c=>c.observation.financial_classification));
    await expect(rows.locator("td:nth-child(3)")).toHaveText(expected.map(c=>c.workflow_state));
  };
  await page.goto("/cases");
  await assertRows(all.items.slice(0,25));
  const next=page.getByRole("button",{name:"Next page"});
  await expect(next).toBeEnabled();
  await next.click();
  await assertRows(all.items.slice(25));
  await expect(next).toBeDisabled();
  await page.getByLabel("Financial state").selectOption("MISSING_BANK_ENTRY");
  await assertRows(missing.slice(0,25));
  await next.click();
  await assertRows(missing.slice(25));
  await expect(next).toBeDisabled();
  await page.getByLabel("Financial state").selectOption("AMOUNT_MISMATCH");
  await assertRows([main]);
  await page.getByLabel("Workflow state").selectOption("APPROVED");
  await expect(page.getByText("No matching cases.",{exact:true})).toBeVisible();
  await expect(rows).toHaveCount(0);
  await page.getByLabel("Workflow state").selectOption("OPEN");
  await assertRows([main]);
  await page.getByRole("link",{name:"PO-1001",exact:true}).click();
  await expect(page.getByRole("heading",{name:"Case PO-1001",exact:true})).toBeVisible();
  await expect(page.getByText("−₹50.00",{exact:true})).toBeVisible();
  await expect(page.locator("dd").filter({hasText:/^COMPLETE$/})).toHaveCount(4);
  await page.getByRole("button",{name:"EVIDENCE:NOTE-1",exact:true}).click();
  await expect(page.getByText("UNTRUSTED_NOTE",{exact:true})).toBeVisible();
  await expect(page.getByText("<img src=x onerror=alert(1)>",{exact:false})).toBeVisible();
  expect(await page.locator('img[src="x"]').count()).toBe(0);
  expect((await page.request.get("/api/proxy/cases/"+main.case_id+"/evidence/EVENT:OTHER")).status()).toBe(404);

  // Worker is deliberately held until recovery; initial QUEUED status is real.
  // Only subsequent GET transport failures are simulated at the browser boundary.
  const jobPattern=/\/api\/proxy\/investigations\/[0-9a-f-]{36}$/;
  let reads=0,failures=0;
  await page.route(jobPattern,async route=>{
    reads++;
    if(reads===1){await route.continue();return;}
    failures++;
    await route.fulfill({status:503,contentType:"application/json",body:JSON.stringify({error:{code:"T33_TEST_TRANSPORT_FAILURE"}})});
  });
  await page.getByLabel("Mode").selectOption("FIXTURE");
  await page.getByRole("button",{name:"Start investigation"}).click();
  await expect(page.getByText("FIXTURE · QUEUED",{exact:true})).toBeVisible();
  await expect(page.getByText("Polling paused after repeated errors. Refresh to resume.",{exact:true})).toBeVisible({timeout:30000});
  expect(failures).toBe(3);
  await expect(page.getByRole("alert").filter({hasText:"T33_TEST_TRANSPORT_FAILURE"})).toBeVisible();
  const pausedReads=reads;
  await page.waitForTimeout(2200);
  expect(reads).toBe(pausedReads);
  await page.unroute(jobPattern);
  await page.getByRole("button",{name:"Refresh case"}).click();
  await expect(page.getByText("Polling paused after repeated errors. Refresh to resume.",{exact:true})).toHaveCount(0);
  writeFileSync(process.env.T33_WORKER_GATE!,"start\n");
  await expect(page.getByText("FIXTURE · COMPLETED",{exact:true})).toBeVisible({timeout:45000});
  await expect(page.getByText("Verified proposal · PROPOSED",{exact:true})).toBeVisible();
  await expect(page.getByText("Independent predicate results",{exact:true})).toBeVisible();
  let terminalReads=0;
  const watch=(r:{url:()=>string})=>{if(jobPattern.test(r.url()))terminalReads++;};
  page.on("request",watch);
  await page.waitForTimeout(2200);
  page.off("request",watch);
  expect(terminalReads).toBe(0);
  await page.goto("/cases");
  await page.getByLabel("Workflow state").selectOption("AWAITING_REVIEW");
  await expect(rows).toHaveCount(1);
  await expect(rows.locator("td:first-child")).toHaveText(["PO-1001"]);
  await expect(rows.locator("td:nth-child(3)")).toHaveText(["AWAITING_REVIEW"]);
  console.log("T33 actual pagination 25+6; filtered 25+5; combined filters, empty state, three injected GET failures, paused polling, real worker recovery and terminal polling stop PASS");
});
