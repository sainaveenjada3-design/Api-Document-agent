"""Shared configuration for chat model calls."""

import os

from langchain_openai import ChatOpenAI


def require_api_key(operation: str) -> None:
    """Raise a clear error when a model-backed operation has no configured key."""
    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError(
            "OPENAI_API_KEY is missing. "
            f"{operation} requires an API key. "
            "Copy .env.example to .env and add your API key."
        )


def create_chat_model() -> ChatOpenAI:
    """Create the shared OpenAI-compatible chat model client."""
    return ChatOpenAI(
        model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        temperature=0,
        max_tokens=4096,
    )
