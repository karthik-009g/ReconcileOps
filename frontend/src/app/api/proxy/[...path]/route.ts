import { NextRequest, NextResponse } from "next/server";
import { csrfValid, originAllowed, route } from "@/lib/proxy-policy";
export const runtime="nodejs";
const cookie="reconcile_session";
const error=(status:number,code:string)=>NextResponse.json({error:{code}},{status,headers:{"Cache-Control":"no-store"}});
async function handle(req:NextRequest,context:{params:Promise<{path:string[]}>}){
  const {path}=await context.params;
  const target=route(req.method,path,req.nextUrl.searchParams);
  if(!target)return error(404,"NOT_FOUND");
  const origin=process.env.FRONTEND_ORIGIN??"http://localhost:3000";
  const secret=process.env.CSRF_SECRET;
  const backend=process.env.BACKEND_INTERNAL_URL;
  if(!secret||secret.length<32||!backend)return error(503,"PROXY_UNAVAILABLE");
  const session=req.cookies.get(cookie)?.value??"";
  const login=target==="/api/v1/auth/login";
  const logout=target==="/api/v1/auth/logout";
  const secure=origin.startsWith("https://");
  if(!secure&&!["http://localhost:3000","http://127.0.0.1:3000"].includes(origin))return error(503,"UNSAFE_ORIGIN");
  if(req.method==="POST"&&(!originAllowed(req.headers.get("origin"),origin)||
      !csrfValid(secret,session,req.headers.get("x-csrf-token"))))return error(403,"CSRF_REJECTED");
  if(logout){
    const res=NextResponse.json({ok:true},{headers:{"Cache-Control":"no-store"}});
    res.cookies.set(cookie,"",{httpOnly:true,sameSite:"lax",secure,path:"/",maxAge:0});
    return res;
  }
  if(!login&&!session)return error(401,"UNAUTHENTICATED");
  const headers=new Headers({Accept:"application/json"});
  if(!login)headers.set("Authorization","Bearer "+session);
  let body:Uint8Array|undefined;
  if(req.method==="POST"){
    const max=target==="/api/v1/imports"?5*1024*1024+65536:65536;
    const type=req.headers.get("content-type")??"";
    if(target==="/api/v1/imports"?!type.startsWith("multipart/form-data;"):!type.startsWith("application/json"))
      return error(415,"UNSUPPORTED_CONTENT_TYPE");
    headers.set("content-type",type);
    const key=req.headers.get("idempotency-key");
    if(key){if(!/^[!-~]{1,128}$/.test(key))return error(422,"INVALID_IDEMPOTENCY_KEY");headers.set("idempotency-key",key);}
    const reader=req.body?.getReader();
    if(!reader)return error(422,"MISSING_BODY");
    const chunks:Uint8Array[]=[];let size=0;
    try{
      while(true){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;
        if(size>max){await reader.cancel();return error(413,"UPLOAD_TOO_LARGE");}chunks.push(value);}
    }catch{return error(400,"INVALID_BODY");}
    body=new Uint8Array(size);let offset=0;for(const chunk of chunks){body.set(chunk,offset);offset+=chunk.byteLength;}
  }
  try{
    const base=new URL(backend);
    if(!["http:","https:"].includes(base.protocol)||base.username||base.password||base.pathname!=="/"||base.search||base.hash)return error(503,"PROXY_UNAVAILABLE");
    const upstream=await fetch(new URL(target,base),{method:req.method,headers,
      body:body as BodyInit|undefined,redirect:"error",cache:"no-store",signal:AbortSignal.timeout(30000)});
    const data=await upstream.json();
    if(login&&upstream.ok){
      if(typeof data.access_token!=="string"||data.access_token.length>4096||!Number.isInteger(data.expires_in)||data.expires_in<1||data.expires_in>900)
        return error(502,"INVALID_AUTH_RESPONSE");
      const res=NextResponse.json({ok:true},{headers:{"Cache-Control":"no-store"}});
      res.cookies.set(cookie,data.access_token,{httpOnly:true,sameSite:"lax",secure,path:"/",maxAge:data.expires_in});
      return res;
    }
    // Login failures are sanitized rather than forwarding arbitrary upstream data.
    if(login)return error(upstream.status,"LOGIN_FAILED");
    const res=NextResponse.json(upstream.status===401?{error:{code:"SESSION_EXPIRED_OR_INVALID"}}:data,{status:upstream.status,headers:{"Cache-Control":"no-store"}});
    if(upstream.status===401)res.cookies.set(cookie,"",{httpOnly:true,sameSite:"lax",secure,path:"/",maxAge:0});
    return res;
  }catch{return error(503,"BACKEND_UNAVAILABLE");}
}
export const GET=handle;
export const POST=handle;
