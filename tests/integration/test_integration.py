"""
影分身 Agent 记忆协同系统 - 集成测试

覆盖适配器之间的交互、记忆池与适配器的集成、多 Agent 场景等。
"""

import pytest
import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from adapters import (
    AdapterBase, AdapterConfig, AdapterStatus, AdapterResponse,
    MemoryMessage, MemoryContext,
    AdapterFactory, create_adapter, get_available_adapters,
)
from memory_pool import MemoryPool, MemoryLayer, MemoryEntry


class TestAdapterIntegration:
    """适配器集成测试"""
    
    @pytest.mark.asyncio
    async def test_adapter_connect_disconnect(self):
        """测试适配器连接/断开流程"""
        adapter = create_adapter("langchain")
        
        # 初始状态应为 DISCONNECTED
        assert adapter.status == AdapterStatus.DISCONNECTED
        
        # 模拟连接
        adapter._update_status(AdapterStatus.CONNECTED)
        adapter._connection_id = "test-connection"
        
        assert adapter.status == AdapterStatus.CONNECTED
        assert adapter.connection_id == "test-connection"
        
        # 模拟断开
        adapter._update_status(AdapterStatus.CLOSED)
        adapter._connection_id = None
        
        assert adapter.status == AdapterStatus.CLOSED
    
    @pytest.mark.asyncio
    async def test_adapter_message_count_tracking(self):
        """测试消息计数跟踪"""
        adapter = create_adapter("langchain")
        
        # 初始计数为 0
        assert adapter.message_count == 0
        assert adapter.error_count == 0
        
        # 增加消息计数
        adapter._increment_message_count()
        assert adapter.message_count == 1
        
        adapter._increment_message_count()
        assert adapter.message_count == 2
        
        # 增加错误计数
        adapter._increment_error_count()
        assert adapter.error_count == 1


class TestMemoryPoolAdapterIntegration:
    """记忆池与适配器集成测试"""
    
    def test_memory_pool_write_read(self, tmp_path):
        """测试记忆池写入和读取"""
        db_path = tmp_path / "test_memory.db"
        pool = MemoryPool(str(db_path))
        
        # 写入记忆
        entry = pool.write(
            content="测试记忆内容",
            layer=MemoryLayer.L1,
            domain="test-domain",
            namespace="test-ns",
            source_agent="test-agent",
            tags=["test", "integration"],
            confidence=0.9,
        )
        
        assert entry.id is not None
        assert entry.content == "测试记忆内容"
        assert entry.layer == MemoryLayer.L1
        assert entry.domain == "test-domain"
        assert entry.namespace == "test-ns"
        assert entry.source_agent == "test-agent"
        assert entry.confidence == 0.9
        
        # 读取统计
        stats = pool.get_stats()
        assert stats["storage"]["total_entries"] == 1
        assert stats["storage"]["total_domains"] == 1
    
    def test_memory_pool_search(self, tmp_path):
        """测试记忆池搜索"""
        db_path = tmp_path / "test_memory.db"
        pool = MemoryPool(str(db_path))
        
        # 写入多条记忆
        pool.write(
            content="Python 编程教程",
            layer=MemoryLayer.L1,
            domain="tech",
            namespace="python",
            source_agent="agent-1",
        )
        pool.write(
            content="JavaScript 编程教程",
            layer=MemoryLayer.L1,
            domain="tech",
            namespace="javascript",
            source_agent="agent-2",
        )
        pool.write(
            content="Python 数据分析",
            layer=MemoryLayer.L1,
            domain="tech",
            namespace="data-science",
            source_agent="agent-1",
        )
        
        # 搜索 Python 相关内容
        results = pool.search(query="Python", top_k=5)
        
        assert len(results) >= 2
        assert all("Python" in r.content for r in results)
    
    def test_memory_pool_layer_filter(self, tmp_path):
        """测试记忆池层级过滤"""
        db_path = tmp_path / "test_memory.db"
        pool = MemoryPool(str(db_path))
        
        # 写入不同层级的记忆
        pool.write(
            content="全局记忆",
            layer=MemoryLayer.L0,
            domain="global",
            namespace="default",
            source_agent="system",
        )
        pool.write(
            content="领域记忆",
            layer=MemoryLayer.L1,
            domain="tech",
            namespace="python",
            source_agent="agent-1",
        )
        pool.write(
            content="私有记忆",
            layer=MemoryLayer.L2,
            domain="personal",
            namespace="agent-1",
            source_agent="agent-1",
        )
        
        # 按层级搜索
        l0_results = pool.search(query="记忆", layer=MemoryLayer.L0)
        l1_results = pool.search(query="记忆", layer=MemoryLayer.L1)
        l2_results = pool.search(query="记忆", layer=MemoryLayer.L2)
        
        assert len(l0_results) == 1
        assert len(l1_results) == 1
        assert len(l2_results) == 1


