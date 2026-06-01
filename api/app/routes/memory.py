"""
影分身API服务 - 记忆路由
"""
from fastapi import APIRouter, Depends, HTTPException, status
from typing import List

from app.schemas.models import (
    MemoryEntryCreate,
    MemoryEntryResponse,
    MemorySearchRequest,
    MemorySearchResponse,
    SuccessResponse,
    ErrorResponse,
)
from app.core.dependencies import (
    get_memory_pool,
    check_read_permission,
    check_write_permission,
    check_delete_permission,
    get_current_agent,
    convert_layer,
)
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', '..', 'src'))
from memory_pool.storage import MemoryNotFoundError

router = APIRouter()


@router.post(
    "/",
    response_model=MemoryEntryResponse,
    summary="写入记忆",
    description="写入新的记忆条目到记忆池",
    responses={
        200: {"model": MemoryEntryResponse, "description": "写入成功"},
        400: {"model": ErrorResponse, "description": "请求参数错误"},
        403: {"model": ErrorResponse, "description": "权限不足"},
    },
)
async def create_memory(
    entry: MemoryEntryCreate,
    agent_id: str = Depends(check_write_permission),
    pool=Depends(get_memory_pool),
):
    """写入记忆条目"""
    try:
        # 转换层级
        layer = convert_layer(entry.layer)
        
        # 写入记忆池
        result = pool.write(
            content=entry.content,
            layer=layer,
            domain=entry.domain,
            namespace=entry.namespace,
            source_agent=entry.source_agent,
            tags=entry.tags,
            confidence=entry.confidence,
            metadata=entry.metadata,
        )
        
        return MemoryEntryResponse(
            id=result.id,
            content=result.content,
            layer=entry.layer,
            domain=result.domain,
            namespace=result.namespace,
            source_agent=result.source_agent,
            tags=result.tags,
            confidence=result.confidence,
            metadata=result.metadata,
            timestamp=result.timestamp,
            
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to write memory: {str(e)}",
        )


@router.get(
    "/{entry_id}",
    response_model=MemoryEntryResponse,
    summary="获取记忆",
    description="根据ID获取记忆条目",
    responses={
        200: {"model": MemoryEntryResponse, "description": "获取成功"},
        404: {"model": ErrorResponse, "description": "记忆不存在"},
        403: {"model": ErrorResponse, "description": "权限不足"},
    },
)
async def get_memory(
    entry_id: str,
    agent_id: str = Depends(check_read_permission),
    pool=Depends(get_memory_pool),
):
    """获取记忆条目"""
    try:
        entry = pool.get(entry_id)
        return MemoryEntryResponse(
            id=entry.id,
            content=entry.content,
            layer=entry.layer,
            domain=entry.domain,
            namespace=entry.namespace,
            source_agent=entry.source_agent,
            tags=entry.tags,
            confidence=entry.confidence,
            metadata=entry.metadata,
            timestamp=entry.timestamp,
            
        )
    except MemoryNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Memory entry '{entry_id}' not found",
        )


@router.post(
    "/search",
    response_model=MemorySearchResponse,
    summary="搜索记忆",
    description="根据查询条件搜索记忆条目",
    responses={
        200: {"model": MemorySearchResponse, "description": "搜索成功"},
    },
)
async def search_memory(
    request: MemorySearchRequest,
    agent_id: str = Depends(check_read_permission),
    pool=Depends(get_memory_pool),
):
    """搜索记忆条目"""
    try:
        # 转换层级
        layer = convert_layer(request.layer) if request.layer else None
        
        # 执行搜索
        results = pool.search(
            query=request.query,
            layer=layer,
            domain=request.domain,
            namespace=request.namespace,
            source_agent=request.source_agent,
            top_k=request.top_k,
            use_vector=request.use_vector,
            min_confidence=request.min_confidence,
        )
        
        # 构建响应
        entries = []
        for entry in results:
            entries.append(MemoryEntryResponse(
                id=entry.id,
                content=entry.content,
                layer=entry.layer,
                domain=entry.domain,
                namespace=entry.namespace,
                source_agent=entry.source_agent,
                tags=entry.tags,
                confidence=entry.confidence,
                metadata=entry.metadata,
                timestamp=entry.timestamp,
                
            ))
        
        return MemorySearchResponse(
            results=entries,
            total=len(entries),
            query=request.query,
            search_type="vector" if request.use_vector else "keyword",
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Search failed: {str(e)}",
        )


@router.delete(
    "/{entry_id}",
    response_model=SuccessResponse,
    summary="删除记忆",
    description="删除记忆条目",
    responses={
        200: {"model": SuccessResponse, "description": "删除成功"},
        404: {"model": ErrorResponse, "description": "记忆不存在"},
        403: {"model": ErrorResponse, "description": "权限不足"},
    },
)
async def delete_memory(
    entry_id: str,
    agent_id: str = Depends(check_delete_permission),
    pool=Depends(get_memory_pool),
):
    """删除记忆条目"""
    try:
        result = pool.delete(entry_id)
        if not result:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Memory entry '{entry_id}' not found",
            )
        return SuccessResponse(
            success=True,
            message=f"Memory entry '{entry_id}' deleted successfully",
        )
    except MemoryNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Memory entry '{entry_id}' not found",
        )


@router.post(
    "/batch",
    response_model=List[MemoryEntryResponse],
    summary="批量写入",
    description="批量写入多个记忆条目",
)
async def batch_create_memory(
    entries: List[MemoryEntryCreate],
    agent_id: str = Depends(check_write_permission),
    pool=Depends(get_memory_pool),
):
    """批量写入记忆条目"""
    try:
        # 转换为字典格式
        entry_dicts = []
        for e in entries:
            entry_dicts.append({
                "content": e.content,
                "layer": e.layer.value,
                "domain": e.domain,
                "namespace": e.namespace,
                "source_agent": e.source_agent,
                "tags": e.tags,
                "confidence": e.confidence,
                "metadata": e.metadata,
            })
        
        # 批量写入
        results = pool.write_batch(entry_dicts)
        
        return [
            MemoryEntryResponse(
                id=r.id,
                content=r.content,
                layer=r.layer,
                domain=r.domain,
                namespace=r.namespace,
                source_agent=r.source_agent,
                tags=r.tags,
                confidence=r.confidence,
                metadata=r.metadata,
                timestamp=r.timestamp,
            )
            for r in results
        ]
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Batch write failed: {str(e)}",
        )
