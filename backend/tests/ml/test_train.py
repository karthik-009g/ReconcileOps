"""Train-only artifact checks; never evaluate TEST here."""
import json
from pathlib import Path

import pytest

from app.ml.dataset import load_dataset
from app.ml.ranker import load_ranker, parse_model, sha
from app.ml.train import train

ROOT=Path(__file__).resolve().parents[3]/"datasets/ranking"


@pytest.fixture(scope="module")
def trained(tmp_path_factory):
    path=tmp_path_factory.mktemp("trained")
    train(ROOT,path)
    return path


def test_validation_selection_and_numeric_parity(trained):
    manifest=json.loads((trained/"manifest.json").read_text())
    report=json.loads((trained/"validation.json").read_text())
    assert len(report["results"])==12
    assert manifest["test_used_for_selection"] is False
    assert report["parity_max_abs"]<=1e-8
    h=report["selected_heuristic"]["validation"]
    logistic=report["selected_logistic"]["validation"]
    assert manifest["selected_policy"]==("LEARNED" if logistic["recall_at_3"]-h["recall_at_3"]>=.03 and logistic["mrr"]>=h["mrr"] else "HEURISTIC")
    ranker=load_ranker(trained,sha(trained/"manifest.json"))
    assert 0<=ranker.learned(load_dataset(ROOT,"VALIDATION")[0].vector)<=1
    assert len(json.loads((trained/"validation-errors.json").read_text()))>=5


def test_strict_export_rejects_corruption(trained):
    data=json.loads((trained/"ranker.json").read_text())
    for change in ({"scale":[0]*8},{"coefficients":[float("nan")]*8},{"features":["other"]*8},
                   {"intercept":True},{"policy":"UNKNOWN"},{"extra":"injection"}):
        with pytest.raises(ValueError):
            parse_model(data|change)
    with pytest.raises(ValueError,match="untrusted"):
        load_ranker(trained,"0"*64)



def test_frozen_export_and_reports(trained):
    directory=ROOT.parents[1]/"artifacts/models/ranker-v1"
    expected="673598f1525ec949112e954c22cf193ce31bb1e0ad1c0546a9acc8d3b74aa1c2"
    model=load_ranker(directory,expected)
    manifest=json.loads((directory/"manifest.json").read_text())
    for name,digest in manifest["report_sha256"].items():
        assert sha(directory/name)==digest
    for name,digest in manifest["code_sha256"].items():
        assert sha(Path(__file__).resolve().parents[2]/"app/ml"/name)==digest
    fresh=load_ranker(trained,sha(trained/"manifest.json"))
    assert fresh.policy==model.policy
    assert fresh.coefficients==pytest.approx(model.coefficients,abs=1e-8)
    assert fresh.weights==model.weights
