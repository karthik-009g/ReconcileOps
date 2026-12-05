import { createHmac, timingSafeEqual } from "node:crypto";
const UUID=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const KEY=/^(PAYOUT|EVENT|BANK|EVIDENCE):[A-Za-z0-9_.:-]{1,128}$/;
export function route(method:string,parts:string[],search:URLSearchParams):string|null{
  if(parts.some(p=>p.length>140||/[\/\\%?#\u0000-\u001f]/.test(p)||p==="."||p===".."))return null;
  const [a,b,c,d]=parts;
  const id=!!b&&UUID.test(b);
  const n=parts.length;
  let allowed=false;
  if(method==="GET"){
    allowed=(n===2&&a==="auth"&&b==="me")||
      (n===1&&a==="cases")||
      (n===2&&id&&["cases","imports","reconciliation-runs","investigations","proposals"].includes(a))||
      (n===3&&a==="cases"&&id&&["history","ranked-leads"].includes(c))||
      (n===4&&a==="cases"&&id&&c==="evidence"&&KEY.test(d));
  }else if(method==="POST"){
    allowed=(n===2&&a==="auth"&&["login","logout"].includes(b))||
      (n===1&&["imports","reconciliation-runs"].includes(a))||
      (n===3&&id&&((a==="cases"&&c==="investigations")||(a==="proposals"&&["approve","reject","apply"].includes(c))));
  }
  if(!allowed)return null;
  for(const [k,v] of search){
    if(method!=="GET"||!["cursor","limit","financial","workflow","query"].includes(k)||search.getAll(k).length!==1)return null;
    if(k==="query"&&(!(a==="cases"&&n===3&&c==="ranked-leads")||v.length<1||v.length>128||/[\u0000-\u001f]/.test(v)))return null;
    if(["financial","workflow"].includes(k)&&(!(a==="cases"&&n===1)||! /^[A-Z_]{1,40}$/.test(v)))return null;
    if(k==="limit"&&(!/^[1-9][0-9]{0,2}$/.test(v)||Number(v)>100))return null;
    if(k==="cursor"&&(!/^[A-Za-z0-9_-]{1,4096}$/.test(v)))return null;
    if(!(a==="cases"&&n===1)&&!(n===2&&["imports","reconciliation-runs"].includes(a))&&!(a==="cases"&&n===3&&c==="ranked-leads"&&["query","limit"].includes(k)))return null;
  }
  return "/api/v1/"+parts.map(encodeURIComponent).join("/")+(search.size?"?"+search.toString():"");
}
export function parseLoopbackPort(raw?:string):string|null{
  if(raw===undefined)return "3100";
  if(!/^[1-9][0-9]{0,4}$/.test(raw))return null;
  const num=Number(raw);
  return num>=1&&num<=65535?raw:null;
}
export function resolveFrontendOrigin(envOrigin?:string,envPort?:string):string|null{
  let expectedPort:string|null=null;
  if(envPort!==undefined){
    expectedPort=parseLoopbackPort(envPort);
    if(!expectedPort)return null;
  }
  if(envOrigin===undefined){
    return `http://127.0.0.1:${expectedPort??"3100"}`;
  }
  if(!envOrigin||/\s/.test(envOrigin)||envOrigin.includes("*"))return null;
  let parsed:URL;
  try{parsed=new URL(envOrigin);}catch{return null;}
  if(parsed.origin!==envOrigin||parsed.username||parsed.password)return null;
  if(parsed.protocol==="https:")return envOrigin;
  if(parsed.protocol!=="http:")return null;
  if(parsed.hostname!=="127.0.0.1"&&parsed.hostname!=="localhost")return null;
  const parsedPort=parseLoopbackPort(parsed.port);
  if(!parsedPort)return null;
  if(expectedPort!==null&&parsedPort!==expectedPort)return null;
  return envOrigin;
}
export function originAllowed(origin:string|null,expected:string){
  if(!origin||!expected||origin.includes("*")||expected.includes("*"))return false;
  return origin===expected;
}
export function csrfDigest(secret:string,session:string,nonce:string){
  return createHmac("sha256",secret).update(session+"\u0000"+nonce).digest("hex");
}
export function csrfValid(secret:string,session:string,token:string|null){
  if(!token||!/^[0-9a-f]{64}\.[0-9a-f]{64}$/.test(token))return false;
  const [nonce,digest]=token.split(".");
  return timingSafeEqual(Buffer.from(digest,"hex"),Buffer.from(csrfDigest(secret,session,nonce),"hex"));
}
