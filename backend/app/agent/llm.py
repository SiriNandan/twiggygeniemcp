import asyncio
import base64
from collections.abc import Mapping
from dataclasses import dataclass, field
import json
import logging
import random
import re
import time
from typing import Any

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from google.oauth2 import service_account
import httpx

from backend.app.config import Settings

logger = logging.getLogger(__name__)

GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"
OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"

# Gemini 3.5 Flash-Lite / 2.5 Flash standard token pricing (USD per 1M tokens)
INPUT_COST_PER_M = 0.30
OUTPUT_COST_PER_M = 2.50

MAX_RETRY_WAIT_SECONDS = 15.0
DEFAULT_STEP_TIMEOUT_SECONDS = 25.0

_SECRET_SCRUB_RE = re.compile(
    r"(?:gsk_[A-Za-z0-9_-]+|sk-[A-Za-z0-9_-]+|AIza[A-Za-z0-9_-]+|AQ\.[A-Za-z0-9_-]+|org_[A-Za-z0-9]+|Bearer\s+\S+|key=[A-Za-z0-9_.-]+)",
    re.IGNORECASE,
)
_DAILY_QUOTA_RE = re.compile(
    r"(?:per[_\s-]?day|requests\s+per\s+day|tokens\s+per\s+day|daily\s+quota|daily\s+limit|\brpd\b|\btpd\b)",
    re.IGNORECASE,
)
_RETRY_MS_RE = re.compile(
    r"(?:try\s+again\s+in|retry\s+in|retryDelay['\"]?\s*:\s*['\"]?)\s*([0-9]+(?:\.[0-9]+)?)\s*ms\b",
    re.IGNORECASE,
)
_RETRY_SEC_RE = re.compile(
    r"(?:try\s+again\s+in|retry\s+in|retryDelay['\"]?\s*:\s*['\"]?)\s*([0-9]+(?:\.[0-9]+)?)\s*s\b",
    re.IGNORECASE,
)


def scrub_provider_detail(text: str) -> str:
    return _SECRET_SCRUB_RE.sub("[REDACTED]", text or "")


class LLMProviderError(RuntimeError):
    """Sanitized LLM provider error carrying a safe client code and message."""

    def __init__(self, code: str, friendly_message: str, detail: str = "") -> None:
        super().__init__(friendly_message)
        self.code = code
        self.friendly_message = friendly_message
        self.detail = scrub_provider_detail(detail)


class LLMRateLimitError(LLMProviderError):
    def __init__(self, detail: str = "") -> None:
        super().__init__(
            code="LLM_RATE_LIMITED",
            friendly_message="Genie is busy right now—please try again in a few seconds.",
            detail=detail,
        )


class LLMUnavailableError(LLMProviderError):
    def __init__(self, detail: str = "", code: str = "LLM_UNAVAILABLE") -> None:
        super().__init__(
            code=code,
            friendly_message="Genie couldn't reach the language model right now. Please try again in a moment.",
            detail=detail,
        )


def is_daily_quota_exhausted(body_text: str) -> bool:
    return bool(_DAILY_QUOTA_RE.search(body_text or ""))


def parse_retry_delay_seconds(
    headers: Mapping[str, str] | None, body_text: str
) -> float | None:
    """Parse explicit provider retry delay in seconds (supporting both ms and s)."""
    if headers:
        raw_ra = headers.get("retry-after") or headers.get("Retry-After")
        if raw_ra:
            try:
                val = float(raw_ra.strip())
                if val > 0:
                    return val
            except ValueError:
                pass

    text = body_text or ""
    m_ms = _RETRY_MS_RE.search(text)
    if m_ms:
        return float(m_ms.group(1)) / 1000.0

    m_sec = _RETRY_SEC_RE.search(text)
    if m_sec:
        return float(m_sec.group(1))

    return None


