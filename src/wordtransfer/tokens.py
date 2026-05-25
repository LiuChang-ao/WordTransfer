from __future__ import annotations

from functools import lru_cache
from importlib.resources import files
from math import ceil
from pathlib import Path

from tokenizers import Tokenizer
import tiktoken


OPENAI_MODEL = "gpt-5.5"
ANTHROPIC_MODEL = "claude-opus-4-7"
GEMINI_MODEL = "gemini-3.5-flash"
DEEPSEEK_MODEL = "deepseek-chat"


def count_all_tokens(text: str) -> dict[str, dict[str, int | str | bool]]:
    openai_tokens = _count_openai_tokens(text)
    deepseek_tokens = _count_deepseek_tokens(text)
    anthropic_base = _count_cl100k_tokens(text)
    gemini_o200k = openai_tokens

    return {
        "openai": {
            "model": OPENAI_MODEL,
            "encoding": "o200k_base",
            "tokens": openai_tokens,
            "estimated": False,
        },
        "anthropic": {
            "model": ANTHROPIC_MODEL,
            "encoding": "cl100k_base_scaled_approximation",
            "tokens": ceil(anthropic_base * 1.05),
            "estimated": True,
        },
        "gemini": {
            "model": GEMINI_MODEL,
            "encoding": "max(o200k_base, ceil(characters / 4)) approximation",
            "tokens": max(gemini_o200k, ceil(len(text) / 4)),
            "estimated": True,
        },
        "deepseek": {
            "model": DEEPSEEK_MODEL,
            "encoding": "deepseek_v3_official_tokenizer",
            "tokens": deepseek_tokens,
            "estimated": False,
        },
    }


@lru_cache(maxsize=1)
def _openai_encoding():
    return tiktoken.get_encoding("o200k_base")


@lru_cache(maxsize=1)
def _cl100k_encoding():
    return tiktoken.get_encoding("cl100k_base")


def _count_openai_tokens(text: str) -> int:
    return len(_openai_encoding().encode(text))


def _count_cl100k_tokens(text: str) -> int:
    return len(_cl100k_encoding().encode(text))


@lru_cache(maxsize=1)
def _deepseek_tokenizer() -> Tokenizer:
    tokenizer_path = Path(files("wordtransfer").joinpath("data/deepseek_v3_tokenizer/tokenizer.json"))
    return Tokenizer.from_file(str(tokenizer_path))


def _count_deepseek_tokens(text: str) -> int:
    return len(_deepseek_tokenizer().encode(text).ids)
