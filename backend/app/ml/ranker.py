"""Strict numeric ranker; never deserialize executable model objects."""
import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path

from app.ml.features import FEATURE_NAMES, heuristic


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


FEATURE_COUNT = len(FEATURE_NAMES)


def vector(values, n=FEATURE_COUNT):
    if not isinstance(values,(tuple,list)) or len(values)!=n or any(
        type(v) not in (float,int) or not math.isfinite(v) for v in values
    ):
        raise ValueError("invalid numeric vector")
    return tuple(float(v) for v in values)


@dataclass(frozen=True)
class Ranker:
    mean: tuple
    scale: tuple
    coefficients: tuple
    intercept: float
    weights: tuple
    policy: str

    def learned(self, values):
        x=vector(values)
        if any(v<0 or v>1 for v in x):
            raise ValueError("feature out of bounds")
        z=self.intercept+sum(c*(v-m)/s for v,m,s,c in zip(x,self.mean,self.scale,self.coefficients,strict=True))
        if not math.isfinite(z):
            raise ValueError("nonfinite logit")
        if z>=0:
            return 1/(1+math.exp(-z))
        e=math.exp(z)
        return e/(1+e)

    def score(self, values):
        x=vector(values)
        if any(v<0 or v>1 for v in x):
            raise ValueError("feature out of bounds")
        return self.learned(x) if self.policy=="LEARNED" else heuristic(x,self.weights)


def parse_model(data):
    if set(data)!={"schema_version","features","mean","scale","coefficients","intercept","heuristic_weights","policy"}:
        raise ValueError("unexpected ranker schema")
    if type(data["schema_version"]) is not int or data["schema_version"]!=1 or tuple(data["features"])!=FEATURE_NAMES:
        raise ValueError("incompatible feature schema")
    mean,scale,coef,weights=(vector(data[k]) for k in ("mean","scale","coefficients","heuristic_weights"))
    intercept=vector([data["intercept"]],1)[0]
    if any(s<=0 for s in scale) or data["policy"] not in {"LEARNED","HEURISTIC"}:
        raise ValueError("invalid scale or policy")
    return Ranker(mean,scale,coef,intercept,weights,data["policy"])


def unique_pairs(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key]=value
    return result


def read_json(path):
    if path.stat().st_size>2_000_000:
        raise ValueError("model file too large")
    return json.loads(path.read_text(encoding="utf-8"),object_pairs_hook=unique_pairs)


def load_ranker(directory: Path, expected_manifest_sha256: str):
    # A trusted pinned digest must come from deployment config, not the model itself.
    manifest_path=directory/"manifest.json"
    if sha(manifest_path)!=expected_manifest_sha256:
        raise ValueError("untrusted model manifest")
    manifest=read_json(manifest_path)
    if manifest["schema_version"]!=1 or manifest["feature_schema_sha256"]!=sha(Path(__file__).with_name("feature_schema.json")):
        raise ValueError("incompatible ranker manifest")
    path=directory/"ranker.json"
    if sha(path)!=manifest["ranker_sha256"]:
        raise ValueError("ranker digest mismatch")
    ranker=parse_model(read_json(path))
    if ranker.policy!=manifest["selected_policy"]:
        raise ValueError("policy mismatch")
    return ranker