def compute_retry_wait(
    *,
    explicit_delay: float | None,
    attempt: int,
    remaining_budget: float,
    max_wait: float = MAX_RETRY_WAIT_SECONDS,
) -> float | None:
    """Return jittered backoff wait in seconds, or None if delay > max_wait or exceeds turn budget."""
    if explicit_delay is not None:
        if explicit_delay > max_wait:
            return None
        wait = min(max_wait, explicit_delay + random.uniform(0.08, 0.30))
    else:
        wait = min(8.0, (1.25 * (2**attempt)) + random.uniform(0.10, 0.40))

    if wait > max_wait or (wait + 0.8) >= remaining_budget:
        return None
    return round(wait, 3)


def _step_timeout_from_deadline(deadline: float | None) -> float:
    if deadline is None:
        return DEFAULT_STEP_TIMEOUT_SECONDS
    remaining = deadline - time.monotonic()
    if remaining <= 0.2:
        raise LLMUnavailableError(detail="Turn deadline exceeded before LLM step", code="LLM_TIMEOUT")
    return min(DEFAULT_STEP_TIMEOUT_SECONDS, remaining)


@dataclass
class LLMResponse:
    text: str = ""
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    raw_content: Any = None


def estimate_cost_usd(input_tokens: int, output_tokens: int) -> float:
    return round(
        (input_tokens / 1_000_000) * INPUT_COST_PER_M
        + (output_tokens / 1_000_000) * OUTPUT_COST_PER_M,
        6,
    )


def build_genai_client(settings: Settings) -> genai.Client:
    """Create a google-genai Client supporting both Gemini API key and GCP Vertex AI."""
    provider = (settings.llm_provider or "gemini_api").strip().lower()
    if provider == "vertex_ai":
        creds = None
        raw_sa = (settings.google_application_credentials_json or "").strip()
        if raw_sa:
            if not raw_sa.startswith("{"):
                raw_sa = base64.b64decode(raw_sa).decode("utf-8")
            info = json.loads(raw_sa)
            creds = service_account.Credentials.from_service_account_info(
                info, scopes=["https://www.googleapis.com/auth/cloud-platform"]
            )
        return genai.Client(
            vertexai=True,
            project=settings.gcp_project_id or None,
            location=settings.gcp_location or "us-central1",
            credentials=creds,
        )

    return genai.Client(api_key=(settings.gemini_api_key or "").strip() or "missing-gemini-api-key")


