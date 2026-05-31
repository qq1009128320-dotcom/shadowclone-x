"""
影分身Agent记忆协同系统 - 命名空间管理器

命名空间用于隔离不同Agent、不同任务、不同项目的记忆，防止职责混乱。

命名空间格式：
- agent-{agent_id}: Agent私有命名空间
- task-{task_id}: 任务私有命名空间
- domain-{domain}: 领域共享命名空间
- project-{project_id}: 项目共享命名空间
"""

import re
from typing import Optional, Set, List, Tuple, Dict
from dataclasses import dataclass
from enum import Enum


class NamespaceType(Enum):
    """命名空间类型"""
    AGENT = "agent"
    TASK = "task"
    DOMAIN = "domain"
    PROJECT = "project"
    SYSTEM = "system"
    PUBLIC = "public"


@dataclass
class Namespace:
    """命名空间定义"""
    name: str
    ns_type: NamespaceType
    owner: str  # 所属Agent/任务/项目ID
    is_shared: bool = False
    description: str = ""
    
    @classmethod
    def parse(cls, namespace: str) -> Tuple[NamespaceType, str]:
        """解析命名空间字符串"""
        if namespace == "public":
            return NamespaceType.PUBLIC, "public"
        if namespace == "system":
            return NamespaceType.SYSTEM, "system"
        
        parts = namespace.split("-", 1)
        if len(parts) == 2:
            ns_type_str, owner = parts
            try:
                ns_type = NamespaceType(ns_type_str)
                return ns_type, owner
            except ValueError:
                pass
        
        # 默认视为agent命名空间
        return NamespaceType.AGENT, namespace
    
    @classmethod
    def create(cls, ns_type: NamespaceType, owner: str, 
               is_shared: bool = False, description: str = "") -> "Namespace":
        """创建命名空间"""
        if ns_type in (NamespaceType.PUBLIC, NamespaceType.SYSTEM):
            name = ns_type.value
        else:
            name = f"{ns_type.value}-{owner}"
        
        return cls(
            name=name,
            ns_type=ns_type,
            owner=owner,
            is_shared=is_shared,
            description=description,
        )


class NamespaceManager:
    """命名空间管理器"""
    
    # 命名空间模式
    PATTERNS = {
        NamespaceType.AGENT: re.compile(r"^agent-(.+)$"),
        NamespaceType.TASK: re.compile(r"^task-(.+)$"),
        NamespaceType.DOMAIN: re.compile(r"^domain-(.+)$"),
        NamespaceType.PROJECT: re.compile(r"^project-(.+)$"),
    }
    
    def __init__(self):
        """初始化命名空间管理器"""
        self._namespaces: Dict[str, Namespace] = {}
        self._agent_namespaces: Dict[str, Set[str]] = {}  # agent_id -> 命名空间集合
        self._init_system_namespaces()
    
    def _init_system_namespaces(self):
        """初始化系统命名空间"""
        # 公共命名空间
        self.register(Namespace.create(NamespaceType.PUBLIC, "public", is_shared=True))
        # 系统命名空间
        self.register(Namespace.create(NamespaceType.SYSTEM, "system", is_shared=True))
    
    def register(self, namespace: Namespace) -> Namespace:
        """注册命名空间"""
        self._namespaces[namespace.name] = namespace
        
        # 记录Agent的命名空间
        if namespace.ns_type == NamespaceType.AGENT:
            agent_id = namespace.owner
            if agent_id not in self._agent_namespaces:
                self._agent_namespaces[agent_id] = set()
            self._agent_namespaces[agent_id].add(namespace.name)
        
        return namespace
    
    def get(self, namespace: str) -> Optional[Namespace]:
        """获取命名空间"""
        if namespace in self._namespaces:
            return self._namespaces[namespace]
        
        # 动态解析
        ns_type, owner = Namespace.parse(namespace)
        return Namespace.create(ns_type, owner)
    
    def is_valid(self, namespace: str) -> bool:
        """检查命名空间是否有效"""
        if namespace in self._namespaces:
            return True
        
        ns_type, owner = Namespace.parse(namespace)
        
        # 验证格式
        if ns_type in self.PATTERNS:
            return bool(self.PATTERNS[ns_type].match(namespace))
        
        return False
    
    def get_agent_namespace(self, agent_id: str) -> str:
        """获取Agent的默认命名空间"""
        return f"agent-{agent_id}"
    
    def get_task_namespace(self, task_id: str) -> str:
        """获取任务的命名空间"""
        return f"task-{task_id}"
    
    def get_project_namespace(self, project_id: str) -> str:
        """获取项目的命名空间"""
        return f"project-{project_id}"
    
    def can_access(self, agent_id: str, namespace: str) -> bool:
        """
        检查Agent是否可以访问某命名空间
        
        访问规则：
        - public/system: 所有Agent可访问
        - agent-{id}: 仅该Agent可访问
        - task-{id}: 创建任务的Agent可访问
        - domain-{domain}: 拥有该领域权限的Agent可访问
        - project-{id}: 项目成员可访问
        """
        ns = self.get(namespace)
        if not ns:
            return False
        
        if ns.ns_type in (NamespaceType.PUBLIC, NamespaceType.SYSTEM):
            return True
        
        if ns.ns_type == NamespaceType.AGENT:
            # agent-{agent_id} 命名空间，owner 是去掉前缀后的部分
            # 传入的 agent_id 可能是 "agent-001" 或 "001"
            # 需要兼容两种情况
            expected_owner = agent_id
            if agent_id.startswith("agent-"):
                expected_owner = agent_id  # 传入的就是完整格式
            # 比较：ns.owner == "001", agent_id == "agent-001"
            # 或者：ns.owner == "001", agent_id == "001"
            if ns.owner == agent_id:
                return True
            if ns.owner == agent_id.replace("agent-", "", 1):
                return True
            if f"agent-{ns.owner}" == agent_id:
                return True
            return False
        
        if ns.ns_type == NamespaceType.TASK:
            # 任务命名空间仅任务创建者可访问
            return ns.owner.startswith(agent_id)
        
        if ns.ns_type == NamespaceType.DOMAIN:
            # 领域命名空间需权限检查（由PermissionSystem处理）
            return True  # 占位符，实际由权限系统检查
        
        if ns.ns_type == NamespaceType.PROJECT:
            # 项目命名空间需项目成员检查
            return True  # 占位符
        
        return False
    
    def get_accessible_namespaces(self, agent_id: str) -> Set[str]:
        """获取Agent可访问的所有命名空间"""
        accessible = {"public", "system"}
        
        # Agent私有命名空间
        if agent_id in self._agent_namespaces:
            accessible |= self._agent_namespaces[agent_id]
        
        # Agent命名空间
        accessible.add(f"agent-{agent_id}")
        
        return accessible
    
    def list_namespaces(self) -> List[Dict]:
        """列出所有命名空间"""
        return [
            {
                "name": ns.name,
                "type": ns.ns_type.value,
                "owner": ns.owner,
                "shared": ns.is_shared,
            }
            for ns in self._namespaces.values()
        ]
    
    def create_task_namespace(self, agent_id: str, task_id: str) -> str:
        """为任务创建命名空间"""
        namespace = self.get_task_namespace(task_id)
        self.register(Namespace.create(NamespaceType.TASK, task_id))
        return namespace


# ============================================================
# 便捷函数
# ============================================================

def create_namespace_manager() -> NamespaceManager:
    """创建命名空间管理器实例"""
    return NamespaceManager()
