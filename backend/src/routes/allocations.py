from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from src.repositories.returns import (
    PoolContendedError, PoolExhaustedError, get_allocation, list_allocations, open_allocation,
)
from src.schemas.returns import AllocationCreate
from src.security.access import Actor, actor, can_write


router = APIRouter(prefix="/api/allocations", tags=["allocations"])


@router.get("", dependencies=[Depends(actor)])
def index(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
    return {"items": list_allocations(limit, offset), "limit": limit, "offset": offset}


@router.post("", status_code=201)
def open(body: AllocationCreate, current: Actor = Depends(can_write)):
    try:
        return open_allocation(body.label, body.count, current.email)
    except PoolExhaustedError as error:
        raise HTTPException(409, f"Released numbers are insufficient: {error}") from error
    except PoolContendedError as error:
        raise HTTPException(409, f"Number pool changed concurrently, retry: {error}") from error


@router.get("/{allocation_id}", dependencies=[Depends(actor)])
def detail(allocation_id: UUID):
    value = get_allocation(str(allocation_id))
    if value is None:
        raise HTTPException(404, "Allocation not found")
    return value
