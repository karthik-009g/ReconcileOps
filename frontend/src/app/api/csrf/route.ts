import { randomBytes } from "node:crypto";
import { NextRequest, NextResponse } from "next/server";
import { csrfDigest } from "@/lib/proxy-policy";
export const runtime="nodejs";
export async function GET(req:NextRequest){
  const secret=process.env.CSRF_SECRET;
  if(!secret||secret.length<32)return NextResponse.json({error:{code:"PROXY_UNAVAILABLE"}},{status:503});
  const nonce=randomBytes(32).toString("hex");
  const session=req.cookies.get("reconcile_session")?.value??"";
  const token=nonce+"."+csrfDigest(secret,session,nonce);
  return NextResponse.json({csrf:token},{headers:{"Cache-Control":"no-store"}});
}
