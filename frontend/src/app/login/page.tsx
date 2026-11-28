"use client";
import { useEffect,useState } from "react";
import { api,ApiError,type User } from "@/lib/client";
export default function Login(){
  const [user,setUser]=useState<User|null>(null);
  const [email,setEmail]=useState("");const [password,setPassword]=useState("");
  const [error,setError]=useState("");const [busy,setBusy]=useState(false);
  useEffect(()=>{api<User>("auth/me").then(setUser).catch(e=>{setUser(null);if(e instanceof ApiError&&e.code==="SESSION_EXPIRED_OR_INVALID")setError("Session expired or invalid. Sign in again.");});},[]);
  async function login(e:React.FormEvent){e.preventDefault();setBusy(true);setError("");
    try{await api("auth/login",{email,password});setPassword("");setUser(await api<User>("auth/me"));}
    catch(e){setError(String(e));}finally{setBusy(false);}}
  async function logout(){try{await api("auth/logout",{});setUser(null);setError("");}catch(e){setError(String(e));}}
  return <><h1>Session</h1><section>{user?<><p>{user.email} · <strong>{user.role}</strong></p><button onClick={logout}>Log out</button></>:<form onSubmit={login}><label htmlFor="email">Email</label><input id="email" type="email" value={email} onChange={e=>setEmail(e.target.value)} required/><label htmlFor="password">Password</label><input id="password" type="password" value={password} onChange={e=>setPassword(e.target.value)} required/><div><button disabled={busy}>Sign in</button></div></form>}{error&&<p role="alert" className="error">{error}</p>}</section></>;
}