class TestMemoryContextIntegration:
    """记忆上下文集成测试"""
    
    def test_context_message_management(self):
        """测试上下文消息管理"""
        ctx = MemoryContext(
            context_id="ctx-001",
            messages=[],
            namespace="test-ns",
            domain="test-domain",
            layer="l1",
        )
        
        # 初始为空
        assert ctx.get_last_message() is None
        assert len(ctx.messages) == 0
        
        # 添加消息
        msg1 = MemoryMessage(
            message_id="msg-001",
            content="用户消息 1",
            role="user",
            timestamp=datetime.now(timezone.utc),
        )
        ctx.add_message(msg1)
        
        assert ctx.get_last_message() == msg1
        assert len(ctx.messages) == 1
        
        # 添加第二条消息
        msg2 = MemoryMessage(
            message_id="msg-002",
            content="助手回复 1",
            role="assistant",
            timestamp=datetime.now(timezone.utc),
        )
        ctx.add_message(msg2)
        
        assert ctx.get_last_message() == msg2
        assert len(ctx.messages) == 2
    
    def test_context_serialization(self):
        """测试上下文序列化"""
        ctx = MemoryContext(
            context_id="ctx-001",
            messages=[
                MemoryMessage(
                    message_id="msg-001",
                    content="测试消息",
                    role="user",
                    timestamp=datetime.now(timezone.utc),
                ),
            ],
            namespace="test-ns",
            domain="test-domain",
            layer="l1",
            metadata={"key": "value"},
        )
        
        # 序列化
        data = ctx.to_dict()
        
        assert data["context_id"] == "ctx-001"
        assert data["namespace"] == "test-ns"
        assert data["domain"] == "test-domain"
        assert data["layer"] == "l1"
        assert len(data["messages"]) == 1
        assert data["messages"][0]["content"] == "测试消息"
        
        # 反序列化
        ctx2 = MemoryContext.from_dict(data)
        
        assert ctx2.context_id == "ctx-001"
        assert len(ctx2.messages) == 1


class TestAdapterFactoryIntegration:
    """适配器工厂集成测试"""
    
    def test_factory_registry_completeness(self):
        """测试工厂注册表完整性"""
        adapters = get_available_adapters()
        
        # 检查所有已实现的适配器都在注册表中
        expected_adapters = [
            "hermes", "claude", "claude_code", "openai", "codex",
            "langchain", "langgraph", "autogen", "dify",
            "cursor", "openclaw", "openhuman", "mcp",
        ]
        
        for adapter_name in expected_adapters:
            assert adapter_name in adapters, f"Missing adapter: {adapter_name}"
    
    def test_factory_create_all_adapters(self):
        """测试创建所有适配器"""
        adapters = get_available_adapters()
        
        for name, info in adapters.items():
            # 获取适配器类
            adapter_class = info.adapter_class
            
            # 构建最小配置
            config = AdapterConfig(adapter_name=name)
            
            # 创建实例
            adapter = adapter_class(config)
            
            assert isinstance(adapter, AdapterBase)
            assert adapter.config.adapter_name == name
    
    def test_factory_adapter_status_tracking(self):
        """测试工厂适配器状态跟踪"""
        adapter = create_adapter("langchain")
        
        # 初始状态
        assert adapter.status == AdapterStatus.DISCONNECTED
        
        # 连接
        adapter._update_status(AdapterStatus.CONNECTING)
        assert adapter.status == AdapterStatus.CONNECTING
        
        adapter._update_status(AdapterStatus.CONNECTED)
        assert adapter.status == AdapterStatus.CONNECTED
        
        # 断开
        adapter._update_status(AdapterStatus.CLOSED)
        assert adapter.status == AdapterStatus.CLOSED


