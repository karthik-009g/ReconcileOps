"""CP92: conservative source-context triage; aggregate-only public report."""
import collections
import json
import re
import subprocess
from phase3_history_audit import RX

def git(*args):
    return subprocess.check_output(["git",*args])

def main():
    # The original CP91 report includes exactly these 55 historical blobs.
    ids = """01756c2799516f457d2529c4a467353f03193dc5 03554d212a7155351c9fb5d2cefb8fb5f4492de3 09b1bc44f8efd5f5816575b044cab92e62d42a09 128e047b9fc3b5b261d17fcff4511e3248e57e44 137f0f6e98477155c7c409c6aba3a3362d62949a 14350fbb3842649c7e3184806032ad54837e8965 239e85d6b36ee58ceb3187c33f18b1efdc08742f 23f8be9e3a972e41a3076bea1cad0c697c38f9be 2acdc46ebf35a5d9cf62d58fee7326e8c32b6636 2c4d96256322b74eedba49f2739c078e686cd9b9 32ce5492909e52dcfaae268db871e44c6b61a730 3455405dccbc45acbb86129339212b5e23a54133 3793c2f462f7b66dfa32e692456a85f8a1be8073 3a171fd62df8b7504562f5af1efe560d32f00436 3aede62a66f8b61c0de51b3582896b0c99e0c477 466f2831963e52eae4d517caa442436baf32b1a1 4848523285dbb5524a56270aec4e194d43247dc4 4ba6ec2b81f8650ac96f940c9aa0a49eac0589c7 4bd526e110e130b0f4c52bedc8c500cf863f0c8e 5f0eedf1ed13683ff625b956494ea7e03c0613e2 63cd66f9ea58f961827fdb5a2d47b19df1139c78 63e26ebbe48d493504b07d952e1018710f44d13e 68591faa69714857f71e04d7c341e73dd1f53bc8 74e83217e797ffd79a78448e7cd7d5c67d2ca196 760377e54dad259893b70207405befdaaaada1d7 7db0048d6b27b9a8dbd482f078123ebef4b62f8e 83d3bcc8533d984b2fa01ed5b71abf4423bfc6b6 8616d7ee367269e3a372d50c26c593aa2e8e5022 8fb7a80af119f9e7ecc7509885f5e5774896adfe 91cf1846380815b3613ba80bc5d1d075b459da8d 94a6f679043bf8a078d58ba192864440aec5e7d7 96a447b28bba5cb3f46fea78bd81b9a192174294 97a01332b2fca915514bb20d128d4e0885bad308 98272433f8c682a0412dcd8da40b3ceb1fb8444f a817e794b13155ec36f437a8495f7887ff9b3c7c af437aafa107d630bafc1d59bb7c0e0b147510e9 b10528fdf116a55ff7306c16c2daf921f267bce4 b3eb3dbe789ecd6cf0e77dd4a2666c5dcde0f781 b9850c9c766bb17e7278b2ced0f3c421bf4b935d c126fa33ad7376ed3327784b364efeeb1b927ebc c24ff3af035ad4d12269fa3ed918f14a78995f15 c78a7e55250e1eca2ccfde356a0e3330d3972547 c85f9c1044eb69c6fdb2b5154a1c0020ccb398c5 d01f32d1078dbed30b35c2b6fc3bf9d3373d44a9 d55ce57edc774a91fad4217ff3b5ae0a121ec4c5 d87c0404b038e01e165ea8b0e8a10818eb72b1dc dc82fd34388579b906254b3ae09181ef5b4da762 e6b782d960828a13d5a94ba24d18de559bb3f094 e853ec6c8cabbb3a1e620c59d765efc411299891 f339bd65ef66cffe0d2f80d7c2375dde1c1efff3 f80ec4b6869faf10de3b3dbd391cf94fa3cdae70 f9f38a68927ca0ebb980e152eda4ef1d062cab05 fbba43c31e315d8474f6295ea75d79fb0d57b9a1 fdd98326b201c965e93cbaaef03312b95b862740 fe07240027e57adf4fcb1891785dc2cb1d65ea35""".split()
    assert len(set(ids)) == 55
    paths = {}
    for row in git("rev-list","--objects","--all").decode().splitlines():
        oid, _, path = row.partition(" ")
        paths[oid] = path
    template = git("show","07e22bedf9342a1f28f01409723750da0b2a1f7a:.env.example")
    placeholders = {v.strip() for l in template.splitlines() for k,_,v in [l.partition(b"=")]
                    if k in (b"POSTGRES_PASSWORD",b"JWT_SECRET",b"CSRF_SECRET") and re.search(rb"(?i)replace|change|placeholder|example",v)}
    db_rx = re.compile(rb"(?:postgres(?:ql)?(?:\+[A-Za-z0-9_]+)?|mysql(?:\+[A-Za-z0-9_]+)?|mongodb(?:\+srv)?|redis(?:s)?)://([^\s\"'<>/@:]+):([^\s\"'<>/@]+)@([^/\s\"'<>]+)")
    # Horizontal whitespace only: an empty environment setting must not consume the next line.
    assign_rx = re.compile(rb"(?im)^[ \t]*(?:export[ \t]+)?([A-Z0-9_]*(?:PASSWORD|API_KEY|TOKEN|SECRET))[ \t]*[:=][ \t]*['\"]?([A-Za-z0-9_!@#$%^&*+=.-]{12,})")
    stats, objstats, pathstats, unresolved_contexts = collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter()
    for oid in ids:
        data = git("cat-file","blob",oid)
        path = paths.get(oid,"")
        context = ("test" if "/tests/" in "/"+path or path.startswith("tests/") else
                   "workflow" if path.startswith(".github/") else
                   "documentation" if path.startswith("docs/") or path.endswith(".md") else
                   "environment_template" if path==".env.example" else "other_source")
        pathstats[context]+=1
        labels=[]
        for m in db_rx.finditer(data):
            user,pw,host = m.groups()
            if not re.fullmatch(rb"(?:localhost|127\.0\.0\.1|db|postgres|example\.invalid)(?::\d+)?",host,re.I):
                labels.append("unresolved_nonlocal_uri")
            elif pw in placeholders:
                labels.append("local_exact_template_placeholder")
            elif context=="workflow" and pw==b"$secret" and re.search(rb"secret=\$\(\s*openssl rand -hex \d+\)",data):
                labels.append("local_workflow_generated_random_password")
            elif path.endswith(".ps1") and pw==b"$($env:POSTGRES_PASSWORD)" and re.search(rb"POSTGRES_PASSWORD\s*=\s*.*NewGuid",data):
                labels.append("local_powershell_generated_random_password")
            elif context=="test" and len(pw)==1:
                labels.append("local_single_character_test_credential")
            else:
                labels.append("unresolved_local_literal_or_expression")
        for m in assign_rx.finditer(data):
            key,value = m.groups()
            line=data[m.start():data.find(b"\n",m.end()) if data.find(b"\n",m.end())!=-1 else len(data)]
            if value in placeholders:
                labels.append("exact_template_placeholder_assignment")
            elif path.endswith(".py") and re.match(rb"(?i)[ \t]*password\s*:\s*(?:Annotated|SecretStr|str|bytes)\b",line):
                labels.append("python_type_annotation_not_secret")
            elif path.endswith(".py") and re.match(rb"[ \t]*PASSWORD\s*=\s*[A-Za-z_][A-Za-z0-9_.]*\s*\(",line):
                labels.append("python_constructor_not_literal")
            else:
                labels.append("unresolved_assignment")
        crossline=sum(1 for m in RX["literal_secret_review"].finditer(data) if b"\n" in m.group().lstrip(b"\r\n \t"))
        if crossline:
            stats["crossline_regex_artifacts"]+=crossline
        if not labels:
            if crossline:
                labels.append("crossline_only_false_positive")
            else:
                labels.append("unresolved_original_match_not_reproduced")
        if any(x.startswith("unresolved_") for x in labels):
            objstats["needs_context_review"]+=1
            unresolved_contexts[context]+=1
        else:
            objstats["explained_by_source_context"]+=1
        stats.update(labels)
    result = {"original_objects":len(ids),"object_classification":dict(objstats),
              "occurrence_classification":dict(stats),"source_contexts":dict(pathstats),"unresolved_contexts":dict(unresolved_contexts),
              "scope":"CP92 context triage; local credentials are not proof of non-reuse; remaining unmatched values are unresolved. No credential validity checks or disclosure."}
    with open("/tmp/cp92-triage-summary.json","w") as f:
        json.dump(result,f,indent=2)
    print(json.dumps(result,sort_keys=True))
if __name__=="__main__":
    main()
