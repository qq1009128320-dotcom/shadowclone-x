"""
影分身Agent记忆协同系统 - 权限控制系统

核心功能：
- Agent角色定义（roles, domains, permissions）
- 读/写权限检查
- 层级权限策略（L0全局只读，L1领域授权，L2私有隔离）
"""

from enum import Enum
from typing import Set, Dict, Optional, List
from dataclasses import dataclass, field
import json


class PermissionLevel(Enum):
    """权限级别"""
    NONE = 0
    READ = 1
    WRITE = 2
    ADMIN = 3


@dataclass
class AgentRole:
    """Agent角色定义"""
    agent_id: str
    roles: Set[str] = field(default_factory=set)  # e.g., {"finance", "customer", "commander"}
    domains: Set[str] = field(default_factory=set)  # 可访问的领域
    permissions: Dict[str, PermissionLevel] = field(default_factory=dict)
    
    def has_role(self, role: str) -> bool:
        """检查是否拥有某角色"""
        return role in self.roles
    
    def has_domain(self, domain: str) -> bool:
        """检查是否可访问某领域"""
        return domain in self.domains
    
    def get_permission(self, domain: str) -> PermissionLevel:
        """获取某领域的权限级别"""
        return self.permissions.get(domain, PermissionLevel.NONE)
    
    def is_commander(self) -> bool:
        """是否为指挥官"""
        return self.has_role("commander")
    
    def to_dict(self) -> Dict:
        return {
            "agent_id": self.agent_id,
            "roles": list(self.roles),
            "domains": list(self.domains),
            "permissions": {k: v.value for k, v in self.permissions.items()},
        }
    
    @classmethod
    def from_dict(cls, data: Dict) -> "AgentRole":
        return cls(
            agent_id=data["agent_id"],
            roles=set(data.get("roles", [])),
            domains=set(data.get("domains", [])),
            permissions={
                k: PermissionLevel(v) for k, v in data.get("permissions", {}).items()
            },
        )


