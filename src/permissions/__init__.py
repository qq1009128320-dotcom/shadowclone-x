"""
影分身Agent记忆协同系统 - 权限模块

核心子模块：
- manager: 权限控制系统
- namespace_manager: 命名空间管理器
- conflict_resolver: 冲突解决机制
"""

from .manager import PermissionSystem, PermissionLevel, AgentRole, create_permission_system
from .namespace_manager import NamespaceManager, Namespace, NamespaceType, create_namespace_manager
from .conflict_resolver import ConflictResolver, Conflict, ConflictStrategy, create_conflict_resolver

__all__ = [
    "PermissionSystem",
    "PermissionLevel",
    "AgentRole",
    "create_permission_system",
    "NamespaceManager",
    "Namespace",
    "NamespaceType",
    "create_namespace_manager",
    "ConflictResolver",
    "Conflict",
    "ConflictStrategy",
    "create_conflict_resolver",
]

__version__ = "0.1.0"
