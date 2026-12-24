import json
import logging
from collections.abc import Sequence
from typing import cast

import httpx
from google import genai
from google.genai import types
from google.genai.errors import APIError
from pydantic import BaseModel
from tenacity import RetryCallState, retry, retry_if_exception_type, stop_after_attempt
from tenacity.wait import wait_base

from app.ai.base import AIProvider
from app.ai.exceptions import (
    AIAuthenticationError,
    AIProviderError,
    AIProviderRequestError,
    AIRateLimitError,
    AIResponseValidationError,
    AITimeoutError,
)
from app.ai.gemini_schema import JSONValue, sanitize_schema_for_gemini
from app.ai.gemini_retry import (
    GeminiRetryWait,
    TransientAIError,
    TransientProviderError,
    TransientRateLimitError,
    TransientTimeoutError,
    retry_after_seconds,
)

logger = logging.getLogger("gjob.ai.gemini")


class _ModelUnavailableError(Exception):
    """Non-retryable on the same model (e.g., 404 retired model), eligible for fallback."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class GeminiProvider(AIProvider):
    def __init__(
        self,
        api_key: str,
        model: str,
        timeout: float = 30.0,
        max_retries: int = 2,
        retry_wait: wait_base | None = None,
        fallback_models: Sequence[str] | None = None,
    ):
        # Tuyệt đối không log self.api_key
        primary = model.strip()
        seen: set[str] = {primary}
        ordered_models = [primary]
        for candidate in fallback_models or ():
            cleaned = candidate.strip()
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                ordered_models.append(cleaned)

        self.model = primary
        self.models: tuple[str, ...] = tuple(ordered_models)
        self.last_used_model: str = primary
        self.timeout = timeout
        self.max_retries = max_retries
        self.retry_wait = retry_wait if retry_wait is not None else GeminiRetryWait()
        # Disable hidden SDK retries so GeminiProvider owns a single, predictable retry budget.
        self.client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=int(timeout * 1000),
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )

    async def _generate_for_model(
        self,
        model_name: str,
        prompt: str,
        config: types.GenerateContentConfig,
        *,
        attempts: int,
    ) -> types.GenerateContentResponse:
        @retry(
            stop=stop_after_attempt(attempts),
            wait=self.retry_wait,
            retry=retry_if_exception_type(TransientAIError),
            before_sleep=lambda state: self._log_before_sleep(state, model_name, attempts),
            reraise=True,
        )
        async def _execute() -> types.GenerateContentResponse:
            try:
                return await self.client.aio.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=config,
                )
            except APIError as exc:
                status_code = getattr(exc, "code", None)
                error_type = type(exc).__name__
                if status_code in (401, 403):
                    logger.error(
                        "Gemini auth error (model=%s, status=%s, error_type=%s)",
                        model_name,
                        status_code,
                        error_type,
                    )
                    raise AIAuthenticationError(
                        "Invalid or unauthorized Gemini API key"
                    ) from exc
                if status_code == 404:
                    logger.warning(
                        "Gemini model unavailable (model=%s, status=404, error_type=%s)",
                        model_name,
                        error_type,
                    )
                    raise _ModelUnavailableError(
                        f"Gemini model '{model_name}' is unavailable (404)",
                        status_code=404,
                    ) from exc
                if status_code == 429:
                    logger.warning(
                        "Gemini rate limit hit (model=%s, status=429, error_type=%s)",
                        model_name,
                        error_type,
                    )
                    raise TransientRateLimitError(retry_after_seconds(exc)) from exc
                if status_code and 400 <= status_code < 500:
                    logger.error(
                        "Gemini request rejected (model=%s, status=%s, error_type=%s)",
                        model_name,
                        status_code,
                        error_type,
                    )
                    raise AIProviderRequestError(
                        "Gemini rejected the request configuration"
                    ) from exc
                if status_code and status_code >= 500:
                    logger.warning(
                        "Gemini transient server error (model=%s, status=%s, error_type=%s)",
                        model_name,
                        status_code,
                        error_type,
                    )
                    raise TransientProviderError(
                        f"Gemini server error (status={status_code})"
                    ) from exc
                logger.error(
                    "Gemini API error (model=%s, status=%s, error_type=%s)",
                    model_name,
                    status_code,
                    error_type,
                )
                raise AIProviderError(f"Gemini API returned error: {status_code}") from exc
            except (TimeoutError, httpx.TimeoutException) as exc:
                logger.warning(
                    "Gemini request timed out (model=%s, error_type=%s)",
                    model_name,
                    type(exc).__name__,
                )
                raise TransientTimeoutError("Gemini call timed out") from exc
            except httpx.NetworkError as exc:
                logger.warning(
                    "Gemini network failure (model=%s, error_type=%s)",
                    model_name,
                    type(exc).__name__,
                )
                raise TransientProviderError(
                    f"Gemini network failure ({type(exc).__name__})"
                ) from exc
            except Exception as exc:
                logger.error(
                    "Unexpected error contacting Gemini (model=%s, error_type=%s)",
                    model_name,
                    type(exc).__name__,
                )
                raise AIProviderError("Unexpected Gemini provider failure") from exc

        return await _execute()

    async def _generate_content(
        self,
        prompt: str,
        config: types.GenerateContentConfig,
    ) -> types.GenerateContentResponse:
        last_error: Exception | None = None

        for idx, model_name in enumerate(self.models):
            has_next_fallback = idx < len(self.models) - 1
            # Fail over promptly when fallback models exist; use full retry budget on the final model.
            retries_for_model = (
                min(self.max_retries, 1) if has_next_fallback else self.max_retries
            )
            attempts = max(1, retries_for_model + 1)

            try:
                response = await self._generate_for_model(
                    model_name,
                    prompt,
                    config,
                    attempts=attempts,
                )
                self.last_used_model = model_name
                return response
            except TransientAIError as exc:
                last_error = exc
                logger.warning(
                    "Gemini retries exhausted (model=%s, attempts=%s, reason=%s)",
                    model_name,
                    attempts,
                    exc.kind,
                )
                if has_next_fallback:
                    next_model = self.models[idx + 1]
                    logger.warning(
                        "Gemini fallback triggered (from_model=%s, to_model=%s, reason=%s)",
                        model_name,
                        next_model,
                        exc.kind,
                    )
                    continue
            except _ModelUnavailableError as exc:
                last_error = exc
                if has_next_fallback:
                    next_model = self.models[idx + 1]
                    logger.warning(
                        "Gemini fallback triggered (from_model=%s, to_model=%s, reason=model_not_found)",
                        model_name,
                        next_model,
                    )
                    continue
                raise AIProviderRequestError(
                    f"Configured Gemini model '{model_name}' is not available"
                ) from exc

        if isinstance(last_error, TransientTimeoutError):
            raise AITimeoutError("Gemini request timed out after retries") from last_error
        if isinstance(last_error, TransientRateLimitError):
            raise AIRateLimitError("Gemini quota / rate limit exceeded") from last_error
        raise AIProviderError("Gemini request failed after maximum retries") from last_error

    def _log_before_sleep(
        self,
        retry_state: RetryCallState,
        model_name: str,
        max_attempts: int,
    ) -> None:
        error = (
            retry_state.outcome.exception()
            if retry_state.outcome is not None
            else None
        )
        wait_seconds = (
            retry_state.next_action.sleep
            if retry_state.next_action is not None
            else 0.0
        )
        logger.warning(
            "Gemini transient failure; retry scheduled "
            "(model=%s, next_attempt=%s/%s, wait_seconds=%.2f, reason=%s)",
            model_name,
            retry_state.attempt_number + 1,
            max_attempts,
            wait_seconds,
            error.kind if isinstance(error, TransientAIError) else "provider",
        )

    @staticmethod
    def _response_text(raw_response: types.GenerateContentResponse) -> str:
        try:
            response_text = raw_response.text
        except Exception as exc:
            logger.error("Gemini returned an unusable response")
            raise AIResponseValidationError("Gemini returned an unusable response") from exc
        if not response_text or not response_text.strip():
            logger.error("Gemini returned an empty or unparseable response")
            raise AIResponseValidationError("Gemini returned empty text response")
        return response_text.strip()

    async def generate_text(
        self,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float = 0.0,
    ) -> str:
        config = types.GenerateContentConfig(
            temperature=temperature,
            system_instruction=system_instruction if system_instruction else None,
        )

        raw_response = await self._generate_content(prompt, config)
        return self._response_text(raw_response)

    @staticmethod
    def _extract_json_block(text: str) -> str:
        """Strip optional markdown code fences (```json ... ```) from a response."""
        stripped = text.strip()
        if stripped.startswith("```"):
            first_newline = stripped.find("\n")
            if first_newline != -1:
                stripped = stripped[first_newline + 1 :]
        if stripped.endswith("```"):
            stripped = stripped[: stripped.rfind("```")]
        return stripped.strip()

    async def _generate_structured_text_fallback(
        self,
        prompt: str,
        system_instruction: str | None,
        temperature: float,
    ) -> object:
        """Fallback: ask model to output JSON as plain text, then parse manually."""
        json_instruction = (
            "\n\nIMPORTANT: Respond with ONLY a valid JSON object. "
            "Do not include any explanation, markdown, or code fences."
        )
        text_config = types.GenerateContentConfig(
            temperature=temperature,
            system_instruction=system_instruction if system_instruction else None,
        )
        logger.warning(
            "Gemini structured output unavailable; retrying with text-mode fallback (model=%s)",
            self.last_used_model,
        )
        raw_response = await self._generate_content(prompt + json_instruction, text_config)
        response_text = self._response_text(raw_response)
        clean_text = self._extract_json_block(response_text)
        try:
            return json.loads(clean_text)
        except (json.JSONDecodeError, TypeError) as exc:
            logger.error(
                "Gemini text-mode fallback returned malformed JSON (model=%s)",
                self.last_used_model,
            )
            raise AIResponseValidationError(
                "Gemini text-mode fallback returned malformed JSON"
            ) from exc

    async def generate_structured(
        self,
        prompt: str,
        response_schema: type[BaseModel],
        system_instruction: str | None = None,
        temperature: float = 0.0,
    ) -> object:
        domain_schema = cast(JSONValue, response_schema.model_json_schema())
        provider_schema = sanitize_schema_for_gemini(domain_schema)
        config = types.GenerateContentConfig(
            temperature=temperature,
            system_instruction=system_instruction if system_instruction else None,
            response_mime_type="application/json",
            response_schema=provider_schema,
        )
        try:
            raw_response = await self._generate_content(prompt, config)
        except AIProviderRequestError as exc:
            # Structured schema rejected by provider — retry via plain-text JSON prompt.
            logger.warning(
                "Gemini structured schema rejected (%s); attempting text-mode fallback",
                type(exc).__name__,
            )
            return await self._generate_structured_text_fallback(
                prompt, system_instruction, temperature
            )

        parsed = getattr(raw_response, "parsed", None)
        if parsed is not None:
            return parsed

        response_text = self._response_text(raw_response)
        try:
            return json.loads(response_text)
        except (json.JSONDecodeError, TypeError) as exc:
            logger.error(
                "Gemini returned malformed structured output (model=%s)",
                self.last_used_model,
            )
            raise AIResponseValidationError(
                "Gemini returned malformed structured output"
            ) from exc
