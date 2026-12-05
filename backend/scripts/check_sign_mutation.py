"""Prove frozen financial oracle rejects an intentional sign regression.

Mutation is isolated to a child Python process, never committed or applied to
database source rows. A fresh process must pass the exact same test afterwards.
"""
import subprocess
import sys

TARGET="tests/test_reconciler.py::test_oracle[F02]"


def main():
    # Select one frozen test first so collection errors cannot masquerade as kill.
    clean=subprocess.run([sys.executable,"-m","pytest","-q",TARGET],check=False)
    if clean.returncode!=0:
        raise RuntimeError("unmodified baseline failed")
    code="""
import pytest
from app.domain import reconciler
original=reconciler.sum_minor
reconciler.sum_minor=lambda values: original(abs(v) for v in values)
raise SystemExit(pytest.main(["-q","tests/test_reconciler.py::test_oracle[F02]"]))
"""
    mutated=subprocess.run([sys.executable,"-c",code],capture_output=True,text=True,check=False,timeout=60)
    # Assert real assertion failure, not import, setup or collection failure.
    if mutated.returncode!=1 or "AssertionError" not in mutated.stdout or "1 failed" not in mutated.stdout:
        raise RuntimeError("intentional mutation was not detected by frozen oracle")
    print("NEGATIVE CONTROL: reverse signed components -> frozen F02 assertion FAIL (expected)")
    restored=subprocess.run([sys.executable,"-m","pytest","-q",TARGET],check=False)
    if restored.returncode!=0:
        raise RuntimeError("restored baseline failed")
    print("RESTORED CONTROL: original F02 test PASS; repository source unchanged")


if __name__=="__main__":
    main()
