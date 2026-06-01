"""
影分身API服务 - 统计路由
"""
from fastapi import APIRouter, Depends
from app.schemas.models import MemoryStatsResponse
from app.core.dependencies import get_memory_pool

router = APIRouter()


@router.get(
    "/pool",
    response_model=MemoryStatsResponse,
    summary="记忆池统计",
    description="获取记忆池的统计信息",
)
async def get_pool_stats(pool=Depends(get_memory_pool)):
    """获取记忆池统计"""
    stats = pool.get_stats()
    
    # 解析统计信息
    storage_stats = stats.get("storage", {})
    index_stats = stats.get("index", {})
    
    return MemoryStatsResponse(
        total_entries=storage_stats.get("total_entries", 0),
        total_tasks=storage_stats.get("total_tasks", 0),
        entries_by_layer=storage_stats.get("entries_by_layer", {}),
        entries_by_domain=storage_stats.get("entries_by_domain", {}),
        index_size=index_stats.get("size", 0),
        timestamp=stats.get("timestamp", ""),
    )