class GeminiChatModel:
    """Async Gemini tool-calling wrapper preserving Candidate.content across tool rounds."""

    def __init__(self, settings: Settings, *, model_override: str | None = None) -> None:
        self.settings = settings
        self.model = (model_override or settings.gemini_model).strip()
        self.client = build_genai_client(settings)

    async def generate_step(
        self,
        system_prompt: str,
        contents: list[Any],
        tools: list[dict[str, Any]],
        *,
        deadline: float | None = None,
    ) -> LLMResponse:
        fn_decls = [
            types.FunctionDeclaration(
                name=t["name"],
                description=t.get("description", ""),
                parameters_json_schema=t.get("inputSchema") or {"type": "object", "properties": {}},
            )
            for t in tools
        ]
        gemini_tools = [types.Tool(function_declarations=fn_decls)] if fn_decls else None

        genai_contents: list[Any] = []
        for item in contents:
            if isinstance(item, types.Content):
                genai_contents.append(item)
            elif isinstance(item, dict):
                role = item.get("role", "user")
                if role == "assistant" and "tool_calls" in item:
                    parts = []
                    for tc in item.get("tool_calls") or []:
                        fn = tc.get("function") or {}
                        raw_args = fn.get("arguments") or "{}"
                        try:
                            args_dict = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                        except json.JSONDecodeError:
                            args_dict = {}
                        parts.append(types.Part.from_function_call(name=fn.get("name", ""), args=args_dict))
                    if parts:
                        genai_contents.append(types.Content(role="model", parts=parts))
                elif "tool_results" in item:
                    parts = [
                        types.Part.from_function_response(
                            name=tr["name"],
                            response={"result": tr["result"]},
                        )
                        for tr in item["tool_results"]
                    ]
                    genai_contents.append(types.Content(role="user", parts=parts))
                else:
                    genai_contents.append(
                        types.Content(
                            role="model" if role == "assistant" else "user",
                            parts=[types.Part.from_text(text=str(item.get("content", "")))],
                        )
                    )

        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            tools=gemini_tools,
            temperature=0.2,
        )

        response: Any = None
        for attempt in range(4):
            step_timeout = _step_timeout_from_deadline(deadline)
            try:
                response = await asyncio.wait_for(
                    self.client.aio.models.generate_content(
                        model=self.model,
                        contents=genai_contents,
                        config=config,
                    ),
                    timeout=step_timeout,
                )
                break
            except asyncio.TimeoutError as exc:
                remaining = (deadline - time.monotonic()) if deadline is not None else 30.0
                if attempt < 3 and remaining > 4.0:
                    continue
                raise LLMUnavailableError(
                    detail=f"Gemini generate_content timed out after {step_timeout:.1f}s",
                    code="LLM_TIMEOUT",
                ) from exc
            except genai_errors.APIError as exc:
                status_code = getattr(exc, "code", None)
                err_text = str(exc)
                is_rate_limit = status_code == 429 or "RESOURCE_EXHAUSTED" in err_text
                is_unavailable = status_code == 503 or "UNAVAILABLE" in err_text
                if not (is_rate_limit or is_unavailable):
                    raise LLMUnavailableError(detail=err_text) from exc

                if is_rate_limit and is_daily_quota_exhausted(err_text):
                    raise LLMRateLimitError(detail=err_text) from exc

                remaining = (deadline - time.monotonic()) if deadline is not None else 60.0
                if attempt < 3:
                    explicit = parse_retry_delay_seconds(None, err_text)
                    wait_sec = compute_retry_wait(
                        explicit_delay=explicit,
                        attempt=attempt,
                        remaining_budget=remaining,
                    )
                    if wait_sec is not None:
                        await asyncio.sleep(wait_sec)
                        continue

                if is_rate_limit:
                    raise LLMRateLimitError(detail=err_text) from exc
                raise LLMUnavailableError(detail=err_text) from exc
            except Exception as exc:
                if isinstance(exc, LLMProviderError):
                    raise
                raise LLMUnavailableError(detail=str(exc)) from exc

        usage = getattr(response, "usage_metadata", None)
        in_tok = int(getattr(usage, "prompt_token_count", 0) or 0)
        out_tok = int(getattr(usage, "candidates_token_count", 0) or 0)

        candidate_content = (
            response.candidates[0].content
            if getattr(response, "candidates", None)
            else None
        )
        text_parts: list[str] = []
        tool_calls: list[dict[str, Any]] = []

        if candidate_content and candidate_content.parts:
            for part in candidate_content.parts:
                if getattr(part, "thought", False):
                    continue
                if getattr(part, "function_call", None):
                    fc = part.function_call
                    tool_calls.append(
                        {
                            "name": fc.name,
                            "args": dict(fc.args or {}),
                        }
                    )
                elif getattr(part, "text", None):
                    text_parts.append(part.text)

        return LLMResponse(
            text="".join(text_parts).strip(),
            tool_calls=tool_calls,
            input_tokens=in_tok,
            output_tokens=out_tok,
            raw_content=candidate_content,
        )


