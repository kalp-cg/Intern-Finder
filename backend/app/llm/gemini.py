"""https://ai.google.dev/gemini-api/docs/structured-output"""

import httpx
from pydantic import ValidationError

from app.llm.base import LLMBadOutput, LLMError, T

URL = "https://generativelanguage.googleapis.com/v1beta/interactions"


class Gemini:
    def __init__(self, api_key: str, model: str, client: httpx.Client | None = None):
        self.model = model
        self._key = api_key
        self._client = client or httpx.Client(timeout=90)

    def complete_json(self, system: str, user: str, schema: type[T]) -> T:
        try:
            response = self._client.post(
                URL,
                headers={"x-goog-api-key": self._key, "Api-Revision": "2026-05-20"},
                json={
                    "model": self.model,
                    "system_instruction": system,
                    "input": user,
                    "store": False,
                    "response_format": {
                        "type": "text", "mime_type": "application/json", "schema": schema.model_json_schema(),
                    },
                },
            )
        except httpx.HTTPError as e:
            raise LLMError(f"Could not reach Gemini ({type(e).__name__})") from e
        if response.status_code != 200:
            raise LLMError(f"Gemini answered with error {response.status_code}")
        texts = [
            part["text"]
            for step in response.json().get("steps", []) if step.get("type") == "model_output"
            for part in step.get("content", []) if part.get("type") == "text"
        ]
        try:
            return schema.model_validate_json("".join(texts))
        except ValidationError as e:
            raise LLMBadOutput("Gemini did not return valid JSON") from e
