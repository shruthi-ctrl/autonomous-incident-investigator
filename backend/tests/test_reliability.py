"""Reliability and security regression tests for ACII."""

import json

from app.services.llm import MockProvider

from app.workflows.investigation import (
    _json,
    _valid_decision,
    Runner,
)

from tests.test_core import _ctx


def test_valid_json():
    result = _json('{"action": "conclude"}')

    assert result == {"action": "conclude"}


def test_markdown_fenced_json():
    result = _json(
        '```json\n{"action": "conclude"}\n```'
    )

    assert result == {"action": "conclude"}


def test_invalid_json():
    assert _json("This is not JSON") is None


def test_json_array_rejected():
    assert _json('[1, 2, 3]') is None


def test_empty_json_response():
    assert _json("") is None


def test_unknown_tool_rejected():
    decision = {
        "action": "tool",
        "tool": "delete_system_files",
        "args": {},
    }

    assert _valid_decision(decision) is False


def test_missing_tool_arguments():
    decision = {
        "action": "tool",
        "tool": "read_file",
        "args": {},
    }

    assert _valid_decision(decision) is False


def test_wrong_argument_type():
    decision = {
        "action": "tool",
        "tool": "read_file",
        "args": {
            "path": "app/stats.py",
            "start_line": "one",
        },
    }

    assert _valid_decision(decision) is False


def test_valid_tool_selection():
    decision = {
        "action": "tool",
        "tool": "read_file",
        "args": {
            "path": "app/stats.py",
            "start_line": 1,
            "end_line": 20,
        },
    }

    assert _valid_decision(decision) is True


def test_duplicate_tool_prevention():
    decision = {
        "action": "tool",
        "tool": "list_repository_files",
        "args": {},
    }

    llm = MockProvider(
        lambda system, user: json.dumps(decision)
    )

    runner = Runner(
        llm,
        _ctx(),
        "Investigate repository",
    )

    first = runner.decide()

    runner.execute(first)

    second = runner.decide()

    assert second != first

    assert any(
        "Duplicate tool call prevented" in event.summary
        for event in runner.inv.events
    )


def test_invalid_tool_uses_fallback():
    llm = MockProvider(
        lambda system, user: json.dumps({
            "action": "tool",
            "tool": "unknown_tool",
            "args": {},
        })
    )

    runner = Runner(
        llm,
        _ctx(),
        "Investigate error",
    )

    decision = runner.decide()

    assert decision["tool"] == "semantic_code_search"

    assert any(
        "fallback policy used" in event.summary
        for event in runner.inv.events
    )


def test_write_rate_limit():
    from fastapi.testclient import TestClient
    from app.main import app, _hits

    _hits.clear()

    try:
        client = TestClient(app)

        for _ in range(35):
            response = client.get("/api/health")
            assert response.status_code == 200

        for _ in range(30):
            response = client.post(
                "/api/repositories/github",
                json={"url": "https://evil.com/a/b"},
            )

            assert response.status_code == 400

        response = client.post(
            "/api/repositories/github",
            json={"url": "https://evil.com/a/b"},
        )

        assert response.status_code == 429

        assert client.get("/api/health").status_code == 200

    finally:
        _hits.clear()