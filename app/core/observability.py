import os
from typing import Any, List, Optional

from app.core.config import get_settings
from app.core.logger import get_logger

logger = get_logger("app.core.observability")


def get_langfuse_callbacks(
    session_id: Optional[str] = None,
    user_id: Optional[str] = None,
    tags: Optional[List[str]] = None,
) -> List[Any]:
    """
    Returns a list containing a Langfuse LangChain/LangGraph CallbackHandler
    when Langfuse credentials are configured, or an empty list otherwise.

    Why return a list instead of a single handler or None?
      - Fits directly into LangGraph's `config={"callbacks": callbacks}` contract.
      - Graceful degradation: local dev and CI tests run with zero errors even
        when LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY are absent.
    """
    settings = get_settings()
    if not settings.has_langfuse:
        logger.debug("Langfuse keys not configured; tracing disabled.")
        return []

    # Langfuse v5 reads credentials from environment variables automatically.
    os.environ.setdefault("LANGFUSE_PUBLIC_KEY", settings.langfuse_public_key or "")
    os.environ.setdefault("LANGFUSE_SECRET_KEY", settings.langfuse_secret_key or "")
    os.environ.setdefault("LANGFUSE_HOST", settings.langfuse_host)

    try:
        from langfuse import Langfuse
        from langfuse.langchain import CallbackHandler

        # Langfuse v5 requires initializing the client before creating CallbackHandler.
        Langfuse(
            public_key=settings.langfuse_public_key,
            secret_key=settings.langfuse_secret_key,
            host=settings.langfuse_host,
            environment=settings.app_env,
        )
        handler = CallbackHandler(public_key=settings.langfuse_public_key)
        logger.info(
            "Langfuse callback handler initialized",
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


def flush_langfuse() -> None:
    """
    Flushes buffered Langfuse trace events before shutdown or end of short-lived scripts.
    Safe no-op when Langfuse is disabled.
    """
    settings = get_settings()
    if not settings.has_langfuse:
        return

    try:
        from langfuse import get_client

        get_client().flush()
    except Exception as exc:
        logger.warning(f"Failed to flush Langfuse client: {exc}")