class PermissionSystem:
    """权限控制系统"""
    
    # 默认角色定义
    DEFAULT_ROLES = {
        "commander": {"domains": {"*"}, "permissions": {"*": PermissionLevel.ADMIN}},
        "finance": {"domains": {"finance"}, "permissions": {"finance": PermissionLevel.WRITE}},
        "customer": {"domains": {"customer"}, "permissions": {"customer": PermissionLevel.WRITE}},
        "analyst": {"domains": {"finance", "customer"}, "permissions": {
            "finance": PermissionLevel.READ,
            "customer": PermissionLevel.READ,
        }},
        "viewer": {"domains": set(), "permissions": {}},
    }
    
    def __init__(self):
        """初始化权限系统"""
        self._agent_roles: Dict[str, AgentRole] = {}
        self._init_default_roles()
    
    def _init_default_roles(self):
        """初始化默认角色"""
        for role_name, config in self.DEFAULT_ROLES.items():
            role = AgentRole(
                agent_id=f"role-{role_name}",
                roles={role_name},
                domains=config["domains"],
                permissions={
                    k: PermissionLevel(v) if isinstance(v, int) else v
                    for k, v in config["permissions"].items()
                },
            )
            self._agent_roles[role.agent_id] = role
    
    def register_agent(self, agent_id: str, roles: Optional[Set[str]] = None,
                       domains: Optional[Set[str]] = None,
                       permissions: Optional[Dict[str, PermissionLevel]] = None) -> AgentRole:
        """
        注册新Agent
        
        Args:
            agent_id: Agent唯一标识
            roles: Agent拥有的角色
            domains: Agent可访问的领域
            permissions: Agent在各领域的权限
            
        Returns:
            注册的AgentRole
        """
        if agent_id in self._agent_roles:
            return self._agent_roles[agent_id]
        
        role = AgentRole(
            agent_id=agent_id,
            roles=roles or set(),
            domains=domains or set(),
            permissions=permissions or {},
        )
        
        # 如果指定了预设角色，继承其配置
        for preset_role in role.roles:
            if preset_role in self.DEFAULT_ROLES:
                config = self.DEFAULT_ROLES[preset_role]
                role.domains |= config["domains"]
                for k, v in config["permissions"].items():
                    if k not in role.permissions:
                        role.permissions[k] = v if isinstance(v, PermissionLevel) else PermissionLevel(v)
        
        self._agent_roles[agent_id] = role
        return role
    
    def get_agent_role(self, agent_id: str) -> Optional[AgentRole]:
        """获取Agent角色"""
        return self._agent_roles.get(agent_id)
    
    def check_read_permission(self, agent_id: str, domain: str, layer: str) -> bool:
        """
        检查读权限
        
        权限策略：
        - L0全局层：所有已注册Agent可读（未注册拒绝）
        - L1领域层：检查domain权限
        - L2任务层：仅所属Agent可见
        """
        role = self._agent_roles.get(agent_id)
        if not role:
            return False
        
        if layer == "l0":
            # L0全局层：所有已注册Agent可读
            return True
        
        if layer == "l1":
            # L1领域层：检查domain权限
            if domain == "*":
                return True
            if role.is_commander():
                return True
            return role.has_domain(domain)
        
        elif layer == "l2":
            # L2任务层：仅所属Agent可见（通过namespace隔离）
            # commander可以访问所有L2
            if role.is_commander():
                return True
            # L2隔离：domain参数应等于agent_id（如agent-001）
            return domain == agent_id
        
        return False
    
    def check_write_permission(self, agent_id: str, domain: str, layer: str) -> bool:
        """
        检查写权限
        
        权限策略：
        - L0全局层：仅commander可写
        - L1领域层：检查domain权限（需WRITE或ADMIN）
        - L2任务层：仅所属Agent可写
        """
        role = self._agent_roles.get(agent_id)
        if not role:
            return False
        
        if layer == "l0":
            # L0全局层：仅commander可写
            return role.is_commander()
        
        if layer == "l1":
            # L1领域层：检查domain权限
            if role.is_commander():
                return True
            perm = role.get_permission(domain)
            return perm in (PermissionLevel.WRITE, PermissionLevel.ADMIN)
        
        elif layer == "l2":
            # L2任务层：仅所属Agent可写，指挥官除外
            if role.is_commander():
                return True
            # L2隔离：domain参数应等于agent_id
            return domain == agent_id
        
        return False
    
    def check_delete_permission(self, agent_id: str, domain: str, layer: str) -> bool:
        """检查删除权限（仅commander和ADMIN级别可删除）"""
        role = self._agent_roles.get(agent_id)
        if not role:
            return False
        
        if layer == "l0":
            return role.is_commander()
        
        elif layer == "l1":
            perm = role.get_permission(domain)
            return perm == PermissionLevel.ADMIN
        
        elif layer == "l2":
            # L2隔离：domain参数应等于agent_id
            return domain == agent_id
        
        return False
    
    def get_accessible_domains(self, agent_id: str) -> Set[str]:
        """获取Agent可访问的所有领域"""
        role = self._agent_roles.get(agent_id)
        if not role:
            return set()
        
        domains = role.domains.copy()
        if role.is_commander():
            domains.add("*")
        return domains
    
    def grant_permission(self, agent_id: str, domain: str, level: PermissionLevel) -> bool:
        """授予Agent某领域的权限"""
        role = self._agent_roles.get(agent_id)
        if not role:
            return False
        
        role.permissions[domain] = level
        level = PermissionLevel(level) if isinstance(level, int) else level
        if level.value >= PermissionLevel.WRITE.value:
            role.domains.add(domain)
        return True
    
    def revoke_permission(self, agent_id: str, domain: str) -> bool:
        """撤销Agent某领域的权限"""
        role = self._agent_roles.get(agent_id)
        if not role:
            return False
        
        if domain in role.permissions:
            del role.permissions[domain]
        role.domains.discard(domain)
        return True
    
    def list_agents(self) -> List[Dict]:
        """列出所有已注册Agent"""
        return [role.to_dict() for role in self._agent_roles.values()]


# ============================================================
# 便捷函数
# ============================================================

def create_permission_system() -> PermissionSystem:
    """创建权限系统实例"""
    return PermissionSystem()
