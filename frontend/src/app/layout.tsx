import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";
export const metadata:Metadata={title:"ReconcileOps",description:"Synthetic financial reconciliation workbench"};
export default function Layout({children}:{children:React.ReactNode}){
  return <html lang="en"><body><header><strong>ReconcileOps</strong><Link href="/login">Session</Link><Link href="/imports">Imports</Link><Link href="/cases">Cases</Link><span className="muted" style={{color:"#b8c9df"}}>Synthetic demo · offline</span></header><main>{children}</main></body></html>;
}
