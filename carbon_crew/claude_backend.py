"""Optional Claude backend for LLMClient. Any other provider can supply the same callable."""

from __future__ import annotations

from typing import TypeVar

from pydantic import BaseModel

from carbon_crew.llm import TokenUsage

DEFAULT_MODEL = "claude-opus-5-5"
T = TypeVar("T", bound=BaseModel)


def claude_backend(model: str = DEFAULT_MODEL, client: object | None = None):
    if client is None:
        try:
            import anthropic
        except ImportError as error:
            raise RuntimeError('Install it with: python -m pip install -e ".[claude]"') from error
        client = anthropic.Anthropic()

    def call(prompt: str, response_model: type[T]) -> tuple[T, TokenUsage]:
        response = client.beta.messages.parse(
            model=model,
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": prompt}],
            output_format=response_model,
        )
        if response.stop_reason != "end_turn" or response.parsed_output is None:
            raise RuntimeError(f"no structured output (stop_reason={response.stop_reason})")
        usage = TokenUsage(
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )
        return response.parsed_output, usage

    return call
