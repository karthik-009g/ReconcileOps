"""Bounded tracked-file/build scan; redacted finding paths only.

Not a replacement for independent secret review. Synthetic fixture values
and explicitly documented placeholders are not treated as actual credentials.
"""
import argparse
import re
import subprocess
from pathlib import Path

PATTERNS={
    "provider_token":re.compile(rb"(?<![A-Za-z0-9])gsk_[A-Za-z0-9]{32,}"),
    "gemini_token":re.compile(rb"(?<![A-Za-z0-9])AIza[0-9A-Za-z_-]{35}"),
    "github_token":re.compile(rb"(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})"),
    "private_key":re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
    "openai_token":re.compile(rb"(?<![A-Za-z0-9])sk-(?:proj-)?[A-Za-z0-9_-]{32,}"),
    "aws_access_key":re.compile(rb"(?<![A-Z0-9])(?:AKIA|ASIA)[A-Z0-9]{16}(?![A-Z0-9])"),
}
MAX=30*1024*1024


def findings(raw):
    return sorted(name for name,pattern in PATTERNS.items() if pattern.search(raw))


def display_path(path,root):
    return str(path.relative_to(root)) if path.is_relative_to(root) else str(path)


def scan(root,build):
    result=subprocess.run(["git","-C",str(root),"ls-files","-z"],capture_output=True,check=True)
    tracked=[root/Path(name.decode()) for name in result.stdout.split(b"\0") if name]
    paths=tracked+([p for p in build.rglob("*") if p.is_file() and p.suffix in {".js",".json",".html",".map",".css"}] if build else [])
    failures=[]
    scanned=0
    for path in paths:
        shown=display_path(path,root)
        if path.is_symlink() or not path.is_file():
            failures.append((shown,"UNREADABLE_OR_LINK"))
            continue
        if path.name.startswith(".env") and path.name!=".env.example":
            failures.append((shown,"TRACKED_ENV"))
        if path.stat().st_size>MAX:
            failures.append((shown,"OVERSIZE_UNSCANNED"))
            continue
        raw=path.read_bytes()
        scanned+=1
        for kind in findings(raw):
            # Scanner source contains its own pattern syntax, not concrete keys.
            failures.append((shown,kind))
    for path,kind in failures:
        print("SECRET_SCAN_REFUSED",kind,path)
    print("Secret scan files:",scanned,"findings:",len(failures))
    return not failures


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build",type=Path)
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    # Split prefix so negative-control text is not itself a tracked secret.
    canary=b"g"+"sk_".encode()+b"A"*40
    gemini_canary=b"AI"+b"za"+b"0"*35
    assert findings(canary)==["provider_token"]
    assert findings(gemini_canary)==["gemini_token"]
    assert findings(b"GROQ_API_KEY=replace-with-placeholder")==[]
    assert findings(b"GEMINI_API_KEY=")==[]
    if args.build is not None and not args.build.is_dir():
        raise SystemExit("requested build is absent")
    raise SystemExit(0 if scan(root,args.build.resolve() if args.build else None) else 1)
