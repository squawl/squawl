"""Model providers. Each one drives the same Computer, so backends work with all of them.

Squawl reads its own SQUAWL_-prefixed variables first, so its keys don't leak into
other tools on your device (or theirs into Squawl). The standard variable names
still work as a fallback.
"""

from __future__ import annotations

import os

from .. import name
from pathlib import Path
from typing import Any

PROVIDERS = ("anthropic", "openai")

KEY_VARS = {
    "anthropic": ("SQUAWL_ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY"),
    "openai": ("SQUAWL_OPENAI_API_KEY", "OPENAI_API_KEY"),
}


def api_key(provider: str) -> str | None:
    """The key for a provider: the SQUAWL_ variable if set, else the standard one."""
    for var in KEY_VARS[provider]:
        if os.environ.get(var):
            return os.environ[var]
    return None


def detect_provider() -> str:
    """Pick a provider: SQUAWL_PROVIDER, then Squawl's own keys, then the standard ones."""
    chosen = os.environ.get("SQUAWL_PROVIDER", "").strip().lower()
    if chosen:
        if chosen not in PROVIDERS:
            raise RuntimeError(f"SQUAWL_PROVIDER={chosen!r} isn't one of: {', '.join(PROVIDERS)}")
        return chosen
    for i in range(2):  # first the SQUAWL_ variables, then the standard names
        for provider in PROVIDERS:
            if os.environ.get(KEY_VARS[provider][i]):
                return provider
    if os.environ.get("ANTHROPIC_AUTH_TOKEN") or (Path.home() / ".config" / "anthropic").exists():
        return "anthropic"  # `ant auth login` profile or token
    raise RuntimeError(
        "No API key found. Set SQUAWL_ANTHROPIC_API_KEY or SQUAWL_OPENAI_API_KEY "
        "(or run `ant auth login`), in your shell or in ~/.config/squawl/env. See https://squawl.ai/setup.html."
    )


def create_agent(provider: str, **kwargs: Any):
    key = api_key(provider)
    if provider == "anthropic":
        import anthropic

        from .claude import ClaudeAgent

        # Without a key, the SDK finds credentials itself (e.g. an `ant auth login` profile).
        return ClaudeAgent(client=anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic(), **kwargs)
    if provider == "openai":
        import openai

        from .gpt import OpenAIAgent

        if not key:
            raise RuntimeError("No OpenAI key found. Set SQUAWL_OPENAI_API_KEY. See https://squawl.ai/setup.html.")
        return OpenAIAgent(client=openai.OpenAI(api_key=key), **kwargs)
    raise ValueError(f"Unknown provider {provider!r}; choose from {', '.join(PROVIDERS)}")


def default_model(provider: str) -> str:
    if os.environ.get("SQUAWL_MODEL"):
        return os.environ["SQUAWL_MODEL"]
    if provider == "anthropic":
        from .claude import DEFAULT_MODEL
    else:
        from .gpt import DEFAULT_MODEL
    return DEFAULT_MODEL


JUDGE_PROMPT = """You decide whether something a microphone picked up was said to a voice assistant named {name}.

Recent conversation:
{context}

The microphone then heard: "{heard}"

People answer, correct and add to their requests without saying the assistant's name. They also
talk to others in the room, talk to themselves and play videos.
Was it said to {name}? Answer with one word: yes, no or unsure."""


def verdict(answer: str) -> bool | None:
    """The judge's answer: yes, no, or None when it can't tell."""
    word = answer.strip().lower()
    return True if word.startswith("yes") else None if word.startswith("unsure") else False


def create_judge(provider: str, model: str):
    """Return judge(heard, context) -> was `heard` meant for Squawl? None means it can't tell.
    Only for speech without the name, right after Squawl speaks or while it works."""
    key = api_key(provider)
    if provider == "anthropic":
        import anthropic

        client = anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()

        def judge(heard: str, context: str) -> bool | None:
            msg = client.messages.create(
                model=model, max_tokens=2000, output_config={"effort": "low"},
                messages=[{"role": "user", "content": JUDGE_PROMPT.format(name=name(), context=context, heard=heard)}],
            )
            if msg.stop_reason == "refusal":
                return False
            text = "".join(b.text for b in msg.content if b.type == "text")
            return verdict(text)

        return judge
    if provider == "openai":
        import openai

        client = openai.OpenAI(api_key=key)

        def judge(heard: str, context: str) -> bool | None:
            r = client.responses.create(model=model, reasoning={"effort": "low"},
                                        input=JUDGE_PROMPT.format(name=name(), context=context, heard=heard))
            return verdict(r.output_text)

        return judge
    raise ValueError(provider)
