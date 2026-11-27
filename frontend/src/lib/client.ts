export type Role="ANALYST"|"REVIEWER";
export interface User {user_id:string;merchant_id:string;email:string;role:Role}
export interface Observation {financial_classification:string;computed_minor:string|null;declared_minor:string|null;actual_minor:string|null;difference_minor:string|null;reasons:string[]}
export interface Case {case_id:string;entity_key:string;workflow_state:string;revision_id:string;as_of:string;observation:Observation;evidence_keys:string[];workflow_version:number;evidence_version:number}
export interface CasePage {items:Case[];next_cursor:string|null}
export interface Batch {batch_id:string;status:string;row_count:number;revision_id:string|null;errors?:{row_number:number;code:string}[];next_cursor?:string|null;filename?:string;content_sha256?:string}
export interface Run {run_id:string;revision_id:string;observation_count:number;output_digest:string}
export class ApiError extends Error{constructor(public status:number,public code:string,public details?:Record<string,unknown>){super(code);}}
export async function api<T>(path:string,body?:unknown,key?:string):Promise<T>{
  const headers=new Headers();
  let payload:BodyInit|undefined;
  if(body!==undefined){
    const res=await fetch("/api/csrf",{cache:"no-store"});
    if(!res.ok)throw new ApiError(res.status,"CSRF_UNAVAILABLE");
    headers.set("x-csrf-token",(await res.json()).csrf);
    if(body instanceof FormData)payload=body;
    else{headers.set("content-type","application/json");payload=JSON.stringify(body);}
  }
  if(key)headers.set("Idempotency-Key",key);
  const res=await fetch("/api/proxy/"+path,{method:body===undefined?"GET":"POST",body:payload,headers,cache:"no-store"});
  const data=await res.json();
  if(!res.ok)throw new ApiError(res.status,data.error?.code??"REQUEST_FAILED",data.error?.details);
  return data as T;
}