class TestMultiAgentScenario:
    """多 Agent 场景集成测试"""
    
    def test_multi_agent_memory_sharing(self, tmp_path):
        """测试多 Agent 记忆共享"""
        db_path = tmp_path / "shared_memory.db"
        pool = MemoryPool(str(db_path))
        
        # 多个 Agent 写入记忆
        agents = ["agent-alpha", "agent-beta", "agent-gamma"]
        
        for agent in agents:
            pool.write(
                content=f"{agent} 的记忆内容",
                layer=MemoryLayer.L1,
                domain="shared",
                namespace="project-x",
                source_agent=agent,
            )
        
        # 所有 Agent 都能看到记忆
        results = pool.search(query="记忆", top_k=10)
        
        assert len(results) == 3
        
        # 按 Agent 筛选
        alpha_results = pool.search(
            query="记忆",
            domain="shared",
            namespace="project-x",
        )
        
        assert len(alpha_results) == 3
    
    def test_namespace_isolation(self, tmp_path):
        """测试命名空间隔离"""
        db_path = tmp_path / "isolated_memory.db"
        pool = MemoryPool(str(db_path))
        
        # 写入不同命名空间的记忆
        pool.write(
            content="Agent A 的私有记忆",
            layer=MemoryLayer.L2,
            domain="personal",
            namespace="agent-a",
            source_agent="agent-a",
        )
        pool.write(
            content="Agent B 的私有记忆",
            layer=MemoryLayer.L2,
            domain="personal",
            namespace="agent-b",
            source_agent="agent-b",
        )
        
        # 搜索 Agent A 的命名空间
        a_results = pool.search(
            query="私有记忆",
            namespace="agent-a",
        )
        
        assert len(a_results) == 1
        assert a_results[0].content == "Agent A 的私有记忆"
        
        # 搜索 Agent B 的命名空间
        b_results = pool.search(
            query="私有记忆",
            namespace="agent-b",
        )
        
        assert len(b_results) == 1
        assert b_results[0].content == "Agent B 的私有记忆"


class TestAdapterResponseIntegration:
    """适配器响应集成测试"""
    
    def test_response_ok_with_data(self):
        """测试成功响应"""
        response = AdapterResponse.ok(
            data={"result": "success", "count": 42},
            metadata={"request_id": "req-001"},
        )
        
        assert response.success is True
        assert response.data == {"result": "success", "count": 42}
        assert response.error is None
        assert response.metadata["request_id"] == "req-001"
    
    def test_response_error(self):
        """测试错误响应"""
        response = AdapterResponse.error(
            error="Connection timeout",
            metadata={"retry_count": 3},
        )
        
        assert response.success is False
        assert response.data is None
        assert response.error == "Connection timeout"
        assert response.metadata["retry_count"] == 3
    
    def test_response_empty_data(self):
        """测试空数据响应"""
        response = AdapterResponse.ok(data={})
        
        assert response.success is True
        assert response.data == {}
        assert response.error is None


class TestMemoryEntryIntegration:
    """记忆条目集成测试"""
    
    def test_entry_creation(self):
        """测试记忆条目创建"""
        entry = MemoryEntry(
            id="test-entry-001",
            content="测试内容",
            layer=MemoryLayer.L1,
            domain="test-domain",
            namespace="test-ns",
            source_agent="test-agent",
            confidence=0.95,
            tags=["test"],
            created_at=datetime.now(timezone.utc),
        )
        
        assert entry.id == "test-entry-001"
        assert entry.content == "测试内容"
        assert entry.layer == MemoryLayer.L1
        assert entry.confidence == 0.95
        assert entry.tags == ["test"]
    
    def test_entry_serialization(self):
        """测试记忆条目序列化"""
        entry = MemoryEntry(
            id="test-entry-001",
            content="测试内容",
            layer=MemoryLayer.L1,
            domain="test-domain",
            namespace="test-ns",
            source_agent="test-agent",
            confidence=0.95,
            tags=["test"],
            created_at=datetime.now(timezone.utc),
        )
        
        # 序列化
        data = entry.to_dict()
        
        assert data["id"] == "test-entry-001"
        assert data["content"] == "测试内容"
        assert data["layer"] == "l1"
        assert data["domain"] == "test-domain"
        
        # 反序列化
        entry2 = MemoryEntry.from_dict(data)
        
        assert entry2.id == entry.id
        assert entry2.content == entry.content


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