class OpenAICompatibleChatModel:
    """Async OpenAI-compatible tool-calling wrapper for Groq and OpenRouter."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.base_url = base_url
        self.extra_headers = extra_headers or {}

    def _build_messages(
        self, system_prompt: str, contents: list[Any]
    ) -> list[dict[str, Any]]:
        messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
        last_tool_calls: list[dict[str, Any]] = []

        for item in contents:
            if isinstance(item, types.Content):
                extracted_tcs: list[dict[str, Any]] = []
                text_chunks: list[str] = []
                for idx, part in enumerate(item.parts or []):
                    if getattr(part, "thought", False):
                        continue
                    if getattr(part, "function_call", None):
                        fc = part.function_call
                        extracted_tcs.append(
                            {
                                "id": f"call_{idx}",
                                "type": "function",
                                "function": {
                                    "name": fc.name,
                                    "arguments": json.dumps(dict(fc.args or {})),
                                },
                            }
                        )
                    elif getattr(part, "text", None):
                        text_chunks.append(part.text)
                if extracted_tcs:
                    last_tool_calls = extracted_tcs
                    messages.append(
                        {
                            "role": "assistant",
                            "content": "".join(text_chunks) or None,
                            "tool_calls": extracted_tcs,
                        }
                    )
                elif text_chunks:
                    last_tool_calls = []
                    messages.append({"role": "assistant", "content": "".join(text_chunks)})
                continue

            if not isinstance(item, dict):
                continue
            role = item.get("role", "user")
            if role == "assistant" and "tool_calls" in item:
                last_tool_calls = list(item["tool_calls"] or [])
                messages.append(
                    {
                        "role": "assistant",
                        "content": item.get("content"),
                        "tool_calls": last_tool_calls,
                    }
                )
            elif "tool_results" in item:
                results = item["tool_results"]
                if last_tool_calls:
                    for idx, tr in enumerate(results):
                        tc_id = (
                            last_tool_calls[idx]["id"]
                            if idx < len(last_tool_calls)
                            else f"call_{idx}"
                        )
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": tc_id,
                                "name": tr["name"],
                                "content": json.dumps(tr["result"]),
                            }
                        )
                    last_tool_calls = []
                else:
                    summary = "\n".join(
                        f"Tool {tr['name']} result: {json.dumps(tr['result'])}"
                        for tr in results
                    )
                    messages.append({"role": "user", "content": summary})
            else:
                last_tool_calls = []
                messages.append(
                    {
                        "role": "assistant" if role == "assistant" else "user",
                        "content": str(item.get("content", "")),
                    }
                )
        return messages

    async def generate_step(
        self,
        system_prompt: str,
        contents: list[Any],
        tools: list[dict[str, Any]],
        *,
        deadline: float | None = None,
    ) -> LLMResponse:
        if not self.api_key:
            raise LLMUnavailableError(detail="Missing LLM API key for OpenAI-compatible provider.")

        openai_tools = [
            {
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t.get("description", ""),
                    "parameters": t.get("inputSchema")
                    or {"type": "object", "properties": {}},
                },
            }
            for t in tools
        ]

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": self._build_messages(system_prompt, contents),
            "temperature": 0.2,
        }
        if openai_tools:
            payload["tools"] = openai_tools
            payload["tool_choice"] = "auto"

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            **self.extra_headers,
        }

        data: dict[str, Any] = {}
        async with httpx.AsyncClient() as client:
            for attempt in range(4):
                step_timeout = _step_timeout_from_deadline(deadline)
                try:
                    resp = await client.post(
                        self.base_url, json=payload, headers=headers, timeout=step_timeout
                    )
                except httpx.TimeoutException as exc:
                    remaining = (deadline - time.monotonic()) if deadline is not None else 30.0
                    if attempt < 3 and remaining > 4.0:
                        continue
                    raise LLMUnavailableError(
                        detail=f"HTTP timeout after {step_timeout:.1f}s",
                        code="LLM_TIMEOUT",
                    ) from exc
                except httpx.HTTPError as exc:
                    raise LLMUnavailableError(detail=str(exc)) from exc

                if resp.status_code in (429, 503):
                    if resp.status_code == 429 and is_daily_quota_exhausted(resp.text):
                        raise LLMRateLimitError(detail=f"{resp.status_code}: {resp.text}")

                    remaining = (deadline - time.monotonic()) if deadline is not None else 60.0
                    if attempt < 3:
                        explicit = parse_retry_delay_seconds(resp.headers, resp.text)
                        wait_sec = compute_retry_wait(
                            explicit_delay=explicit,
                            attempt=attempt,
                            remaining_budget=remaining,
                        )
                        if wait_sec is not None:
                            await asyncio.sleep(wait_sec)
                            continue

                    if resp.status_code == 429:
                        raise LLMRateLimitError(detail=f"429: {resp.text}")
                    raise LLMUnavailableError(detail=f"503: {resp.text}")

                if resp.status_code >= 400:
                    raise LLMUnavailableError(
                        detail=f"{resp.status_code} {resp.reason_phrase}: {resp.text}"
                    )
                data = resp.json()
                break

        choice = (data.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        raw_tool_calls = message.get("tool_calls") or []

        tool_calls: list[dict[str, Any]] = []
        for tc in raw_tool_calls:
            fn = tc.get("function") or {}
            raw_args = fn.get("arguments") or "{}"
            try:
                parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
            except json.JSONDecodeError:
                parsed_args = {}
            tool_calls.append({"name": fn.get("name", ""), "args": parsed_args})

        usage = data.get("usage") or {}
        raw_content = (
            {
                "role": "assistant",
                "content": message.get("content"),
                "tool_calls": raw_tool_calls,
            }
            if raw_tool_calls
            else None
        )

        return LLMResponse(
            text=(message.get("content") or "").strip(),
            tool_calls=tool_calls,
            input_tokens=int(usage.get("prompt_tokens", 0) or 0),
            output_tokens=int(usage.get("completion_tokens", 0) or 0),
            raw_content=raw_content,
        )


class FallbackChatModel:
    """Wraps a primary chat model and automatically fails over to a fallback model on provider errors."""

    def __init__(self, primary: Any, fallback: Any) -> None:
        self.primary = primary
        self.fallback = fallback

    async def generate_step(
        self,
        system_prompt: str,
        contents: list[Any],
        tools: list[dict[str, Any]],
        *,
        deadline: float | None = None,
    ) -> LLMResponse:
        try:
            return await self.primary.generate_step(
                system_prompt=system_prompt,
                contents=contents,
                tools=tools,
                deadline=deadline,
            )
        except LLMProviderError as primary_exc:
            logger.warning(
                "Primary LLM failed (%s: %s); failing over to fallback model.",
                primary_exc.code,
                primary_exc.detail[:200],
            )
            return await self.fallback.generate_step(
                system_prompt=system_prompt,
                contents=contents,
                tools=tools,
                deadline=deadline,
            )


def _build_single_chat_model(
    settings: Settings,
    provider: str,
    model_override: str | None = None,
) -> GeminiChatModel | OpenAICompatibleChatModel:
    prov = (provider or "groq").strip().lower()
    if prov == "groq":
        api_key = (settings.groq_api_key or "").strip()
        if not api_key and (settings.gemini_api_key or "").strip().startswith("gsk_"):
            api_key = settings.gemini_api_key.strip()
        return OpenAICompatibleChatModel(
            api_key=api_key,
            model=(model_override or settings.groq_model or "openai/gpt-oss-120b").strip(),
            base_url=settings.llm_base_url.strip() or GROQ_CHAT_URL,
        )

    if prov == "openrouter":
        api_key = (settings.openrouter_api_key or "").strip()
        if not api_key and (settings.gemini_api_key or "").strip().startswith("sk-or-"):
            api_key = settings.gemini_api_key.strip()
        return OpenAICompatibleChatModel(
            api_key=api_key,
            model=(model_override or settings.openrouter_model or "meta-llama/llama-3.3-70b-instruct").strip(),
            base_url=settings.llm_base_url.strip() or OPENROUTER_CHAT_URL,
            extra_headers={"X-Title": "TwiggyGenie"},
        )

    if prov == "vertex_ai":
        vertex_settings = settings.model_copy(update={"llm_provider": "vertex_ai"})
        return GeminiChatModel(vertex_settings, model_override=model_override)

    gemini_settings = settings.model_copy(update={"llm_provider": "gemini_api"})
    return GeminiChatModel(gemini_settings, model_override=model_override)


def build_chat_model(
    settings: Settings,
) -> GeminiChatModel | OpenAICompatibleChatModel | FallbackChatModel:
    """Create the configured chat model with optional env-driven fallback model/provider."""
    primary_provider = (settings.llm_provider or "groq").strip().lower()
    primary = _build_single_chat_model(settings, primary_provider)

    fb_provider = (settings.llm_fallback_provider or "").strip().lower()
    fb_model = (settings.llm_fallback_model or "").strip()
    if fb_provider or fb_model:
        target_provider = fb_provider or primary_provider
        fallback = _build_single_chat_model(
            settings, target_provider, model_override=fb_model or None
        )
        return FallbackChatModel(primary=primary, fallback=fallback)

    return primary
