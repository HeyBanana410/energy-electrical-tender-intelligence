import json
import sys

import pytest
import requests

from ops import ai_fixer


def response_for(payload):
    response = requests.Response()
    response.status_code = 200
    response._content = json.dumps(payload).encode("utf-8")
    return response


@pytest.mark.parametrize(("configured_model", "expected_model"), [
    (None, "gemini-3.5-flash-lite"),
    ("", "gemini-3.5-flash-lite"),
    (" \t ", "gemini-3.5-flash-lite"),
    ("  gemini-custom  ", "gemini-custom"),
])
def test_gemini_request_and_final_parts(monkeypatch, configured_model, expected_model):
    if configured_model is None:
        monkeypatch.delenv("GEMINI_MODEL", raising=False)
    else:
        monkeypatch.setenv("GEMINI_MODEL", configured_model)
    monkeypatch.setenv("GEMINI_API_KEY", "test-only")

    def post(url, *, headers, json, timeout):
        assert url == f"https://generativelanguage.googleapis.com/v1beta/models/{expected_model}:generateContent"
        assert headers == {"x-goog-api-key": "test-only"}
        assert json["systemInstruction"]["parts"][0]["text"]
        assert json["contents"][0]["parts"][0]["text"]
        config = json["generationConfig"]
        assert config["maxOutputTokens"] == 65536
        assert config["responseMimeType"] == "application/json"
        assert config["responseSchema"]["required"] == ["edits"]
        assert not {"temperature", "topP", "topK", "top_p", "top_k"} & config.keys()
        return response_for({"candidates": [{"finishReason": "STOP", "content": {"parts": [
            {"thought": True, "text": "Internal text that is not JSON."},
            {"text": '{"edits": '},
            {"text": 123},
            {},
            {"text": "[]}"},
        ]}}]})

    monkeypatch.setattr(ai_fixer.requests, "post", post)
    assert ai_fixer.generate({"summary": "test failure"}, "test log") == {"edits": []}


@pytest.mark.parametrize("payload", [{}, {"candidates": {}}, {"candidates": []}])
def test_requires_nonempty_candidates_list(payload):
    with pytest.raises(ValueError, match="non-empty candidates list"):
        ai_fixer.parse_gemini_response(response_for(payload))


def test_reports_finish_reason_before_reading_content():
    response = response_for({"candidates": [{
        "finishReason": "MAX_TOKENS", "finishMessage": "Output token limit reached."
    }]})
    with pytest.raises(ValueError, match=r"finishReason=MAX_TOKENS, finishMessage=Output token limit reached\."):
        ai_fixer.parse_gemini_response(response)


def test_redacts_finish_message_with_authentication_data(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-only")
    message = "Output token limit reached. " * 12 + "Authorization: Bearer test-only"
    response = response_for({"candidates": [{
        "finishReason": "MAX_TOKENS", "finishMessage": message,
    }]})
    with pytest.raises(ValueError, match=r"finishReason=MAX_TOKENS, finishMessage=\[redacted\]") as exc:
        ai_fixer.parse_gemini_response(response)
    assert "test-only" not in str(exc.value)
    assert "Authorization" not in str(exc.value)


def test_rejects_response_with_only_thoughts_and_blank_text():
    response = response_for({"candidates": [{"content": {"parts": [
        {"thought": True, "text": "Hidden thought"}, {"text": " \t "},
    ]}}]})
    with pytest.raises(ValueError, match="no final text"):
        ai_fixer.parse_gemini_response(response)


def test_accepts_candidate_without_finish_reason():
    response = response_for({"candidates": [{"content": {"parts": [{"text": '{"edits": []}'}]}}]})
    assert ai_fixer.parse_gemini_response(response) == {"edits": []}


@pytest.mark.parametrize("http_failure", [False, True])
def test_cli_reports_failure_without_echoing_request_data(monkeypatch, tmp_path, capsys, http_failure):
    monkeypatch.setenv("GEMINI_API_KEY", "test-only")
    monkeypatch.setattr(ai_fixer, "fetch_run_log", lambda run_id: "test log")
    monkeypatch.setattr(ai_fixer, "notify", lambda message: None)
    response = response_for({"candidates": [{"content": {"parts": [
        {"text": '{"edits": https://example.invalid/?key=test-only}'},
    ]}}]})
    def post(*args, **kwargs):
        if http_failure:
            raise requests.HTTPError("HTTP 400 for https://example.invalid/?key=test-only")
        return response

    monkeypatch.setattr(ai_fixer.requests, "post", post)
    state = tmp_path / "canary-state.json"
    monkeypatch.setattr(sys, "argv", [
        "ai_fixer", "propose", "--state", str(state), "--output", str(tmp_path / "proposal.json"),
    ])
    state.write_text(json.dumps({
        "repairable": True, "run_id": "testRun", "summary": "test failure",
    }), encoding="utf-8")

    assert ai_fixer.main() == 1
    streams = capsys.readouterr()
    output = streams.out + streams.err
    assert ("HTTPError" if http_failure else "invalid JSON at line 1") in output
    assert "test-only" not in output
    assert "https://" not in output
    assert not (tmp_path / "proposal.json").exists()
