/** Canonical signed int64 paise. Never convert money through Number. */
export function money(value: string | null): string {
  if (value === null) return "—";
  if (!/^(0|-?[1-9][0-9]*)$/.test(value)) throw new Error("Invalid money");
  const n=BigInt(value);
  if (n < -(2n**63n) || n > 2n**63n-1n) throw new Error("Out of range");
  const a=n<0n?-n:n;
  return (n<0n?"−":"")+"₹"+(a/100n).toLocaleString("en-IN")+"."+(a%100n).toString().padStart(2,"0");
}
