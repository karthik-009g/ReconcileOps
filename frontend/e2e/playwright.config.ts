import {defineConfig} from "@playwright/test";
const frontendOrigin=process.env.FRONTEND_ORIGIN??`http://127.0.0.1:${process.env.FRONTEND_PORT??"3100"}`;
export default defineConfig({testDir:".",testMatch:"journey.spec.ts",workers:1,retries:0,timeout:120000,
  reporter:"line",use:{baseURL:frontendOrigin,browserName:"chromium",headless:true,
    trace:"off",video:"off",screenshot:"off"},outputDir:process.env.E2E_OUTPUT??"/tmp/reconcileops-browser-results"});
