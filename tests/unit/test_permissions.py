"""
影分身Agent记忆协同系统 - 权限系统单元测试
"""

import pytest

from src.permissions import (
    PermissionSystem, PermissionLevel, AgentRole,
    NamespaceManager, Namespace, NamespaceType,
    ConflictResolver, Conflict, ConflictStrategy,
)


class TestPermissionSystem:
    """权限系统测试"""
    
    @pytest.fixture
    def perm_system(self):
        return PermissionSystem()
    
    def test_default_roles_created(self, perm_system):
        """测试默认角色已创建"""
        agents = perm_system.list_agents()
        agent_ids = [a["agent_id"] for a in agents]
        
        assert "role-commander" in agent_ids
        assert "role-finance" in agent_ids
        assert "role-customer" in agent_ids
        assert "role-analyst" in agent_ids
    
    def test_commander_has_full_access(self, perm_system):
        """测试指挥官拥有完全权限"""
        agent_id = "role-commander"
        
        # L0 读/写
        assert perm_system.check_read_permission(agent_id, "finance", "l0")
        assert perm_system.check_write_permission(agent_id, "finance", "l0")
        
        # L1 读/写
        assert perm_system.check_read_permission(agent_id, "finance", "l1")
        assert perm_system.check_write_permission(agent_id, "finance", "l1")
        
        # L2 读/写
        assert perm_system.check_read_permission(agent_id, "finance", "l2")
        assert perm_system.check_write_permission(agent_id, "finance", "l2")
    
    def test_finance_role_domain_access(self, perm_system):
        """测试财务角色只能访问财务领域"""
        agent_id = "role-finance"
        
        # 财务领域：可读写
        assert perm_system.check_read_permission(agent_id, "finance", "l1")
        assert perm_system.check_write_permission(agent_id, "finance", "l1")
        
        # 客户领域：不可访问
        assert not perm_system.check_read_permission(agent_id, "customer", "l1")
        assert not perm_system.check_write_permission(agent_id, "customer", "l1")
    
    def test_analyst_read_only(self, perm_system):
        """测试分析师只有读权限"""
        agent_id = "role-analyst"
        
        # 财务领域：可读不可写
        assert perm_system.check_read_permission(agent_id, "finance", "l1")
        assert not perm_system.check_write_permission(agent_id, "finance", "l1")
        
        # 客户领域：可读不可写
        assert perm_system.check_read_permission(agent_id, "customer", "l1")
        assert not perm_system.check_write_permission(agent_id, "customer", "l1")
    
    def test_l0_only_commander_write(self, perm_system):
        """测试L0全局层仅指挥官可写"""
        # 财务角色不能写L0
        assert not perm_system.check_write_permission("role-finance", "finance", "l0")
        # 指挥官可以写L0
        assert perm_system.check_write_permission("role-commander", "finance", "l0")
    
    def test_l2_only_owner_access(self, perm_system):
        """测试L2任务层仅所属Agent可访问"""
        # 注册两个Agent
        perm_system.register_agent("agent-001")
        perm_system.register_agent("agent-002")
    
        # agent-001 可以访问自己的L2（domain=agent-001）
        assert perm_system.check_read_permission("agent-001", "agent-001", "l2")
        assert perm_system.check_write_permission("agent-001", "agent-001", "l2")
    
        # agent-002 不能访问 agent-001 的L2
        assert not perm_system.check_read_permission("agent-002", "agent-001", "l2")
        assert not perm_system.check_write_permission("agent-002", "agent-001", "l2")
        assert not perm_system.check_write_permission("agent-002", "test", "l2")
    
    def test_register_new_agent(self, perm_system):
        """测试注册新Agent"""
        agent = perm_system.register_agent(
            agent_id="custom-agent",
            roles={"analyst"},
            domains={"finance", "customer"},
        )
        
        assert agent.agent_id == "custom-agent"
        assert agent.has_role("analyst")
        assert agent.has_domain("finance")
    
    def test_grant_permission(self, perm_system):
        """测试授予权限"""
        perm_system.register_agent("agent-001")
        
        # 初始：无权限
        assert not perm_system.check_write_permission("agent-001", "finance", "l1")
        
        # 授予写权限
        perm_system.grant_permission("agent-001", "finance", PermissionLevel.WRITE)
        
        # 现在有写权限
        assert perm_system.check_write_permission("agent-001", "finance", "l1")
    
    def test_revoke_permission(self, perm_system):
        """测试撤销权限"""
        perm_system.register_agent("agent-001")
        perm_system.grant_permission("agent-001", "finance", PermissionLevel.WRITE)
        
        # 撤销
        perm_system.revoke_permission("agent-001", "finance")
        
        # 权限已撤销
        assert not perm_system.check_write_permission("agent-001", "finance", "l1")
    
    def test_unregistered_agent_denied(self, perm_system):
        """测试未注册Agent被拒绝"""
        assert not perm_system.check_read_permission("unknown-agent", "finance", "l0")
        assert not perm_system.check_write_permission("unknown-agent", "finance", "l0")


