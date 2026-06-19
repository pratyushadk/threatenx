"""LLM layer — the "Mix and Match" strategy with graceful fallback.

Two backends:
  * Gemini 1.5 Flash (``google-generativeai``) for fast worker parsing.
  * Llama 3 70B via Groq for the Incident Commander's reasoning.

Every call is best-effort: if a provider key is missing, the library is absent,
or the API errors, we raise :class:`LLMUnavailable` and the caller falls back to
the seeded canned narrative. This guarantees the demo always completes — the
forensic facts are deterministic; only the prose is model-generated.
"""

from __future__ import annotations

import logging
import os
import time
import warnings

from .config import GEMINI_MODEL, GROQ_MODEL, LLM_GEMINI, LLM_GROQ, AgentProfile

logger = logging.getLogger("threatenx.llm")

# google-generativeai is deprecated upstream but functional; silence its noise.
warnings.filterwarnings("ignore", category=FutureWarning, module="google.generativeai")

# Generation tuning: low temperature for grounded, consistent security reporting.
_TEMPERATURE = 0.4
_MAX_TOKENS = 400


class LLMUnavailable(RuntimeError):
    """Raised when an LLM call cannot be completed (missing key, error, etc.)."""


def _gemini_complete(system: str, user: str) -> str:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise LLMUnavailable("GEMINI_API_KEY not set")
    try:
        import google.generativeai as genai

        genai.configure(api_key=api_key)
        model = genai.GenerativeModel(GEMINI_MODEL, system_instruction=system)
        resp = model.generate_content(
            user,
            generation_config={
                "temperature": _TEMPERATURE,
                "max_output_tokens": _MAX_TOKENS,
            },
        )
        text = (getattr(resp, "text", None) or "").strip()
        if not text:
            raise LLMUnavailable("Gemini returned empty response")
        return text
    except LLMUnavailable:
        raise
    except Exception as exc:  # noqa: BLE001 - any failure -> fallback
        exc_str = str(exc)
        # On 429, extract the retry delay and sleep before giving up.
        if "429" in exc_str or "quota" in exc_str.lower():
            import re
            match = re.search(r"retry.*?(\d+)\s*s", exc_str, re.IGNORECASE)
            delay = min(int(match.group(1)) if match else 15, 30)
            logger.warning("Gemini 429 — sleeping %ds before fallback", delay)
            time.sleep(delay)
        raise LLMUnavailable(f"Gemini call failed: {exc}") from exc



def _groq_complete(system: str, user: str) -> str:
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise LLMUnavailable("GROQ_API_KEY not set")
    try:
        from groq import Groq

        client = Groq(api_key=api_key)
        resp = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=_TEMPERATURE,
            max_tokens=_MAX_TOKENS,
        )
        text = (resp.choices[0].message.content or "").strip()
        if not text:
            raise LLMUnavailable("Groq returned empty response")
        return text
    except LLMUnavailable:
        raise
    except Exception as exc:  # noqa: BLE001 - any failure -> fallback
        raise LLMUnavailable(f"Groq call failed: {exc}") from exc


def complete(profile: AgentProfile, system: str, user: str) -> str:
    """Run the agent's configured LLM. Raises :class:`LLMUnavailable` on failure."""
    if profile.llm == LLM_GROQ:
        return _groq_complete(system, user)
    if profile.llm == LLM_GEMINI:
        return _gemini_complete(system, user)
    raise LLMUnavailable(f"Unknown LLM backend {profile.llm!r}")  # pragma: no cover
