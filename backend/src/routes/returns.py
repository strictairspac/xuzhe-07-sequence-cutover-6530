from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from src.repositories.returns import (
    NumbersOutOfRangeError, RangeOverlapError, create_return, get_return, list_returns,
    submit_usage,
)
from src.schemas.returns import ReturnCreate, SubmissionCreate
from src.security.access import Actor, actor, can_write


router = APIRouter(prefix="/api/returns", tags=["returns"])


@router.get("", dependencies=[Depends(actor)])
def index(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
    return {"items": list_returns(limit, offset), "limit": limit, "offset": offset}


@router.post("", status_code=201)
def register(body: ReturnCreate, response: Response, current: Actor = Depends(can_write)):
    try:
        row, created = create_return(body.handheld, body.first, body.last, current.email)
    except RangeOverlapError as error:
        raise HTTPException(409, f"Returned range overlaps an existing one: {error}") from error
    if not created:
        response.status_code = 200
    return {**row, "created": created}


def require_return(range_id: UUID):
    value = get_return(str(range_id))
    if value is None:
        raise HTTPException(404, "Returned range not found")
    return value


@router.get("/{range_id}", dependencies=[Depends(actor)])
def detail(range_id: UUID):
    return require_return(range_id)


@router.post("/{range_id}/submissions", status_code=201)
def submit(range_id: UUID, body: SubmissionCreate, response: Response,
           current: Actor = Depends(can_write)):
    try:
        result = submit_usage(str(range_id), body.source, body.batch_no, body.numbers,
                              current.email)
    except NumbersOutOfRangeError as error:
        raise HTTPException(422, str(error)) from error
    if result is None:
        raise HTTPException(404, "Returned range not found")
    if result["duplicate"]:
        response.status_code = 200
    return result
