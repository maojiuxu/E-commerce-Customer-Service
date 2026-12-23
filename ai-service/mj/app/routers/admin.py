from typing import Any

from fastapi import APIRouter, UploadFile

from mj.app.dependencies import AdminInfoRole, AdminServiceDep

router = APIRouter(prefix="/api/v1", tags=["AI Service的管理端路由"])

@router.post("/knowledeg/upload")
async def upload_knowledge_endpoint(
        _: AdminInfoRole,
        service: AdminServiceDep,
        file: UploadFile
) -> dict[str, Any]:
    chunks = await service.upload_knowledge(file)

    return {"file_name": file.filename, "chunks": chunks}

@router.get("/knowledge")
async def search_knowledge_endpoint(
        _: AdminInfoRole,
        service: AdminServiceDep,
) -> list[dict[str, Any]]:
    return await service.search_knowledge()


@router.get("/admin/metrics")
async def get_metrics_endpoint(
        _: AdminInfoRole,
        service: AdminServiceDep,
) -> dict[str, Any]:
    return await service.get_metrics()

@router.get("/runs")
async def get_runs_endpoint(
        _: AdminInfoRole,
        service: AdminServiceDep,
) -> list[dict[str, Any]]:
    return await service.get_runs()

@router.get("/runs/{trace_id}")
async def get_run_endpoint(
        trace_id: str,
        _: AdminInfoRole,
        service: AdminServiceDep
) -> dict[str, Any]:
    return await  service.get_run(trace_id)





