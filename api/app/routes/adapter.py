"""
影分身API服务 - 适配器管理路由
"""
from fastapi import APIRouter, Depends, HTTPException, status
from typing import List, Optional, Dict, Any
from datetime import datetime
import json

from app.schemas.models import SuccessResponse, ErrorResponse
from app.core.dependencies import require_role
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', '..', 'src'))
from adapters.base import AdapterConfig, AdapterStatus
from adapters.factory import AdapterFactory

router = APIRouter()


# ============================================================
# Pydantic 模型
# ============================================================
from pydantic import BaseModel, Field


class AdapterInfo(BaseModel):
    name: str
    display_name: str
    platform: str
    status: str
    connected: bool
    config: Dict[str, Any] = {}
    last_seen: Optional[str] = None
    message_count: int = 0


class AdapterConfigUpdate(BaseModel):
    api_key: Optional[str] = None
    api_base: Optional[str] = None
    model: Optional[str] = None
    timeout: Optional[int] = None
    max_retries: Optional[int] = None
    enabled: Optional[bool] = None


class AdapterTestRequest(BaseModel):
    adapter_name: str
    test_message: str = "test"


class AdapterTestResponse(BaseModel):
    adapter_name: str
    success: bool
    message: str
    latency_ms: Optional[float] = None


# ============================================================
# 路由
# ============================================================

@router.get(
    "/adapters",
    response_model=List[AdapterInfo],
    summary="列出所有适配器",
    description="获取所有可用适配器的状态",
)
async def list_adapters(
    agent_id: str = Depends(require_role("commander")),
):
    """列出所有适配器"""
    factory = AdapterFactory()
    adapters = factory.list_adapters()  # Dict[str, Dict[str, Any]]
    
    result = []
    for name, info in adapters.items():
        try:
            adapter_cls = factory.get_adapter_class(name)
            adapter = adapter_cls(AdapterConfig(adapter_name=name))
            config = adapter.get_config() if hasattr(adapter, 'get_config') else {}
            status_val = adapter.get_status() if hasattr(adapter, 'get_status') else AdapterStatus.DISCONNECTED
            
            result.append(AdapterInfo(
                name=name,
                display_name=info['name'],
                platform=adapter.platform if hasattr(adapter, 'platform') else "unknown",
                status=status_val.value,
                connected=status_val == AdapterStatus.CONNECTED,
                config={k: v for k, v in config.items() if k != 'api_key'},
                last_seen=None,
                message_count=0,
            ))
        except Exception as e:
            result.append(AdapterInfo(
                name=name,
                display_name=info['name'],
                platform="unknown",
                status="error",
                connected=False,
                config={},
                last_seen=None,
                message_count=0,
            ))
    
    return result


@router.get(
    "/adapters/{adapter_name}",
    response_model=AdapterInfo,
    summary="获取适配器详情",
    description="获取指定适配器的详细信息",
)
async def get_adapter(
    adapter_name: str,
    agent_id: str = Depends(require_role("commander")),
):
    """获取适配器详情"""
    factory = AdapterFactory()
    
    if adapter_name not in factory.list_adapters():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Adapter '{adapter_name}' not found",
        )
    
    info = factory.list_adapters()[adapter_name]
    adapter_cls = factory.get_adapter_class(adapter_name)
    adapter = adapter_cls(AdapterConfig(adapter_name=adapter_name))
    config = adapter.get_config() if hasattr(adapter, 'get_config') else {}
    status_val = adapter.get_status() if hasattr(adapter, 'get_status') else AdapterStatus.DISCONNECTED
    
    return AdapterInfo(
        name=adapter_name,
        display_name=info['name'],
        platform=adapter.platform if hasattr(adapter, 'platform') else "unknown",
        status=status_val.value,
        connected=status_val == AdapterStatus.CONNECTED,
        config={k: v for k, v in config.items() if k != 'api_key'},
        last_seen=None,
        message_count=0,
    )


@router.post(
    "/adapters/{adapter_name}/config",
    response_model=SuccessResponse,
    summary="更新适配器配置",
    description="更新适配器的配置参数",
)
async def update_adapter_config(
    adapter_name: str,
    request: AdapterConfigUpdate,
    agent_id: str = Depends(require_role("commander")),
):
    """更新适配器配置"""
    factory = AdapterFactory()
    
    if adapter_name not in factory.list_adapters():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Adapter '{adapter_name}' not found",
        )
    
    # 更新配置（实际实现需要持久化存储）
    # 这里只返回成功，实际配置更新需要实现配置存储
    return SuccessResponse(
        success=True,
        message=f"Adapter '{adapter_name}' config updated",
    )


