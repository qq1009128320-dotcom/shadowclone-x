"""
影分身API服务 - 回流管理路由
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query
from typing import List, Optional
from datetime import datetime

from app.schemas.models import SuccessResponse, ErrorResponse
from app.core.dependencies import get_memory_pool, require_role
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', '..', 'src'))
from reflux.models import RefluxStrategy, RefluxEntry, RefluxTrigger, RefluxStatus
from reflux.policy import RefluxPolicyManager

router = APIRouter()


# ============================================================
# Pydantic 模型
# ============================================================
from pydantic import BaseModel, Field


class RefluxStrategyCreate(BaseModel):
    name: str
    description: str = ""
    source_layer: str = Field(..., pattern="^l[0-2]$")
    target_layer: str = Field(..., pattern="^l[0-2]$")
    confidence_threshold: float = Field(default=0.7, ge=0.0, le=1.0)
    time_window_hours: Optional[int] = None
    min_age_hours: Optional[int] = None
    max_age_hours: Optional[int] = None
    auto_deduplicate: bool = True
    require_primary_source: bool = False


class RefluxStrategyResponse(BaseModel):
    name: str
    description: str
    source_layer: str
    target_layer: str
    confidence_threshold: float
    time_window_hours: Optional[int]
    min_age_hours: Optional[int]
    max_age_hours: Optional[int]
    auto_deduplicate: bool
    require_primary_source: bool
    created_at: Optional[str] = None


class RefluxEntryResponse(BaseModel):
    id: str
    source_id: str
    source_layer: str
    target_layer: str
    content: str
    domain: str
    namespace: str
    source_agent: str
    confidence: float
    trigger: str
    status: str
    created_at: str
    completed_at: Optional[str]
    target_id: Optional[str]


class RefluxTriggerRequest(BaseModel):
    strategy_name: Optional[str] = None
    source_layer: Optional[str] = None
    target_layer: Optional[str] = None
    dry_run: bool = False


# ============================================================
# 路由
# ============================================================

@router.get(
    "/strategies",
    response_model=List[RefluxStrategyResponse],
    summary="列出回流策略",
    description="获取所有已配置的回流策略",
)
async def list_reflux_strategies():
    """列出所有回流策略"""
    policy_manager = RefluxPolicyManager()
    strategies = policy_manager.list_strategies()
    
    return [
        RefluxStrategyResponse(
            name=s.strategy.name,
            description=s.strategy.description,
            source_layer=s.strategy.source_layer,
            target_layer=s.strategy.target_layer,
            confidence_threshold=s.strategy.confidence_threshold,
            time_window_hours=s.strategy.time_window_hours,
            min_age_hours=s.strategy.min_age_hours,
            max_age_hours=s.strategy.max_age_hours,
            auto_deduplicate=s.strategy.auto_deduplicate,
            require_primary_source=s.strategy.require_primary_source,
        )
        for s in strategies
    ]


@router.post(
    "/strategies",
    response_model=RefluxStrategyResponse,
    summary="创建回流策略",
    description="创建新的回流策略配置",
)
async def create_reflux_strategy(
    request: RefluxStrategyCreate,
    agent_id: str = Depends(require_role("commander")),
):
    """创建回流策略"""
    policy_manager = RefluxPolicyManager()
    
    strategy = RefluxStrategy(
        name=request.name,
        description=request.description,
        source_layer=request.source_layer,
        target_layer=request.target_layer,
        confidence_threshold=request.confidence_threshold,
        time_window_hours=request.time_window_hours,
        min_age_hours=request.min_age_hours,
        max_age_hours=request.max_age_hours,
        auto_deduplicate=request.auto_deduplicate,
        require_primary_source=request.require_primary_source,
    )
    
    policy_manager.register(strategy)
    
    return RefluxStrategyResponse(
        name=strategy.name,
        description=strategy.description,
        source_layer=strategy.source_layer,
        target_layer=strategy.target_layer,
        confidence_threshold=strategy.confidence_threshold,
        time_window_hours=strategy.time_window_hours,
        min_age_hours=strategy.min_age_hours,
        max_age_hours=strategy.max_age_hours,
        auto_deduplicate=strategy.auto_deduplicate,
        require_primary_source=strategy.require_primary_source,
    )


@router.delete(
    "/strategies/{strategy_name}",
    response_model=SuccessResponse,
    summary="删除回流策略",
    description="删除指定的回流策略",
)
async def delete_reflux_strategy(
    strategy_name: str,
    agent_id: str = Depends(require_role("commander")),
):
    """删除回流策略"""
    policy_manager = RefluxPolicyManager()
    
    if not policy_manager.unregister(strategy_name):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Strategy '{strategy_name}' not found",
        )
    
    return SuccessResponse(
        success=True,
        message=f"Strategy '{strategy_name}' deleted successfully",
    )


@router.get(
    "/entries",
    response_model=List[RefluxEntryResponse],
    summary="列出回流记录",
    description="获取所有回流记录",
)
async def list_reflux_entries(
    status_filter: Optional[str] = Query(None),
    limit: int = Query(50, le=100),
):
    """列出回流记录"""
    policy_manager = RefluxPolicyManager()
    entries = policy_manager.get_entries(limit=limit)
    
    if status_filter:
        entries = [e for e in entries if e.status.value == status_filter]
    
    return [
        RefluxEntryResponse(
            id=e.id,
            source_id=e.source_id,
            source_layer=e.source_layer,
            target_layer=e.target_layer,
            content=e.content[:200] if len(e.content) > 200 else e.content,
            domain=e.domain,
            namespace=e.namespace,
            source_agent=e.source_agent,
            confidence=e.confidence,
            trigger=e.trigger.value,
            status=e.status.value,
            created_at=e.created_at.isoformat(),
            completed_at=e.completed_at.isoformat() if e.completed_at else None,
            target_id=e.target_id,
        )
        for e in entries
    ]


@router.post(
    "/trigger",
    response_model=SuccessResponse,
    summary="触发回流",
    description="手动触发回流流程",
)
async def trigger_reflux(
    request: RefluxTriggerRequest,
    agent_id: str = Depends(require_role("commander")),
):
    """手动触发回流"""
    policy_manager = RefluxPolicyManager()
    
    try:
        if request.dry_run:
            # 干运行：只预览将要回流的条目
            preview = policy_manager.preview_reflux(
                strategy_name=request.strategy_name,
                source_layer=request.source_layer,
                target_layer=request.target_layer,
            )
            return SuccessResponse(
                success=True,
                message=f"干运行完成，预计回流 {len(preview)} 条记忆",
            )
        else:
            # 实际执行回流
            result = policy_manager.execute_reflux(
                strategy_name=request.strategy_name,
                source_layer=request.source_layer,
                target_layer=request.target_layer,
            )
            return SuccessResponse(
                success=True,
                message=f"回流完成：成功 {result.get('success', 0)} 条，失败 {result.get('failed', 0)} 条",
            )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Reflux failed: {str(e)}",
        )


@router.get(
    "/config",
    response_model=dict,
    summary="获取回流配置",
    description="获取全局回流配置",
)
async def get_reflux_config():
    """获取回流配置"""
    policy_manager = RefluxPolicyManager()
    config = policy_manager.get_config()
    return config


@router.post(
    "/config",
    response_model=SuccessResponse,
    summary="更新回流配置",
    description="更新全局回流配置",
)
async def update_reflux_config(
    request: dict,
    agent_id: str = Depends(require_role("commander")),
):
    """更新回流配置"""
    policy_manager = RefluxPolicyManager()
    policy_manager.update_config(request)
    
    return SuccessResponse(
        success=True,
        message="Reflux config updated successfully",
    )
