import json
import math
import time
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

import app as mock_app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("AI_API_KEY", "k")
    monkeypatch.setenv("MOCK_DELAY_MS", "0")
    monkeypatch.setenv("SERVER_ID", "mock-test")
    mock_app._seen_attempts.clear()
    return TestClient(mock_app.app)


def complete(client, filename=None, *, key="k", attempt=None, item_id="item-1", body=None):
    headers = {}
    if key is not None:
        headers["Authorization"] = f"Bearer {key}"
    if filename is not None:
        headers["X-Item-Filename"] = quote(filename, safe="")
    if attempt is not None:
        headers["X-Item-Attempt"] = str(attempt)
    if item_id is not None:
        headers["X-Item-Id"] = item_id
    return client.post(
        "/v1/chat/completions",
        headers=headers,
        json=body or {
            "model": "test-vlm",
            "max_tokens": 160,
            "temperature": 0,
            "logprobs": True,
            "top_logprobs": 1,
            "messages": [
                {"role": "system", "content": "Return one JSON object."},
                {"role": "user", "content": [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,AA=="}}]},
            ],
        },
    )


def completion_parts(response):
    assert response.status_code == 200
    payload = response.json()
    assert payload["server"] == "mock-test"
    assert payload["object"] == "chat.completion"
    assert payload["choices"][0]["message"]["role"] == "assistant"
    assert payload["choices"][0]["finish_reason"] == "stop"
    assert isinstance(payload["usage"]["completion_tokens"], int)
    return payload, json.loads(payload["choices"][0]["message"]["content"])


def assert_shop_answer(response, category, conf_pct, desc_len):
    payload, answer = completion_parts(response)
    assert list(answer) == ["category", "gender", "colour", "description"]
    assert answer == {
        "category": category,
        "gender": "Unisex",
        "colour": "Black",
        "description": mock_app.make_description(desc_len),
    }
    tokens = payload["choices"][0]["logprobs"]["content"]
    assert "".join(token["token"] for token in tokens) == payload["choices"][0]["message"]["content"]
    assert all("top_logprobs" in token for token in tokens)
    text = payload["choices"][0]["message"]["content"]
    category_start = text.index('"category": "') + len('"category": "')
    category_end = category_start + len(category)
    pos = 0
    category_logprob = 0.0
    for token in tokens:
        end = pos + len(token["token"])
        if pos < category_end and end > category_start:
            category_logprob += token["logprob"]
        pos = end
    actual_conf = math.floor(math.exp(category_logprob) * 100)
    assert actual_conf == conf_pct
    return payload, answer


def test_health_identifies_server(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "server": "mock-test"}


@pytest.mark.parametrize("filename,category,conf,length", [
    ("kA_f90_d100.jpg", "Apparel", 90, 100),
    ("kC_f50_d20.png", "Accessories", 50, 20),
    ("kF_f0_d0.jpg", "Footwear", 0, 0),
    ("kP_f100_d2000_a.jpg", "Personal Care", 100, 2000),
    ("kA_f79_d19_extra.jpg", "Apparel", 79, 19),
])
def test_filename_generates_shop_answer_and_matching_logprobs(client, filename, category, conf, length):
    assert_shop_answer(complete(client, filename), category, conf, length)


@pytest.mark.parametrize("filename", ["cooler.jpg", "kA_f101_d10.jpg", "kX_f90_d20.jpg"])
def test_nonmatching_or_out_of_range_filename_uses_default(client, filename):
    assert_shop_answer(complete(client, filename), "Apparel", 90, 100)


def test_encoded_filename_path_and_body_fallback(client):
    assert_shop_answer(complete(client, "/tmp/kF_f51_d21_a.jpg"), "Footwear", 51, 21)
    body = {"messages": [{"role": "user", "content": "filename: kC_f80_d200.jpg"}]}
    assert_shop_answer(complete(client, None, body=body), "Accessories", 80, 200)


@pytest.mark.parametrize("attempt", [1, 2, 3, 4, "bad"])
def test_poison_always_fails(client, attempt):
    assert complete(client, "kA_f90_d100_poison.jpg", attempt=attempt).status_code == 500


@pytest.mark.parametrize("attempt,status", [(1, 500), (2, 500), (3, 200)])
def test_fail2_uses_item_attempt_header(client, attempt, status):
    response = complete(client, "kC_f50_d20_fail2.jpg", attempt=attempt)
    assert response.status_code == status
    if status == 200:
        assert_shop_answer(response, "Accessories", 50, 20)


def test_fail2_falls_back_to_legacy_attempt_header(client):
    response = client.post("/v1/chat/completions", headers={
        "Authorization": "Bearer k", "X-Item-Filename": "kA_f90_d100_fail2.jpg", "X-Attempt": "1"
    }, json={"messages": []})
    assert response.status_code == 500


@pytest.mark.parametrize("key", [None, "wrong", ""])
def test_missing_or_wrong_bearer_is_rejected_for_completions(client, key):
    assert complete(client, "kA_f90_d100.jpg", key=key).status_code == 401


@pytest.mark.parametrize("key", [None, "wrong", ""])
def test_missing_or_wrong_bearer_is_rejected_for_models(client, key):
    headers = {} if key is None else {"Authorization": f"Bearer {key}"}
    assert client.get("/v1/models", headers=headers).status_code == 401


def test_models_reports_configured_model(client, monkeypatch):
    monkeypatch.setenv("AI_MODEL", "test-vlm")
    response = client.get("/v1/models", headers={"Authorization": "Bearer k"})
    assert response.status_code == 200
    assert response.json()["data"][0]["id"] == "test-vlm"


def test_configured_mock_delay_is_applied(client, monkeypatch):
    monkeypatch.setenv("MOCK_DELAY_MS", "80")
    started = time.perf_counter()
    response = complete(client, "kA_f90_d100.jpg")
    elapsed = time.perf_counter() - started
    assert response.status_code == 200
    assert elapsed >= 0.07
