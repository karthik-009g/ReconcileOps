import {defineConfig} from "@playwright/test";
export default defineConfig({testDir:".",testMatch:"journey.spec.ts",workers:1,retries:0,timeout:120000,
  reporter:"line",use:{baseURL:"http://127.0.0.1:3000",browserName:"chromium",headless:true,
    trace:"off",video:"off",screenshot:"off"},outputDir:process.env.E2E_OUTPUT??"/tmp/reconcileops-browser-results"});
