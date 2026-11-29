import json
from types import SimpleNamespace
from typing import Any
from functools import wraps
from time import perf_counter

from openai import AsyncOpenAI, DefaultAsyncHttpxClient

from app.config import Settings
from app.assistant_reliability import active_turn


def observe_model(operation):
    @wraps(operation)
    async def wrapped(client, settings, **kwargs):
        turn = active_turn.get()
        started = perf_counter()
        try:
            result = await operation(client, settings, **kwargs)
        except Exception as exc:
            if turn:
                turn.failure("model", exc)
            raise
        if turn:
            turn.record("model", "completed" if result.status == "completed" else "incomplete",
                provider=settings.planner_provider, model=settings.planner_model,
                finish_reason=getattr(result, "finish_reason", None),
                duration_ms=round((perf_counter() - started) * 1000))
        return result
    return wrapped


def build_model_client(settings: Settings) -> AsyncOpenAI:
    """Use an explicit model-only proxy when the deployment requires one."""
    transport = (
        DefaultAsyncHttpxClient(proxy=settings.planner_proxy_url.strip())
        if settings.planner_proxy_url.strip()
        else None
    )
    return AsyncOpenAI(
        api_key=settings.planner_api_key.get_secret_value(),
        base_url=settings.planner_base_url,
        timeout=settings.planner_timeout_seconds,
        max_retries=0 if active_turn.get() is not None else settings.planner_max_retries,
        http_client=transport,
    )


@observe_model
async def create_model_response(
    client: Any,
    settings: Settings,
    *,
    model: str,
    instructions: str,
    input_text: str,
    text_format: dict[str, Any] | None = None,
    reasoning_effort: str | None = None,
    max_output_tokens: int | None = None,
    temperature: float = 1.0,
    top_p: float = 0.95,
    on_content=None,
    conversation_messages: list[dict[str, str]] | None = None,
) -> Any:
    """Use the provider's supported API and normalize its result for callers.

    BigModel exposes Chat Completions rather than the OpenAI Responses API.
    Its documented JSON mode is `json_object`, so the schema is included as
    output guidance and the application continues to enforce its own schemas.
    """
    if settings.planner_provider.strip().lower() not in {"glm", "bigmodel", "zhipu"}:
        response = await client.responses.create(
            model=model,
            instructions=instructions,
            input=conversation_messages if conversation_messages is not None else input_text,
            **({"text": {"format": text_format}} if text_format else {}),
            **({"reasoning": {"effort": reasoning_effort}} if reasoning_effort else {}),
            **({"max_output_tokens": max_output_tokens} if max_output_tokens else {}),
            store=False,
            **({"stream": True} if on_content else {}),
        )
        if not on_content:
            return response
        parts, final = [], None
        try:
            async for event in response:
                if event.type == "response.output_text.delta":
                    parts.append(event.delta)
                    on_content(event.delta)
                elif event.type in {"response.completed", "response.incomplete", "response.failed"}:
                    final = event.response
        finally:
            await response.close()
        return SimpleNamespace(status=getattr(final, "status", "incomplete"), output_text="".join(parts),
            usage=getattr(final, "usage", None), model=getattr(final, "model", model),
            finish_reason=None)

    glm_instructions = instructions
    if text_format and text_format.get("schema"):
        schema_text = json.dumps(text_format["schema"], ensure_ascii=False, separators=(",", ":"))
        glm_instructions += (
            "\n输出必须是符合下列 JSON Schema 的单个 JSON 对象，不要输出 Markdown 或额外文字：\n"
            + schema_text
        )
    effort = reasoning_effort or "max"
    if model.lower() == "glm-5.3-flash" and effort == "none":
        # This model always reasons. Its API rejects the shared planner's
        # default "none" (HTTP 400, provider code 1210) before generation.
        effort = "low"
    completion = await client.chat.completions.create(
        model=model,
        messages=[{"role": "system", "content": glm_instructions},
            *(conversation_messages if conversation_messages is not None else [{"role": "user", "content": input_text}])],
        response_format={"type": "json_object"} if text_format else {"type": "text"},
        temperature=temperature,
        top_p=top_p,
        stream=True,
        extra_body={
            "reasoning_effort": effort,
            "thinking": {"type": "enabled", "clear_thinking": False},
            "tool_stream": True,
        },
        **({"max_tokens": max_output_tokens} if max_output_tokens else {}),
    )
    if hasattr(completion, "__aiter__"):
        parts: list[str] = []
        finish_reason = None
        usage = None
        response_model = model
        try:
            async for chunk in completion:
                usage = getattr(chunk, "usage", None) or usage
                response_model = getattr(chunk, "model", None) or response_model
                choices = getattr(chunk, "choices", None) or []
                if choices:
                    choice = choices[0]
                    content = getattr(getattr(choice, "delta", None), "content", None)
                    if content:
                        parts.append(content)
                        if on_content:
                            on_content(content)
                    finish_reason = getattr(choice, "finish_reason", None) or finish_reason
        finally:
            await completion.close()
        # Thinking deltas are deliberately never read, accumulated or persisted.
        content = "".join(parts)
        return SimpleNamespace(
            status="completed" if content and finish_reason == "stop" else "incomplete",
            output_text=content, finish_reason=finish_reason, usage=usage, model=response_model,
        )
    choices = getattr(completion, "choices", None) or []
    choice = choices[0] if choices else None
    content = getattr(getattr(choice, "message", None), "content", None)
    finish_reason = getattr(choice, "finish_reason", None)
    return SimpleNamespace(
        status="completed" if content and finish_reason in {None, "stop"} else "incomplete",
        output_text=content or "",
        finish_reason=finish_reason,
        usage=getattr(completion, "usage", None),
        model=getattr(completion, "model", None) or model,
    )
