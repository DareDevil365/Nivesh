"""The app's own calls and how they turned out."""
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from routers.signals import _run
from services import call_record

router = APIRouter(prefix="/api/record", tags=["record"])


@router.get("")
def record():
    return _run(call_record.get_record)


@router.get("/export")
def export():
    return JSONResponse(call_record.export(), headers={"Content-Disposition": "attachment; filename=nivesh-record.json"})


@router.post("/visit/{page}")
def visit(page: str):
    try:
        call_record.visit(page)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    return {"saved": True}
