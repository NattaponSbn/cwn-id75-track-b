"""Contract tests for the shared Track B ShopSnap AI helpers."""

import math

from ai.common.hw import (
    NONCE,
    SEED,
    TAG,
    answer_from_raw,
    conf_pct_from_logprobs,
    metrics,
    order,
    parse_model_text,
    status_of,
    utc_ms,
)


def test_identity_order_and_utc_ms():
    import hashlib
    from datetime import datetime, timedelta, timezone

    assert TAG == "hw-75b-7fhuqx"
    assert NONCE == "7fhuqxvpywzk"
    assert SEED == 3656741202
    ids = ["img-3", "img-1", "img-2", "img-10"]
    assert order(ids) == sorted(ids, key=lambda i: hashlib.sha256(f"{NONCE}:{i}".encode()).hexdigest())
    dt = datetime(2026, 12, 20, 15, 15, 30, 123456, tzinfo=timezone(timedelta(hours=7)))
    assert utc_ms(dt) == "2026-12-20T08:15:30.123Z"


def test_parse_requires_one_json_object_with_four_trimmed_strings():
    assert parse_model_text('  {"category":" Tops ","gender":" Men ","colour":" Blue ","description":" A shirt. "}\n') == {
        "category": "Tops", "gender": "Men", "colour": "Blue", "description": "A shirt."
    }
    for bad in (None, "prefix {}", "```json\n{}\n```", "[]", '{"category":"x"}',
                '{"category":"x","gender":"m","colour":"b","description":3}'):
        assert parse_model_text(bad) is None


def test_confidence_uses_only_tokens_overlapping_category_value_offsets():
    # Splits the JSON key, whitespace, and category value across token boundaries.
    text = '{"category": "Tops", "gender":"Men","colour":"Blue","description":"A shirt."}'
    lps = [
        {"token": '{"category": "To', "logprob": math.log(0.8)},
        {"token": 'ps", "gender":"Men","colour":"Blue","description":"A shirt."}', "logprob": math.log(0.5)},
    ]
    # Both tokens overlap the value, so confidence is floor(0.8 * 0.5 * 100) = 40.
    assert conf_pct_from_logprobs(lps, text) == 40
    assert conf_pct_from_logprobs([{"token": "Tops", "logprob": math.log(0.799)}], text) == 79
    assert conf_pct_from_logprobs([], text) is None
    assert conf_pct_from_logprobs([{"token": "Tops", "logprob": 0.0}], "not json") is None


def test_answer_from_raw_contract_and_invalid_inputs():
    text = '{"category":"Tops","gender":"Men","colour":"Blue","description":"A blue cotton shirt."}'
    raw = {"text": text, "logprobs": [{"token": "Tops", "logprob": math.log(0.87)}], "completion_tokens": 19}
    assert answer_from_raw(raw) == {
        "category": "Tops", "gender": "Men", "colour": "Blue", "conf_pct": 87, "desc_len": 20
    }
    assert answer_from_raw({**raw, "text": "bad"}) is None
    assert answer_from_raw({**raw, "logprobs": []}) is None


def _facts(conf=90, desc=100, category="Tops"):
    return {"conf_pct": conf, "desc_len": desc, "category": category}


def test_status_r1_r2_r3_r4_boundaries_and_g7_priority_18_points():
    # R1 boundaries; R2 lower/upper edges; R3; R4; then G7 collisions.
    points = [
        (_facts(49), 60, "ALERT"), (_facts(50), 60, "WARN"), (_facts(79), 60, "WARN"),
        (_facts(80), 60, "OK"), (_facts(100), 60, "OK"),
        (_facts(90, 19), 60, "WARN"), (_facts(90, 20), 60, "OK"),
        (_facts(90, 200), 60, "OK"), (_facts(90, 201), 60, "WARN"),
        (_facts(90, 100, " Personal Care "), 60, "WARN"),
        (_facts(90), 49, "INVALID"), (_facts(90), 50, "OK"),
        (_facts(90), 51, "OK"), (_facts(49, 19), 60, "ALERT"),
        (_facts(49, 100, "Personal Care"), 60, "ALERT"),
        (_facts(90, 19, "Personal Care"), 60, "WARN"),
        (_facts(49, 19, "Personal Care"), 49, "INVALID"),
        (_facts(90), float("nan"), "INVALID"),
    ]
    assert len(points) >= 18
    for answer, short_side, expected in points:
        assert status_of(answer, short_side) == expected, (answer, short_side)
    assert status_of(None, 60) == "ERROR"
    assert status_of(_facts(), None) == "INVALID"


def test_metrics_match_hand_calculated_example():
    truth = [
        {"category": "Tops", "gender": "Men", "colour": "Blue"},
        {"category": "Shoes", "gender": "Women", "colour": "Black"},
        {"category": "Bag", "gender": "Unisex", "colour": "Red"},
        {"category": "Dress", "gender": "Women", "colour": "White"},
    ]
    preds = [
        {"category": "tops", "gender": "Men", "colour": "Blue"},
        {"category": "Shoes", "gender": "Men", "colour": "Black"},
        {"category": "Other", "gender": "Unisex", "colour": "Green"},
        {"category": "Dress", "gender": "Women", "colour": "Black"},
    ]
    assert metrics(preds, truth) == {
        "acc_category": 75.0, "acc_gender": 75.0, "acc_colour": 50.0, "acc_mean": 66.7
    }
    assert metrics([None], [truth[0]]) == {
        "acc_category": 0.0, "acc_gender": 0.0, "acc_colour": 0.0, "acc_mean": 0.0
    }
