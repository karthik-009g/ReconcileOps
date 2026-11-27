"""Verify declared features, leakage boundaries and frozen dataset joins."""
import json
import math
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.ml.dataset import context_view, load_dataset, note_view
from app.ml.features import FEATURE_NAMES, FeatureContext, FeatureNote, features, heuristic

ROOT=Path(__file__).resolve().parents[3]/"datasets/ranking"
NOW=datetime(2026,10,1,12,tzinfo=UTC)


def test_hand_calculated_feature_vector():
    context=FeatureContext("fee abcd",("ABCD",),("FEE",),"fee","50",NOW)
    note=FeatureNote("fee abcd 50",NOW-timedelta(hours=84))
    expected=(2/3,6/9,1,1,1/3,.5,0,1)
    assert features(context,note)==pytest.approx(expected)
    assert math.isfinite(heuristic(expected))


def test_future_and_missing_time():
    c=FeatureContext("",(),(),"",None,NOW)
    assert features(c,FeatureNote("",None))==(0,0,0,0,0,1,1,0)
    with pytest.raises(ValueError,match="future"):
        features(c,FeatureNote("fee",NOW+timedelta(seconds=1)))


def test_schema_and_amount_boundaries():
    schema=json.loads((Path(__file__).resolve().parents[2]/"app/ml/feature_schema.json").read_text())
    assert tuple(schema["names"])==FEATURE_NAMES
    c=FeatureContext("Fee",("12345",),("FEE",),"fee","50",NOW)
    assert features(c,FeatureNote("fee 150 500",NOW))[-1]==0
    assert features(c,FeatureNote("fee 50 paise",NOW))[-1]==1


def test_metadata_cannot_change_features():
    row={"bank_memo":"fee abcde","visible_references":["ABCD"],"event_kind_clues":["FEE"],
         "description":"fee","amount_minor":"50","as_of":NOW.isoformat()}
    note={"text":"fee abcde 50","observed_at":NOW.isoformat()}
    before=features(context_view(row),note_view(note))
    assert before==features(context_view(row|{"context_id":"X","family_id":"Y","label":1,"seed":42,
         "authority_locator":"Z","expected_outcome":"MATCHED"}),note_view(note|{"note_key":"changed",
         "relevant":0,"authority":"fake","source_reference":"different","score":999}))


@pytest.mark.parametrize("split,contexts",[("TRAIN",60),("VALIDATION",20),("TEST",40)])
def test_frozen_dataset_loader(split,contexts):
    examples=load_dataset(ROOT,split)
    assert len({r.context_id for r in examples})==contexts
    assert len({r.family_id for r in examples})==2
    assert len({(r.context_id,r.note_key) for r in examples})==len(examples)
    assert all(len(r.vector)==len(FEATURE_NAMES) and all(0<=v<=1 for v in r.vector) for r in examples)
    assert {r.relevant for r in examples}=={0,1}
