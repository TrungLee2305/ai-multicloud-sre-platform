"""Unified LLM client — wraps Anthropic Claude and OpenAI GPT."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

import anthropic
import openai


class Provider(str, Enum):
    CLAUDE = "claude"
    OPENAI = "openai"


@dataclass
class LLMConfig:
    provider: Provider = Provider.CLAUDE
    model: str = "claude-sonnet-4-6"
    max_tokens: int = 8192
    temperature: float = 0.0
    system_prompt: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class LLMResponse:
    content: str
    input_tokens: int
    output_tokens: int
    model: str
    provider: Provider


class LLMClient:
    def __init__(self, config: LLMConfig | None = None):
        self.config = config or LLMConfig()
        self._anthropic = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
        self._openai = openai.OpenAI(api_key=os.environ.get("OPENAI_API_KEY", ""))

    def complete(self, prompt: str, config_override: LLMConfig | None = None) -> LLMResponse:
        cfg = config_override or self.config
        if cfg.provider == Provider.CLAUDE:
            return self._claude_complete(prompt, cfg)
        return self._openai_complete(prompt, cfg)

    def _claude_complete(self, prompt: str, cfg: LLMConfig) -> LLMResponse:
        kwargs: dict[str, Any] = {
            "model": cfg.model,
            "max_tokens": cfg.max_tokens,
            "messages": [{"role": "user", "content": prompt}],
        }
        if cfg.system_prompt:
            kwargs["system"] = cfg.system_prompt
        if cfg.temperature != 0.0:
            kwargs["temperature"] = cfg.temperature

        resp = self._anthropic.messages.create(**kwargs)
        return LLMResponse(
            content=resp.content[0].text,
            input_tokens=resp.usage.input_tokens,
            output_tokens=resp.usage.output_tokens,
            model=resp.model,
            provider=Provider.CLAUDE,
        )

    def _openai_complete(self, prompt: str, cfg: LLMConfig) -> LLMResponse:
        messages = []
        if cfg.system_prompt:
            messages.append({"role": "system", "content": cfg.system_prompt})
        messages.append({"role": "user", "content": prompt})

        resp = self._openai.chat.completions.create(
            model=cfg.model,
            messages=messages,
            max_tokens=cfg.max_tokens,
            temperature=cfg.temperature,
        )
        return LLMResponse(
            content=resp.choices[0].message.content or "",
            input_tokens=resp.usage.prompt_tokens,
            output_tokens=resp.usage.completion_tokens,
            model=resp.model,
            provider=Provider.OPENAI,
        )
