"""Read-only, bounded history scan. Never print credential bytes or matching lines."""
import collections
import io
import json
import re
import subprocess
import zipfile

MAX = 30 * 1024 * 1024
RULES = {
    "groq": rb"(?<![A-Za-z0-9])gsk_[A-Za-z0-9]{32,}",
    "github": rb"(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})",
    "openai": rb"(?<![A-Za-z0-9])sk-(?:proj-)?[A-Za-z0-9_-]{32,}",
    "private_key": rb"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----",
    "aws": rb"(?<![A-Z0-9])(?:AKIA|ASIA)[A-Z0-9]{16}(?![A-Z0-9])",
    "google": rb"AIza[A-Za-z0-9_-]{35}",
    "stripe": rb"(?:sk_live_|rk_live_)[A-Za-z0-9]{16,}",
    "slack": rb"xox[baprs]-[A-Za-z0-9-]{15,}",
    "jwt_candidate": rb"eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{16,}",
    "db_uri_review": rb"(?:postgres(?:ql)?(?:\+[A-Za-z0-9_]+)?|mysql(?:\+[A-Za-z0-9_]+)?|mongodb(?:\+srv)?|redis(?:s)?)://[^\s\"'<>/@:]+:[^\s\"'<>/@]+@[^/\s\"'<>]+",
    "literal_secret_review": rb"(?im)^\s*(?:export\s+)?(?:[A-Z0-9_]*(?:PASSWORD|API_KEY|TOKEN|SECRET))\s*[:=]\s*['\"]?[A-Za-z0-9_!@#$%^&*+=.-]{12,}",
}
RX = {k: re.compile(v) for k, v in RULES.items()}

def matches(data):
    return sorted(k for k, v in RX.items() if v.search(data))

def selftest():
    assert "groq" in matches(b"g" + b"sk_" + b"Z"*40)
    assert "db_uri_review" in matches(b"postgresql://" + b"example:synthetic-password@" + b"example.invalid/db")
    assert "literal_secret_review" in matches(b"API_" + b"KEY=" + b"Z"*24)
    assert not matches(b"ordinary source code")
    assert "private_key" in matches(b"-----BEGIN " + b"PRIVATE KEY-----")

def main():
    selftest()
    refs = subprocess.check_output(["git", "for-each-ref", "--format=%(refname) %(objectname)", "refs/remotes/origin", "refs/tags"], text=True).splitlines()
    ids = subprocess.check_output(["git", "rev-list", "--objects", "--no-object-names", "--all"], text=True).splitlines()
    counts = collections.Counter()
    hits = []
    gaps = []
    proc = subprocess.Popen(["git", "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    assert proc.stdin and proc.stdout
    for oid in sorted(set(ids)):
        proc.stdin.write((oid+"\n").encode())
        proc.stdin.flush()
        fields = proc.stdout.readline().split()
        if len(fields) != 3:
            raise RuntimeError("Git object unreadable")
        actual, kind, size = fields[0].decode(), fields[1].decode(), int(fields[2])
        if actual != oid:
            raise RuntimeError("Object mismatch")
        counts[kind] += 1
        if size > MAX:
            remaining = size
            while remaining:
                chunk = proc.stdout.read(min(remaining, 1024*1024))
                if not chunk:
                    raise RuntimeError("Incomplete large object")
                remaining -= len(chunk)
            gaps.append({"object":oid,"reason":"oversize"})
            assert proc.stdout.read(1) == b"\n"
            continue
        data = proc.stdout.read(size)
        if len(data) != size or proc.stdout.read(1) != b"\n":
            raise RuntimeError("Incomplete Git object")
        if kind not in ("blob","commit","tag"):
            continue
        found = set(matches(data))
        if kind == "blob" and data.startswith(b"PK\x03\x04"):
            try:
                with zipfile.ZipFile(io.BytesIO(data)) as archive:
                    members = archive.infolist()
                    if len(members) > 1000 or sum(m.file_size for m in members) > MAX:
                        gaps.append({"object":oid,"reason":"archive bound"})
                    else:
                        for member in members:
                            if member.is_dir():
                                continue
                            payload = archive.read(member)
                            found.update(matches(payload))
                            if payload.startswith(b"PK\x03\x04"):
                                gaps.append({"object":oid,"reason":"nested zip"})
                        counts["zip_archives"] += 1
            except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError):
                gaps.append({"object":oid,"reason":"archive unreadable"})
        if found:
            hits.append({"object":oid,"kind":kind,"rules":sorted(found)})
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("Git object reader failed")
    report = {"scope":"Objects reachable from fetched branches and tags; not deleted refs, forks, external copies, logs or all possible encodings.",
              "refs":refs,"object_counts":dict(counts),"unique_objects":len(set(ids)),
              "rule_counts":dict(collections.Counter(rule for hit in hits for rule in hit["rules"])),
              "findings":hits,"coverage_gaps":gaps,"self_test":"PASS",
              "interpretation":"Pattern hits require private triage; review rules include synthetic and placeholder values. No raw matches or secret values."}
    with open("/tmp/phase3-history-report.json","w",encoding="utf-8") as out:
        json.dump(report,out,indent=2)
    print(json.dumps({k:v for k,v in report.items() if k not in ("findings","refs","coverage_gaps")},sort_keys=True))
    print("Finding objects:",len(hits),"Coverage gaps:",len(gaps))
    # Execution success is not a clean-security verdict.
if __name__ == "__main__":
    main()
