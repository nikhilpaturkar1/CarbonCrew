"""Provider-neutral structured LLM calls with local caching and token accounting."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ConfigDict

T = TypeVar("T", bound=BaseModel)


class TokenUsage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    input_tokens: int = 0
    output_tokens: int = 0


Backend = Callable[[str, type[T]], tuple[T, TokenUsage]]


class LLMClient:
    """Run structured-output requests through an injected provider backend.

    The cache stores only parsed output. The JSONL usage log records token counts
    and cache status, never prompt or response content.
    """

    def __init__(
        self,
        backend: Backend,
        *,
        cache_dir: Path,
        usage_log_path: Path,
        model: str,
        cache_namespace: str = "default",
        max_retries: int = 2,
        retry_delay_seconds: float = 0.1,
    ) -> None:
        if max_retries < 0:
            raise ValueError("max_retries must be non-negative")
        if retry_delay_seconds < 0:
            raise ValueError("retry_delay_seconds must be non-negative")
        if not model.strip():
            raise ValueError("model must not be empty")
        self.model = model
        self.backend = backend
        self.cache_dir = Path(cache_dir)
        self.usage_log_path = Path(usage_log_path)
        self.cache_namespace = cache_namespace
        self.max_retries = max_retries
        self.retry_delay_seconds = retry_delay_seconds

    def generate(
        self,
        prompt: str,
        response_model: type[T],
        *,
        prompt_version: str,
    ) -> T:
        request = {
            # Key on the LLM model and the schema, not only the class name.
            "model": self.model,
            "response_model": f"{response_model.__module__}.{response_model.__qualname__}",
            "response_schema": response_model.model_json_schema(),
            "prompt": prompt,
            "prompt_version": prompt_version,
            "cache_namespace": self.cache_namespace,
        }
        request_hash = hashlib.sha256(
            json.dumps(request, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        cache_path = self.cache_dir / f"{request_hash}.json"

        if cache_path.is_file():
            result = response_model.model_validate_json(cache_path.read_text(encoding="utf-8"))
            self._log_usage(request_hash, response_model, TokenUsage(), cached=True)
            return result

        for attempt in range(self.max_retries + 1):
            try:
                result, usage = self.backend(prompt, response_model)
                break
            except Exception:
                if attempt == self.max_retries:
                    self._log_usage(
                        request_hash,
                        response_model,
                        TokenUsage(),
                        cached=False,
                        status="failed",
                    )
                    raise
                time.sleep(self.retry_delay_seconds * (2**attempt))
        if not isinstance(result, response_model):
            raise TypeError(
                f"backend returned {type(result).__name__}; expected {response_model.__name__}"
            )
        self._write_cache(cache_path, result)
        self._log_usage(request_hash, response_model, usage, cached=False)
        return result

    def _write_cache(self, cache_path: Path, result: BaseModel) -> None:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=cache_path.parent,
                prefix=f".{cache_path.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)
                temporary_file.write(result.model_dump_json())
                temporary_file.flush()
                os.fsync(temporary_file.fileno())
            os.replace(temporary_path, cache_path)
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

    def _log_usage(
        self,
        request_hash: str,
        response_model: type[BaseModel],
        usage: TokenUsage,
        *,
        cached: bool,
        status: str = "success",
    ) -> None:
        record = {
            "timestamp": datetime.now(UTC).isoformat(),
            "model": self.model,
            "request_hash": request_hash,
            "response_model": f"{response_model.__module__}.{response_model.__qualname__}",
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "cached": cached,
            "status": status,
        }
        self.usage_log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.usage_log_path.open("a", encoding="utf-8") as usage_log:
            usage_log.write(json.dumps(record, sort_keys=True) + "\n")
