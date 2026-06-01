"""
影分身API服务 - 监控路由
"""
from fastapi import APIRouter, Depends
from typing import Dict, Any, List
from datetime import datetime

from app.core.dependencies import get_memory_pool, require_role
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', '..', 'src'))

router = APIRouter()


# ============================================================
# Pydantic 模型
# ============================================================
from pydantic import BaseModel


class SystemHealth(BaseModel):
    status: str
    version: str
    uptime_seconds: float
    timestamp: str


class MemoryPoolMonitor(BaseModel):
    total_entries: int
    total_tasks: int
    entries_by_layer: Dict[str, int]
    entries_by_domain: Dict[str, int]
    index_size_bytes: int
    storage_size_bytes: int
    last_write: str
    last_search: str


class PerformanceMetrics(BaseModel):
    avg_write_latency_ms: float
    avg_search_latency_ms: float
    total_writes: int
    total_searches: int
    error_rate: float


class AdapterMonitor(BaseModel):
    name: str
    status: str
    connected: bool
    latency_ms: float
    message_count: int


class RefluxMonitor(BaseModel):
    pending_count: int
    processing_count: int
    completed_count: int
    failed_count: int
    last_reflux: str


# ============================================================
# 路由
# ============================================================

@router.get(
    "/health",
    response_model=SystemHealth,
    summary="系统健康检查",
    description="获取系统健康状态",
)
async def get_health(
    agent_id: str = Depends(require_role("viewer")),
):
    """系统健康检查"""
    import time
    from config.settings import settings
    
    # 计算运行时间（从应用启动开始）
    if not hasattr(get_health, 'start_time'):
        get_health.start_time = time.time()
    
    uptime = time.time() - get_health.start_time
    
    return SystemHealth(
        status="healthy",
        version=settings.APP_VERSION,
        uptime_seconds=round(uptime, 2),
        timestamp=datetime.utcnow().isoformat(),
    )


@router.get(
    "/pool",
    response_model=MemoryPoolMonitor,
    summary="记忆池监控",
    description="获取记忆池详细监控信息",
)
async def get_pool_monitor(
    pool=Depends(get_memory_pool),
):
    """获取记忆池监控"""
    stats = pool.get_stats()
    storage_stats = stats.get("storage", {})
    index_stats = stats.get("index", {})
    
    return MemoryPoolMonitor(
        total_entries=storage_stats.get("total_entries", 0),
        total_tasks=storage_stats.get("total_tasks", 0),
        entries_by_layer=storage_stats.get("entries_by_layer", {}),
        entries_by_domain=storage_stats.get("entries_by_domain", {}),
        index_size_bytes=index_stats.get("size_bytes", 0),
        storage_size_bytes=storage_stats.get("size_bytes", 0),
        last_write=storage_stats.get("last_write", ""),
        last_search=storage_stats.get("last_search", ""),
    )


@router.get(
    "/performance",
    response_model=PerformanceMetrics,
    summary="性能指标",
    description="获取系统性能指标",
)
async def get_performance(
    pool=Depends(get_memory_pool),
):
    """获取性能指标"""
    perf = pool.get_performance_metrics()
    
    return PerformanceMetrics(
        avg_write_latency_ms=perf.get("avg_write_latency_ms", 0),
        avg_search_latency_ms=perf.get("avg_search_latency_ms", 0),
        total_writes=perf.get("total_writes", 0),
        total_searches=perf.get("total_searches", 0),
        error_rate=perf.get("error_rate", 0),
    )


@router.get(
    "/adapters",
    response_model=List[AdapterMonitor],
    summary="适配器监控",
    description="获取所有适配器状态",
)
async def get_adapter_monitor(
    agent_id: str = Depends(require_role("viewer")),
):
    """获取适配器监控"""
    adapters = []
    # 这里需要实现适配器状态获取
    # 简化版本：返回空列表
    return adapters


@router.get(
    "/reflux",
    response_model=RefluxMonitor,
    summary="回流监控",
    description="获取回流系统状态",
)
async def get_reflux_monitor(
    pool=Depends(get_memory_pool),
):
    """获取回流监控"""
    from reflux.policy import RefluxPolicyManager

    policy_manager = RefluxPolicyManager()
    entries = policy_manager.get_entries(limit=1000)
    
    pending = sum(1 for e in entries if e.status.value == "pending")
    processing = sum(1 for e in entries if e.status.value == "processing")
    completed = sum(1 for e in entries if e.status.value == "completed")
    failed = sum(1 for e in entries if e.status.value == "failed")
    
    last_reflux = ""
    if entries:
        latest = max(entries, key=lambda e: e.created_at)
        last_reflux = latest.created_at.isoformat()
    
    return RefluxMonitor(
        pending_count=pending,
        processing_count=processing,
        completed_count=completed,
        failed_count=failed,
        last_reflux=last_reflux,
    )


@router.get(
    "/dashboard",
    response_model=dict,
    summary="仪表盘总览",
    description="获取仪表盘所需的所有数据",
)
async def get_dashboard(
    pool=Depends(get_memory_pool),
    agent_id: str = Depends(require_role("viewer")),
):
    """获取仪表盘总览"""
    stats = pool.get_stats()
    storage_stats = stats.get("storage", {})
    index_stats = stats.get("index", {})
    perf = pool.get_performance_metrics()
    
    from reflux.policy import RefluxPolicyManager
    policy_manager = RefluxPolicyManager()
    reflux_entries = policy_manager.get_entries(limit=100)
    
    reflux_pending = sum(1 for e in reflux_entries if e.status.value == "pending")
    reflux_completed = sum(1 for e in reflux_entries if e.status.value == "completed")
    reflux_failed = sum(1 for e in reflux_entries if e.status.value == "failed")
    
    return {
        "memory_pool": {
            "total_entries": storage_stats.get("total_entries", 0),
            "total_tasks": storage_stats.get("total_tasks", 0),
            "entries_by_layer": storage_stats.get("entries_by_layer", {}),
            "entries_by_domain": storage_stats.get("entries_by_domain", {}),
            "index_size_bytes": index_stats.get("size_bytes", 0),
        },
        "performance": {
            "avg_write_latency_ms": perf.get("avg_write_latency_ms", 0),
            "avg_search_latency_ms": perf.get("avg_search_latency_ms", 0),
            "total_writes": perf.get("total_writes", 0),
            "total_searches": perf.get("total_searches", 0),
        },
        "reflux": {
            "pending": reflux_pending,
            "completed": reflux_completed,
            "failed": reflux_failed,
        },
        "timestamp": datetime.utcnow().isoformat(),
    }
