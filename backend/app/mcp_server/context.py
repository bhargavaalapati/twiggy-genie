from contextvars import ContextVar
from app.db.session import AsyncSessionLocal

# Set strictly by Bearer auth middleware; never supplied by the LLM
current_mcp_user_id: ContextVar[str | None] = ContextVar("current_mcp_user_id", default=None)

# Allows pytest to inject an in-memory SQLite session factory cleanly
mcp_session_factory = AsyncSessionLocal