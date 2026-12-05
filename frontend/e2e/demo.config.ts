import {defineConfig} from "@playwright/test";
const frontendOrigin=process.env.FRONTEND_ORIGIN??`http://127.0.0.1:${process.env.FRONTEND_PORT??"3100"}`;
// Capture only the real synthetic correction journey. No trace or auth state export.
export default defineConfig({testDir:".",testMatch:"journey.spec.ts",grep:/actual analyst-to-reviewer correction and refusal controls/,
  workers:1,retries:0,timeout:120000,reporter:"line",
  use:{baseURL:frontendOrigin,browserName:"chromium",headless:true,
    viewport:{width:1440,height:900},trace:"off",video:{mode:"on",size:{width:1440,height:900}},screenshot:"off"},
  outputDir:"/tmp/reconcileops-demo-private-capture"});
