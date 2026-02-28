from .lectures import router as lectures_router
from .rag import router as rag_router
from .system import router as system_router
from .transcripts import router as transcripts_router

__all__ = ["lectures_router", "transcripts_router", "rag_router", "system_router"]