class TestNamespaceManager:
    """命名空间管理器测试"""
    
    @pytest.fixture
    def ns_manager(self):
        return NamespaceManager()
    
    def test_system_namespaces_exist(self, ns_manager):
        """测试系统命名空间存在"""
        assert ns_manager.is_valid("public")
        assert ns_manager.is_valid("system")
    
    def test_parse_namespace(self, ns_manager):
        """测试命名空间解析"""
        ns_type, owner = Namespace.parse("agent-hermes")
        assert ns_type == NamespaceType.AGENT
        assert owner == "hermes"
        
        ns_type, owner = Namespace.parse("task-abc-123")
        assert ns_type == NamespaceType.TASK
        assert owner == "abc-123"
    
    def test_agent_namespace_access(self, ns_manager):
        """测试Agent命名空间访问"""
        # agent-001 可以访问自己的命名空间
        assert ns_manager.can_access("agent-001", "agent-001")
        
        # agent-002 不能访问 agent-001 的命名空间
        assert not ns_manager.can_access("agent-002", "agent-001")
    
    def test_public_namespace_access(self, ns_manager):
        """测试公共命名空间所有Agent可访问"""
        assert ns_manager.can_access("agent-001", "public")
        assert ns_manager.can_access("agent-002", "public")
        assert ns_manager.can_access("unknown", "public")
    
    def test_get_accessible_namespaces(self, ns_manager):
        """测试获取可访问命名空间"""
        ns_manager.register(Namespace.create(NamespaceType.AGENT, "agent-001"))
        
        accessible = ns_manager.get_accessible_namespaces("agent-001")
        
        assert "public" in accessible
        assert "system" in accessible
        assert "agent-agent-001" in accessible


class TestConflictResolver:
    """冲突解决器测试"""
    
    @pytest.fixture
    def resolver(self):
        return ConflictResolver(default_strategy=ConflictStrategy.CONFIDENCE_HIGHEST)
    
    def test_no_conflict_single_entry(self, resolver):
        """测试单条目无冲突"""
        from src.memory_pool.models import MemoryEntry, MemoryLayer
        
        entry = MemoryEntry(
            content="测试内容",
            layer=MemoryLayer.L1_DOMAIN,
            domain="finance",
            namespace="agent-001",
            source_agent="hermes",
        )
        
        conflict = resolver.detect_conflict(entry, [])
        assert conflict is None
    
    def test_confidence_strategy(self, resolver):
        """测试置信度优先策略"""
        from src.memory_pool.models import MemoryEntry, MemoryLayer
        
        entry1 = MemoryEntry(
            content="版本1",
            layer=MemoryLayer.L1_DOMAIN,
            domain="finance",
            namespace="agent-001",
            source_agent="hermes",
            confidence=0.6,
        )
        entry1.timestamp = datetime(2026, 5, 30, tzinfo=timezone.utc)
        
        entry2 = MemoryEntry(
            content="版本2",
            layer=MemoryLayer.L1_DOMAIN,
            domain="finance",
            namespace="agent-001",
            source_agent="hermes",
            confidence=0.9,
        )
        entry2.timestamp = datetime(2026, 5, 31, tzinfo=timezone.utc)
        
        conflict = Conflict(
            entry_id="test-conflict",
            conflicting_entries=[entry1, entry2],
            strategy=ConflictStrategy.CONFIDENCE_HIGHEST,
        )
        
        resolved = conflict.resolve()
        assert resolved.content == "版本2"  # 置信度高的优先
    
    def test_version_strategy(self, resolver):
        """测试版本号优先策略"""
        from src.memory_pool.models import MemoryEntry, MemoryLayer
        
        entry1 = MemoryEntry(
            content="版本1",
            layer=MemoryLayer.L1_DOMAIN,
            domain="finance",
            namespace="agent-001",
            source_agent="hermes",
            confidence=0.9,
        )
        entry1.version = 1
        
        entry2 = MemoryEntry(
            content="版本2",
            layer=MemoryLayer.L1_DOMAIN,
            domain="finance",
            namespace="agent-001",
            source_agent="hermes",
            confidence=0.6,
        )
        entry2.version = 2
        
        conflict = Conflict(
            entry_id="test-conflict",
            conflicting_entries=[entry1, entry2],
            strategy=ConflictStrategy.VERSION_LATEST,
        )
        
        resolved = conflict.resolve()
        assert resolved.content == "版本2"  # 版本高的优先
    
    def test_merge_strategy(self, resolver):
        """测试合并策略"""
        from src.memory_pool.models import MemoryEntry, MemoryLayer
        
        entry1 = MemoryEntry(
            content="财务数据A",
            layer=MemoryLayer.L1_DOMAIN,
            domain="finance",
            namespace="agent-001",
            source_agent="hermes",
            tags=["tag1"],
            confidence=0.8,
        )
        
        entry2 = MemoryEntry(
            content="财务数据B",
            layer=MemoryLayer.L1_DOMAIN,
            domain="finance",
            namespace="agent-001",
            source_agent="hermes",
            tags=["tag2"],
            confidence=0.7,
        )
        
        conflict = Conflict(
            entry_id="test-conflict",
            conflicting_entries=[entry1, entry2],
            strategy=ConflictStrategy.MERGE,
        )
        
        resolved = conflict.resolve()
        assert "财务数据A" in resolved.content
        assert "财务数据B" in resolved.content
        assert "tag1" in resolved.tags
        assert "tag2" in resolved.tags


from datetime import datetime, timezone
