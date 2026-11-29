import {defineConfig} from "@playwright/test";
export default defineConfig({testDir:".",testMatch:"t33.spec.ts",workers:1,retries:0,timeout:150000,
  reporter:"line",use:{baseURL:"http://127.0.0.1:3000",browserName:"chromium",headless:true,
  trace:"off",video:"off",screenshot:"off"},outputDir:"/tmp/reconcileops-t33-results"});
