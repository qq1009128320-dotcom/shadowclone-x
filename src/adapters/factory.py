"""
影分身Agent记忆协同系统 - 适配器工厂

统一创建和管理各种平台适配器。
"""

from typing import Optional, Dict, Type, Any
from dataclasses import dataclass

from .base import AdapterBase, AdapterConfig, AdapterStatus
from .hermes import HermesAdapter
from .claude import ClaudeAdapter
from .openai import OpenAIAdapter


@dataclass
class AdapterInfo:
    """适配器信息"""
    name: str
    description: str
    adapter_class: Type[AdapterBase]
    required_config: list
    default_model: Optional[str] = None


# 注册的适配器
ADAPTER_REGISTRY: Dict[str, AdapterInfo] = {
    "hermes": AdapterInfo(
        name="hermes",
        description="Hermes Agent 适配器",
        adapter_class=HermesAdapter,
        required_config=["hermes_path"],
        default_model=None,
    ),
    "claude": AdapterInfo(
        name="claude",
        description="Anthropic Claude 适配器",
        adapter_class=ClaudeAdapter,
        required_config=["api_key"],
        default_model="claude-3-5-sonnet-20241022",
    ),
    "openai": AdapterInfo(
        name="openai",
        description="OpenAI API 适配器",
        adapter_class=OpenAIAdapter,
        required_config=["api_key"],
        default_model="gpt-4o",
    ),
}


class AdapterFactory:
    """适配器工厂"""
    
    @classmethod
    def register(cls, name: str, info: AdapterInfo):
        """注册新适配器"""
        ADAPTER_REGISTRY[name] = info
    
    @classmethod
    def list_adapters(cls) -> Dict[str, Dict[str, Any]]:
        """列出所有可用适配器"""
        return {
            name: {
                "name": info.name,
                "description": info.description,
                "required_config": info.required_config,
                "default_model": info.default_model,
            }
            for name, info in ADAPTER_REGISTRY.items()
        }
    
    @classmethod
    def create(
        cls,
        adapter_name: str,
        config: Optional[AdapterConfig] = None,
        **kwargs,
    ) -> AdapterBase:
        """
        创建适配器实例
        
        Args:
            adapter_name: 适配器名称
            config: 适配器配置（可选）
            **kwargs: 额外配置参数
            
        Returns:
            AdapterBase 实例
            
        Raises:
            ValueError: 未知适配器名称
        """
        if adapter_name not in ADAPTER_REGISTRY:
            available = list(ADAPTER_REGISTRY.keys())
            raise ValueError(f"Unknown adapter: {adapter_name}. Available: {available}")
        
        info = ADAPTER_REGISTRY[adapter_name]
        
        # 创建配置
        if config is None:
            config = AdapterConfig(
                adapter_name=adapter_name,
                model=kwargs.get("model", info.default_model),
                api_key=kwargs.get("api_key"),
                api_base=kwargs.get("api_base"),
                timeout=kwargs.get("timeout", 30),
                max_retries=kwargs.get("max_retries", 3),
                metadata=kwargs,
            )
        
        # 创建适配器实例
        adapter = info.adapter_class(config)
        
        return adapter
    
    @classmethod
    async def create_and_connect(
        cls,
        adapter_name: str,
        **kwargs,
    ) -> tuple[AdapterBase, bool]:
        """
        创建并连接适配器
        
        Args:
            adapter_name: 适配器名称
            **kwargs: 配置参数
            
        Returns:
            (adapter, success) 元组
        """
        adapter = cls.create(adapter_name, **kwargs)
        response = await adapter.connect()
        
        if response.success:
            return adapter, True
        else:
            await adapter.disconnect()
            return adapter, False
    
    @classmethod
    def get_adapter_class(cls, adapter_name: str) -> Type[AdapterBase]:
        """获取适配器类"""
        if adapter_name not in ADAPTER_REGISTRY:
            raise ValueError(f"Unknown adapter: {adapter_name}")
        return ADAPTER_REGISTRY[adapter_name].adapter_class


def create_adapter(adapter_name: str, **kwargs) -> AdapterBase:
    """
    便捷函数：创建适配器
    
    Args:
        adapter_name: 适配器名称
        **kwargs: 配置参数
        
    Returns:
        AdapterBase 实例
    """
    return AdapterFactory.create(adapter_name, **kwargs)


def get_available_adapters() -> Dict[str, Dict[str, Any]]:
    """
    便捷函数：获取可用适配器列表
    
    Returns:
        适配器信息字典
    """
    return AdapterFactory.list_adapters()
