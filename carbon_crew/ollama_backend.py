"""Local Ollama backend for LLMClient. Document text never leaves this machine."""

from __future__ import annotations

import json
import urllib.request
from collections.abc import Callable
from typing import TypeVar

from pydantic import BaseModel

from carbon_crew.llm import TokenUsage

URL = "http://127.0.0.1:11434/api/chat"
T = TypeVar("T", bound=BaseModel)


def _post(payload: dict) -> dict:
    request = urllib.request.Request(
        URL, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}
    )
    # An empty ProxyHandler keeps the request on this machine even if a proxy is configured.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=600) as response:
        return json.load(response)


def ollama_backend(model: str, post: Callable[[dict], dict] = _post):
    if "cloud" in model.casefold():
        raise ValueError("Ollama cloud models send text off this machine; use a local model")

    def call(prompt: str, response_model: type[T]) -> tuple[T, TokenUsage]:
        reply = post(
            {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "format": response_model.model_json_schema(),
                "stream": False,
                "think": False,
                "options": {"temperature": 0, "seed": 42},
            }
        )
        usage = TokenUsage(
            input_tokens=reply.get("prompt_eval_count", 0),
            output_tokens=reply.get("eval_count", 0),
        )
        return response_model.model_validate_json(reply["message"]["content"]), usage

    return call
