"""
影分身Agent记忆协同系统 - 跨平台适配器

核心子模块：
- base: 适配器基类
- hermes: Hermes Agent 适配器
- claude: Claude/Claude Code 适配器
- openai: OpenAI API 适配器
- factory: 适配器工厂
"""

from .base import (
    AdapterBase, AdapterConfig, AdapterStatus, AdapterResponse,
    MemoryMessage, MemoryContext,
)
from .hermes import HermesAdapter
from .claude import ClaudeAdapter
from .openai import OpenAIAdapter
from .factory import AdapterFactory, create_adapter, get_available_adapters

__all__ = [
    "AdapterBase",
    "AdapterConfig",
    "AdapterStatus",
    "AdapterResponse",
    "MemoryMessage",
    "MemoryContext",
    "HermesAdapter",
    "ClaudeAdapter",
    "OpenAIAdapter",
    "AdapterFactory",
    "create_adapter",
    "get_available_adapters",
]

__version__ = "0.1.0"
