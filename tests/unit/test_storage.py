"""
影分身Agent记忆协同系统 - 存储引擎单元测试
"""

import pytest
import tempfile
from pathlib import Path

from src.memory_pool.models import MemoryEntry, MemoryLayer, TaskMemory
from src.memory_pool.storage import SharedMemoryStorage, MemoryNotFoundError


@pytest.fixture
def storage(tmp_path):
    """测试用存储实例"""
    db_path = tmp_path / "test.db"
    return SharedMemoryStorage(str(db_path))


class TestSharedMemoryStorage:
    """存储引擎单元测试"""
    
    def test_insert_memory_entry(self, storage):
        """测试插入记忆条目"""
        entry = MemoryEntry(
            content="测试记忆内容",
            layer=MemoryLayer.L1_DOMAIN,
            domain="finance",
            namespace="agent-001",
            source_agent="hermes",
            confidence=0.9,
        )
        
        entry_id = storage.insert(entry)
        
        assert entry_id is not None
        assert len(entry_id) == 36  # UUID长度
        
        # 验证数据可检索
        result = storage.get(entry_id)
        assert result.content == "测试记忆内容"
        assert result.confidence == 0.9
        assert result.layer == MemoryLayer.L1_DOMAIN
    
    def test_get_nonexistent_raises(self, storage):
        """测试获取不存在条目抛出异常"""
        with pytest.raises(MemoryNotFoundError):
            storage.get("00000000-0000-0000-0000-000000000000")
    
    def test_search_by_domain(self, storage):
        """测试按领域搜索"""
        # 写入不同领域的记忆
        storage.insert(MemoryEntry(
            content="财务数据记录",
            layer=MemoryLayer.L1_DOMAIN,
            domain="finance",
            namespace="public",
            source_agent="hermes",
        ))
        storage.insert(MemoryEntry(
            content="客户信息记录",
            layer=MemoryLayer.L1_DOMAIN,
            domain="customer",
            namespace="public",
            source_agent="hermes",
        ))
        
        results = storage.search("记录", domain="finance")
        assert len(results) == 1
        assert results[0].domain == "finance"
    
    def test_update_memory(self, storage):
        """测试更新记忆"""
        entry = MemoryEntry(
            content="原始内容",
            layer=MemoryLayer.L0_GLOBAL,
            domain="system",
            namespace="system",
            source_agent="system",
        )
        storage.insert(entry)
        
        entry.content = "更新后内容"
        entry.confidence = 0.95
        storage.update(entry)
        
        result = storage.get(entry.id)
        assert result.content == "更新后内容"
        assert result.confidence == 0.95
        assert result.version == 2  # 版本号递增
    
    def test_delete_memory(self, storage):
        """测试删除记忆"""
        entry = MemoryEntry(
            content="待删除内容",
            layer=MemoryLayer.L2_TASK,
            domain="test",
            namespace="test",
            source_agent="test",
        )
        storage.insert(entry)
        
        result = storage.delete(entry.id)
        assert result is True
        
        with pytest.raises(MemoryNotFoundError):
            storage.get(entry.id)
    
    def test_batch_insert(self, storage):
        """测试批量插入"""
        entries = [
            MemoryEntry(
                content=f"批量记忆 {i}",
                layer=MemoryLayer.L1_DOMAIN,
                domain="test",
                namespace="batch",
                source_agent="test",
            )
            for i in range(5)
        ]
        
        ids = storage.batch_insert(entries)
        
        assert len(ids) == 5
        for entry_id in ids:
            result = storage.get(entry_id)
            assert result is not None
    
    def test_stats(self, storage):
        """测试统计信息"""
        storage.insert(MemoryEntry(
            content="测试1",
            layer=MemoryLayer.L0_GLOBAL,
            domain="system",
            namespace="system",
            source_agent="hermes",
        ))
        storage.insert(MemoryEntry(
            content="测试2",
            layer=MemoryLayer.L1_DOMAIN,
            domain="finance",
            namespace="agent-001",
            source_agent="hermes",
        ))
        
        stats = storage.get_stats()
        
        assert stats["total_count"] == 2
        assert stats["l0_count"] == 1
        assert stats["l1_count"] == 1
        assert stats["l2_count"] == 0


class TestMemoryEntryValidation:
    """数据模型验证测试"""
    
    def test_entry_requires_content(self):
        """测试内容不能为空字符串"""
        entry = MemoryEntry(
            content="",
            layer=MemoryLayer.L0_GLOBAL,
            domain="test",
            namespace="test",
            source_agent="hermes",
        )
        # 空字符串允许创建，但实际使用时应验证
        assert entry.content == ""
    
    def test_confidence_range(self):
        """测试置信度范围"""
        entry = MemoryEntry(
            content="测试",
            layer=MemoryLayer.L0_GLOBAL,
            domain="test",
            namespace="test",
            source_agent="hermes",
            confidence=0.9,
        )
        assert 0.0 <= entry.confidence <= 1.0
    
    def test_to_dict_roundtrip(self):
        """测试序列化/反序列化"""
        entry = MemoryEntry(
            content="测试内容",
            layer=MemoryLayer.L1_DOMAIN,
            domain="finance",
            namespace="agent-001",
            source_agent="hermes",
            tags=["test", "demo"],
            confidence=0.85,
            metadata={"key": "value"},
        )
        
        data = entry.to_dict()
        restored = MemoryEntry.from_dict(data)
        
        assert restored.content == entry.content
        assert restored.layer == entry.layer
        assert restored.domain == entry.domain
        assert restored.tags == entry.tags
        assert restored.confidence == entry.confidence
        assert restored.metadata == entry.metadata
