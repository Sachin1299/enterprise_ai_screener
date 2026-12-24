from datetime import datetime, timezone
from threading import Lock
from typing import Any, Dict, List, Optional
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult

from app.core.config import get_settings
from app.core.logger import get_logger

logger = get_logger("app.core.observability")


class LangfuseV2CallbackHandler(BaseCallbackHandler):
    """
    Lightweight LangChain 1.x / LangGraph callback handler backed directly by the
    official Langfuse v2 REST client (`langfuse<3.0.0`).

    Why custom instead of `langfuse.callback.CallbackHandler`?
      - Self-hosted Langfuse Server v2.92.0 exposes `/api/public/ingestion` (NOT v3 OTel).
      - Built-in `langfuse 2.60.10` callback imports removed LangChain 0.x paths
        (`langchain.callbacks.base`), which fail on LangChain 1.x.
      - Writing against `langchain_core.callbacks.BaseCallbackHandler` keeps both
        modern LangChain/LangGraph 1.x AND Langfuse Server v2 working cleanly.
    """

    def __init__(
        self,
        client: Any,
        trace_name: str = "candidate_screening",
        session_id: Optional[str] = None,
        user_id: Optional[str] = None,
        tags: Optional[List[str]] = None,
    ) -> None:
        super().__init__()
        self._client = client
        self._lock = Lock()
        self._spans: Dict[str, Any] = {}
        self._generations: Dict[str, Any] = {}
        self._trace = self._client.trace(
            name=trace_name,
            session_id=session_id,
            user_id=user_id,
            tags=tags or [],
        )

    def _safe_name(self, serialized: Optional[Dict[str, Any]], fallback: str, **kwargs: Any) -> str:
        if kwargs.get("name"):
            return str(kwargs["name"])
        if serialized:
            return str(serialized.get("name") or serialized.get("id", [fallback])[-1])
        return fallback

    def on_chain_start(
        self,
        serialized: Dict[str, Any],
        inputs: Dict[str, Any],
        *,
        run_id: UUID,
        parent_run_id: Optional[UUID] = None,
        tags: Optional[List[str]] = None,
        **kwargs: Any,
    ) -> None:
        name = self._safe_name(serialized, "chain", **kwargs)
        with self._lock:
            parent = self._spans.get(str(parent_run_id)) if parent_run_id else None
            target = parent if parent is not None else self._trace
            span = target.span(
                name=name,
                input=str(inputs)[:2000],
                start_time=datetime.now(timezone.utc),
            )
            self._spans[str(run_id)] = span

    def on_chain_end(
        self,
        outputs: Dict[str, Any],
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        with self._lock:
            span = self._spans.pop(str(run_id), None)
        if span is not None:
            span.end(output=str(outputs)[:2000], end_time=datetime.now(timezone.utc))

    def on_chain_error(
        self,
        error: BaseException,
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        with self._lock:
            span = self._spans.pop(str(run_id), None)
        if span is not None:
            span.end(
                level="ERROR",
                status_message=str(error),
                end_time=datetime.now(timezone.utc),
            )

    def on_chat_model_start(
        self,
        serialized: Dict[str, Any],
        messages: List[List[Any]],
        *,
        run_id: UUID,
        parent_run_id: Optional[UUID] = None,
        **kwargs: Any,
    ) -> None:
        model_name = (
            (kwargs.get("invocation_params") or {}).get("model")
            or (serialized or {}).get("kwargs", {}).get("model")
            or get_settings().gemini_model
        )
        prompt_preview = str([[getattr(m, "content", str(m)) for m in batch] for batch in messages])[:4000]
        with self._lock:
            parent = self._spans.get(str(parent_run_id)) if parent_run_id else None
            target = parent if parent is not None else self._trace
            gen = target.generation(
                name=self._safe_name(serialized, "gemini_call", **kwargs),
                model=str(model_name),
                input=prompt_preview,
                start_time=datetime.now(timezone.utc),
            )
            self._generations[str(run_id)] = gen

    def on_llm_end(
        self,
        response: LLMResult,
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        with self._lock:
            gen = self._generations.pop(str(run_id), None)
        if gen is None:
            return

        output_text = ""
        usage = None
        if response.generations and response.generations[0]:
            first = response.generations[0][0]
            output_text = getattr(first, "text", str(first))[:4000]
            msg = getattr(first, "message", None)
            usage_meta = getattr(msg, "usage_metadata", None) if msg else None
            if usage_meta:
                usage = {
                    "input": usage_meta.get("input_tokens"),
                    "output": usage_meta.get("output_tokens"),
                    "total": usage_meta.get("total_tokens"),
                }

        gen.end(
            output=output_text,
            usage=usage,
            end_time=datetime.now(timezone.utc),
        )

    def on_llm_error(
        self,
        error: BaseException,
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        with self._lock:
            gen = self._generations.pop(str(run_id), None)
        if gen is not None:
            gen.end(
                level="ERROR",
                status_message=str(error),
                end_time=datetime.now(timezone.utc),
            )

    def log_score(
        self,
        name: str,
        value: float,
        comment: Optional[str] = None,
    ) -> None:
        """Attaches a numeric evaluation score directly to this Langfuse trace."""
        try:
            self._trace.score(name=name, value=float(value), comment=comment)
        except Exception as exc:
            logger.warning(f"Failed to log Langfuse score '{name}': {exc}")

    def flush(self) -> None:
        try:
            self._client.flush()
        except Exception as exc:
            logger.warning(f"Failed to flush Langfuse client: {exc}")


def _create_langfuse_client() -> Any:
    from langfuse import Langfuse

    settings = get_settings()
    return Langfuse(
        public_key=settings.langfuse_public_key,
        secret_key=settings.langfuse_secret_key,
        host=settings.langfuse_host,
    )


def get_langfuse_callbacks(
    session_id: Optional[str] = None,
    user_id: Optional[str] = None,
    tags: Optional[List[str]] = None,
) -> List[Any]:
    """
    Returns a list containing our LangfuseV2CallbackHandler when credentials
    are configured, or an empty list otherwise (graceful degradation).
    """
    settings = get_settings()
    if not settings.has_langfuse:
        logger.debug("Langfuse keys not configured; tracing disabled.")
        return []

    try:
        client = _create_langfuse_client()
        handler = LangfuseV2CallbackHandler(
            client=client,
            session_id=session_id,
            user_id=user_id,
            tags=tags or [],
        )
        logger.info(
            "Langfuse callback handler initialized (v2 REST client)",
            extra={
                "session_id": session_id,
                "user_id": user_id,
                "tags": tags or [],
            },
        )
        return [handler]
    except Exception as exc:
        logger.warning(f"Failed to initialize Langfuse callback handler: {exc}")
        return []


def log_screening_scores(callbacks: List[Any], result: Any) -> None:
    """
    Logs screening score metrics (`overall_match_score`, `skills_score`,
    `experience_score`, `domain_score`) to any active Langfuse callback handlers.
    """
    for cb in callbacks:
        if not hasattr(cb, "log_score"):
            continue
        cb.log_score(
            name="overall_match_score",
            value=result.overall_match_score,
            comment=f"{result.recommended_action.value} | {result.action_justification}",
        )
        if result.score_breakdown is not None:
            cb.log_score(name="skills_score", value=result.score_breakdown.skills_score)
            cb.log_score(name="experience_score", value=result.score_breakdown.experience_score)
            cb.log_score(name="domain_score", value=result.score_breakdown.domain_score)


def flush_langfuse() -> None:
    """
    Flushes buffered Langfuse trace events before shutdown.
    Safe no-op when Langfuse is disabled.
    """
    settings = get_settings()
    if not settings.has_langfuse:
        return

    try:
        _create_langfuse_client().flush()
    except Exception as exc:
        logger.warning(f"Failed to flush Langfuse client: {exc}")
