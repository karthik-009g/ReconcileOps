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
