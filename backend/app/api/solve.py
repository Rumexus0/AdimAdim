"""SSE streaming solve endpoint."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db.session import get_db
from app.deps import Caller, get_caller, get_llm_provider
from app.llm.base import LLMProvider
from app.pipeline.solve import solve_stream
from app.schemas.solution import SolveRequest

router = APIRouter(prefix="/v1/solve", tags=["solve"])


@router.post("")
async def solve_endpoint(
    req: SolveRequest,
    caller: Caller = Depends(get_caller),
    db: Session = Depends(get_db),
    provider: LLMProvider = Depends(get_llm_provider),
    settings: Settings = Depends(get_settings),
) -> StreamingResponse:
    gen = solve_stream(
        db=db,
        provider=provider,
        req=req,
        user_id=caller.user_id,
        client_key=caller.client_key,
        settings=settings,
    )
    return StreamingResponse(
        gen,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )
