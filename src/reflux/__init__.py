"""
影分身 Agent 记忆协同系统 - 记忆回流模块

记忆回流是影分身系统的核心机制之一，负责将 L2 任务记忆自动沉淀到 L1/L0 层。

回流策略：
1. L2 → L1: 任务完成后的领域知识沉淀
2. L1 → L0: 跨领域通用知识的提炼
3. 触发条件：任务完成、置信度达标、时间窗口、手动触发

设计原则：
- 渐进式回流：L2→L1→L0 逐级沉淀
- 置信度门槛：只有高置信度记忆才回流
- 去重机制：避免重复记忆
- 可配置策略：支持自定义回流规则
"""

from .models import RefluxEntry, RefluxStrategy, RefluxConfig
from .engine import RefluxEngine
from .scheduler import RefluxScheduler
from .policy import RefluxPolicyManager, StrategyRegistration

__all__ = [
    "RefluxEntry",
    "RefluxStrategy", 
    "RefluxConfig",
    "RefluxEngine",
    "RefluxScheduler",
    "RefluxPolicyManager",
]

__version__ = "0.1.0"
