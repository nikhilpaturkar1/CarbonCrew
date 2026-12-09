import json
from pathlib import Path

import pytest
from pydantic import BaseModel

from carbon_crew.llm import LLMClient, TokenUsage


class Result(BaseModel):
    answer: str


def test_llm_client_caches_output_and_logs_token_counts(tmp_path: Path) -> None:
    calls = 0

    def backend(prompt: str, response_model: type[Result]) -> tuple[Result, TokenUsage]:
        nonlocal calls
        calls += 1
        assert prompt == "a structured prompt"
        return response_model(answer="ready"), TokenUsage(input_tokens=12, output_tokens=3)

    usage_path = tmp_path / "runs" / "tokens.jsonl"
    client = LLMClient(
        backend,
        cache_dir=tmp_path / "cache",
        usage_log_path=usage_path,
        model="test-model",
    )
    first = client.generate("a structured prompt", Result, prompt_version="v1")
    second = client.generate("a structured prompt", Result, prompt_version="v1")

    assert first == second == Result(answer="ready")
    assert calls == 1
    usage = [json.loads(line) for line in usage_path.read_text().splitlines()]
    assert usage[0]["input_tokens"] == 12
    assert usage[0]["output_tokens"] == 3
    assert usage[0]["cached"] is False
    assert usage[1]["input_tokens"] == 0
    assert usage[1]["cached"] is True
    assert usage[0]["status"] == "success"
    assert "structured prompt" not in usage_path.read_text()


def test_llm_client_retries_transient_backend_errors(tmp_path: Path) -> None:
    calls = 0

    def backend(prompt: str, response_model: type[Result]) -> tuple[Result, TokenUsage]:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("temporary provider failure")
        return response_model(answer="retried"), TokenUsage(input_tokens=2, output_tokens=1)

    client = LLMClient(
        backend,
        cache_dir=tmp_path / "cache",
        usage_log_path=tmp_path / "usage.jsonl",
        model="test-model",
        max_retries=1,
        retry_delay_seconds=0,
    )

    assert client.generate("prompt", Result, prompt_version="v1").answer == "retried"
    assert calls == 2
    usage = json.loads((tmp_path / "usage.jsonl").read_text())
    assert usage["status"] == "success"


def test_llm_client_logs_and_surfaces_exhausted_backend_failure(tmp_path: Path) -> None:
    def backend(prompt: str, response_model: type[Result]) -> tuple[Result, TokenUsage]:
        raise RuntimeError("provider failed")

    client = LLMClient(
        backend,
        cache_dir=tmp_path / "cache",
        usage_log_path=tmp_path / "usage.jsonl",
        model="test-model",
        max_retries=0,
    )

    with pytest.raises(RuntimeError, match="provider failed"):
        client.generate("prompt", Result, prompt_version="v1")
    usage = json.loads((tmp_path / "usage.jsonl").read_text())
    assert usage["status"] == "failed"


# A second model must never be served the first model's cached answer.
def test_llm_cache_is_separate_per_model(tmp_path: Path) -> None:
    def client(name: str) -> LLMClient:
        return LLMClient(
            lambda prompt, response_model: (response_model(answer=name), TokenUsage()),
            cache_dir=tmp_path / "cache",
            usage_log_path=tmp_path / "usage.jsonl",
            model=name,
        )

    assert client("model-a").generate("p", Result, prompt_version="v1").answer == "model-a"
    assert client("model-b").generate("p", Result, prompt_version="v1").answer == "model-b"
    logged = [json.loads(line) for line in (tmp_path / "usage.jsonl").read_text().splitlines()]
    assert [row["model"] for row in logged] == ["model-a", "model-b"]