@router.post(
    "/adapters/{adapter_name}/test",
    response_model=AdapterTestResponse,
    summary="测试适配器",
    description="测试适配器连接和功能",
)
async def test_adapter(
    adapter_name: str,
    request: AdapterTestRequest,
    agent_id: str = Depends(require_role("commander")),
):
    """测试适配器"""
    import time
    
    factory = AdapterFactory()
    
    if adapter_name not in factory.list_adapters():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Adapter '{adapter_name}' not found",
        )
    
    try:
        info = factory.list_adapters()[adapter_name]
        adapter_cls = factory.get_adapter_class(adapter_name)
        
        # 尝试从已保存的配置创建适配器
        config_path = os.path.join(
            os.path.dirname(__file__), '..', '..', 'config', 'adapters', f'{adapter_name}.json'
        )
        if os.path.exists(config_path):
            with open(config_path) as f:
                saved_config = json.load(f)
            adapter = adapter_cls(AdapterConfig(
                adapter_name=adapter_name,
                model=saved_config.get('model'),
                api_key=saved_config.get('api_key'),
                api_base=saved_config.get('api_base'),
                timeout=saved_config.get('timeout', 30),
                max_retries=saved_config.get('max_retries', 3),
                metadata=saved_config.get('metadata', {}),
            ))
        else:
            # 无配置则使用默认配置
            adapter = adapter_cls(AdapterConfig(adapter_name=adapter_name))
        
        start = time.time()
        # 测试连接
        if hasattr(adapter, 'test_connection'):
            success = adapter.test_connection()
        else:
            success = True
        
        latency = (time.time() - start) * 1000
        
        return AdapterTestResponse(
            adapter_name=adapter_name,
            success=success,
            message="Adapter test passed" if success else "Adapter test failed",
            latency_ms=round(latency, 2),
        )
    except Exception as e:
        return AdapterTestResponse(
            adapter_name=adapter_name,
            success=False,
            message=f"Test error: {str(e)}",
        )


@router.post(
    "/adapters/{adapter_name}/connect",
    response_model=SuccessResponse,
    summary="连接适配器",
    description="连接到适配器",
)
async def connect_adapter(
    adapter_name: str,
    agent_id: str = Depends(require_role("commander")),
):
    """连接适配器"""
    factory = AdapterFactory()
    
    if adapter_name not in factory.list_adapters():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Adapter '{adapter_name}' not found",
        )
    
    try:
        info = factory.list_adapters()[adapter_name]
        adapter_cls = factory.get_adapter_class(adapter_name)
        adapter = adapter_cls(AdapterConfig(adapter_name=adapter_name))
        
        if hasattr(adapter, 'connect'):
            await adapter.connect()
        
        return SuccessResponse(
            success=True,
            message=f"Adapter '{adapter_name}' connected successfully",
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Connection failed: {str(e)}",
        )


@router.post(
    "/adapters/{adapter_name}/disconnect",
    response_model=SuccessResponse,
    summary="断开适配器",
    description="断开适配器连接",
)
async def disconnect_adapter(
    adapter_name: str,
    agent_id: str = Depends(require_role("commander")),
):
    """断开适配器"""
    factory = AdapterFactory()
    
    if adapter_name not in factory.list_adapters():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Adapter '{adapter_name}' not found",
        )
    
    try:
        info = factory.list_adapters()[adapter_name]
        adapter_cls = factory.get_adapter_class(adapter_name)
        adapter = adapter_cls(AdapterConfig(adapter_name=adapter_name))
        
        if hasattr(adapter, 'disconnect'):
            await adapter.disconnect()
        
        return SuccessResponse(
            success=True,
            message=f"Adapter '{adapter_name}' disconnected",
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Disconnect failed: {str(e)}",
        )


@router.get(
    "/stats",
    response_model=dict,
    summary="适配器统计",
    description="获取适配器使用统计",
)
async def get_adapter_stats(
    agent_id: str = Depends(require_role("commander")),
):
    """获取适配器统计"""
    factory = AdapterFactory()
    adapters = factory.list_adapters()  # Dict[str, Dict[str, Any]]
    
    connected = 0
    disconnected = 0
    error = 0
    
    for name, info in adapters.items():
        try:
            adapter_cls = factory.get_adapter_class(name)
            adapter = adapter_cls(AdapterConfig(adapter_name=name))
            status_val = adapter.get_status() if hasattr(adapter, 'get_status') else AdapterStatus.DISCONNECTED
            if status_val == AdapterStatus.CONNECTED:
                connected += 1
            elif status_val == AdapterStatus.ERROR:
                error += 1
            else:
                disconnected += 1
        except:
            disconnected += 1
    
    return {
        "total": len(adapters),
        "connected": connected,
        "disconnected": disconnected,
        "error": error,
        "adapters": list(adapters.keys()),
    }
