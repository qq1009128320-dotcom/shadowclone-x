"""
影分身Agent记忆协同系统 - 跨平台适配器

核心子模块：
- base: 适配器基类
- hermes: Hermes Agent 适配器
- claude: Claude/Claude Code 适配器
- claude_code: Claude Code CLI 适配器
- openai: OpenAI API 适配器
- codex: OpenAI Codex CLI 适配器
- langchain: LangChain 框架适配器
- langgraph: LangGraph 框架适配器
- autogen: Microsoft AutoGen 框架适配器
- dify: Dify 低代码平台适配器
- cursor: Cursor IDE 适配器
- openclaw: OpenClaw 开源 AI 平台适配器
- openhuman: OpenHuman 行为模拟平台适配器
- factory: 适配器工厂
"""

from .base import (
    AdapterBase, AdapterConfig, AdapterStatus, AdapterResponse,
    MemoryMessage, MemoryContext,
)
from .hermes import HermesAdapter
from .claude import ClaudeAdapter
from .claude_code import ClaudeCodeAdapter
from .openai import OpenAIAdapter
from .codex import CodexAdapter
from .langchain import LangChainAdapter
from .langgraph import LangGraphAdapter
from .autogen import AutoGenAdapter
from .dify import DifyAdapter
from .cursor import CursorAdapter
from .openclaw import OpenClawAdapter
from .openhuman import OpenHumanAdapter
from .codex import CodexAdapter
from .mcp import MCPAdapter
from .factory import AdapterFactory, create_adapter, get_available_adapters

__all__ = [
    "AdapterBase",
    "AdapterConfig",
    "AdapterStatus",
    "AdapterResponse",
    "MemoryMessage",
    "MemoryContext",
    # 已实现的适配器
    "HermesAdapter",
    "ClaudeAdapter",
    "ClaudeCodeAdapter",
    "OpenAIAdapter",
    "CodexAdapter",
    "LangChainAdapter",
    "LangGraphAdapter",
    "AutoGenAdapter",
    "DifyAdapter",
    "CursorAdapter",
    "OpenClawAdapter",
    "OpenHumanAdapter",
    "MCPAdapter",
    # 工厂函数
    "AdapterFactory",
    "create_adapter",
    "get_available_adapters",
]

__version__ = "0.3.0"
