import {defineConfig} from "@playwright/test";
const frontendOrigin=process.env.FRONTEND_ORIGIN??`http://127.0.0.1:${process.env.FRONTEND_PORT??"3100"}`;
export default defineConfig({testDir:".",testMatch:"t33.spec.ts",workers:1,retries:0,timeout:150000,
  reporter:"line",use:{baseURL:frontendOrigin,browserName:"chromium",headless:true,
  trace:"off",video:"off",screenshot:"off"},outputDir:"/tmp/reconcileops-t33-results"});
