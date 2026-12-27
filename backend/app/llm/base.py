from typing import Protocol, TypeVar

from pydantic import BaseModel

from app.config import get_settings

T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    """The model could not be reached, or refused. Try again later."""


class LLMBadOutput(LLMError):
    """The model answered, but not with the JSON we asked for."""


class LLM(Protocol):
    model: str

    def complete_json(self, system: str, user: str, schema: type[T]) -> T: ...


def get_llm() -> LLM | None:
    """The model set in .env, or None if there is no key yet."""
    s = get_settings()
    if not s.llm_api_key:
        return None
    if s.llm_provider == "gemini":
        from app.llm.gemini import Gemini
        return Gemini(s.llm_api_key, s.llm_model)
    raise RuntimeError(f"Unknown LLM_PROVIDER: {s.llm_provider}")
