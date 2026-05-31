"""
影分身 Agent 记忆协同系统 - 回流模块单元测试

覆盖：
- 回流模型
- 策略管理器
- 回流引擎
- 调度器
"""

import pytest
import asyncio
from datetime import datetime, timezone, timedelta
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.reflux.models import (
    RefluxEntry, RefluxStrategy, RefluxConfig,
    RefluxLevel, RefluxStatus, RefluxTrigger,
)
from src.reflux.policy import RefluxPolicyManager, StrategyRegistration
from src.reflux.engine import RefluxEngine, RefluxResult
from src.reflux.scheduler import RefluxScheduler, ScheduleConfig, ScheduleType


class TestRefluxEntry:
    """回流条目测试"""
    
    def test_entry_creation(self):
        """测试条目创建"""
        entry = RefluxEntry.create(
            source_id="mem-001",
            source_layer="l2",
            target_layer="l1",
            content="测试记忆内容",
            domain="test-domain",
            namespace="test-ns",
            source_agent="test-agent",
            confidence=0.85,
            trigger=RefluxTrigger.TASK_COMPLETE,
        )
        
        assert entry.id is not None
        assert entry.source_id == "mem-001"
        assert entry.source_layer == "l2"
        assert entry.target_layer == "l1"
        assert entry.content == "测试记忆内容"
        assert entry.confidence == 0.85
        assert entry.status == RefluxStatus.PENDING
    
    def test_entry_serialization(self):
        """测试序列化"""
        entry = RefluxEntry.create(
            source_id="mem-001",
            source_layer="l2",
            target_layer="l1",
            content="测试",
            domain="test",
            namespace="test",
            source_agent="agent",
            confidence=0.9,
        )
        
        # 序列化
        data = entry.to_dict()
        
        assert data["id"] == entry.id
        assert data["source_layer"] == "l2"
        assert data["trigger"] == "task_complete"
        
        # 反序列化
        entry2 = RefluxEntry.from_dict(data)
        
        assert entry2.id == entry.id
        assert entry2.content == entry.content


class TestRefluxStrategy:
    """回流策略测试"""
    
    def test_default_l2_to_l1_strategy(self):
        """测试默认 L2→L1 策略"""
        strategy = RefluxStrategy.default_l2_to_l1()
        
        assert strategy.name == "l2_to_l1_default"
        assert strategy.source_layer == "l2"
        assert strategy.target_layer == "l1"
        assert strategy.confidence_threshold == 0.8
        assert strategy.time_window_hours == 24
        assert strategy.auto_deduplicate is True
    
    def test_default_l1_to_l0_strategy(self):
        """测试默认 L1→L0 策略"""
        strategy = RefluxStrategy.default_l1_to_l0()
        
        assert strategy.name == "l1_to_l0_default"
        assert strategy.source_layer == "l1"
        assert strategy.target_layer == "l0"
        assert strategy.confidence_threshold == 0.9
        assert strategy.min_age_hours == 168  # 1 周
        assert strategy.require_primary_source is True
    
    def test_strategy_serialization(self):
        """测试策略序列化"""
        strategy = RefluxStrategy.default_l2_to_l1()
        data = strategy.to_dict()
        
        assert data["name"] == "l2_to_l1_default"
        assert data["confidence_threshold"] == 0.8


class TestRefluxConfig:
    """回流配置测试"""
    
    def test_default_config(self):
        """测试默认配置"""
        config = RefluxConfig()
        
        assert config.enabled is True
        assert config.batch_size == 100
        assert len(config.strategies) == 2
    
    def test_config_with_custom_strategies(self):
        """测试自定义策略"""
        strategy = RefluxStrategy(
            name="custom",
            description="自定义策略",
            source_layer="l2",
            target_layer="l1",
            confidence_threshold=0.75,
        )
        
        config = RefluxConfig(strategies=[strategy])
        
        assert len(config.strategies) == 1
        assert config.strategies[0].name == "custom"
    
    def test_get_strategy(self):
        """测试获取策略"""
        config = RefluxConfig()
        strategy = config.get_strategy("l2_to_l1_default")
        
        assert strategy is not None
        assert strategy.name == "l2_to_l1_default"
    
    def test_get_nonexistent_strategy(self):
        """测试获取不存在的策略"""
        config = RefluxConfig()
        strategy = config.get_strategy("nonexistent")
        
        assert strategy is None


class TestRefluxPolicyManager:
    """回流策略管理器测试"""
    
    def test_default_strategies_loaded(self):
        """测试默认策略已加载"""
        manager = RefluxPolicyManager()
        strategies = manager.list_strategies()
        
        assert len(strategies) >= 2
    
    def test_register_strategy(self):
        """测试注册策略"""
        manager = RefluxPolicyManager()
        
        strategy = RefluxStrategy(
            name="test_strategy",
            description="测试策略",
            source_layer="l2",
            target_layer="l1",
        )
        
        strategy_id = manager.register(strategy, enabled=True, priority=50)
        
        assert strategy_id is not None
        assert len(manager.list_strategies()) >= 3
    
    def test_unregister_strategy(self):
        """测试注销策略"""
        manager = RefluxPolicyManager()
        
        initial_count = len(manager.list_strategies())
        
        strategy = RefluxStrategy(
            name="temp_strategy",
            description="临时策略",
            source_layer="l2",
            target_layer="l1",
        )
        
        strategy_id = manager.register(strategy)
        manager.unregister(strategy_id)
        
        assert len(manager.list_strategies()) == initial_count
    
    def test_get_applicable_strategies(self):
        """测试获取适用策略"""
        manager = RefluxPolicyManager()
        
        strategies = manager.get_applicable_strategies("l2", "l1")
        
        assert len(strategies) >= 1
        assert all(s.strategy.source_layer == "l2" for s in strategies)
        assert all(s.strategy.target_layer == "l1" for s in strategies)
    
    def test_enable_disable_strategy(self):
        """测试启用/禁用策略"""
        manager = RefluxPolicyManager()
        
        strategies = manager.list_strategies()
        first_strategy = strategies[0]
        
        # 禁用
        manager.disable_strategy(first_strategy.strategy.name)
        
        enabled = manager.list_strategies(enabled_only=True)
        assert first_strategy not in enabled
        
        # 启用
        manager.enable_strategy(first_strategy.strategy.name)
        
        enabled = manager.list_strategies(enabled_only=True)
        assert first_strategy in enabled
    
    def test_set_priority(self):
        """测试设置优先级"""
        manager = RefluxPolicyManager()
        
        strategies = manager.list_strategies()
        first_strategy = strategies[0]
        
        manager.set_priority(first_strategy.strategy.name, priority=999)
        
        strategies = manager.list_strategies()
        assert strategies[0].strategy.name == first_strategy.strategy.name
    
    def test_check_conflicts(self):
        """测试冲突检测"""
        manager = RefluxPolicyManager()
        
        # 注册冲突策略
        strategy1 = RefluxStrategy(
            name="conflict_1",
            description="策略 1",
            source_layer="l2",
            target_layer="l1",
            confidence_threshold=0.5,
        )
        
        strategy2 = RefluxStrategy(
            name="conflict_2",
            description="策略 2",
            source_layer="l2",
            target_layer="l1",
            confidence_threshold=0.9,
        )
        
        manager.register(strategy1, priority=10)
        manager.register(strategy2, priority=10)  # 相同优先级
        
        conflicts = manager.check_conflicts()
        
        # 应该有冲突
        assert len(conflicts) >= 1
    
    def test_get_stats(self):
        """测试统计信息"""
        manager = RefluxPolicyManager()
        
        stats = manager.get_stats()
        
        assert "total_strategies" in stats
        assert "enabled_strategies" in stats
        assert stats["total_strategies"] >= 2


class TestRefluxEngine:
    """回流引擎测试"""
    
    def test_engine_initialization(self):
        """测试引擎初始化"""
        engine = RefluxEngine()
        
        assert engine.config.enabled is True
        assert engine.policy_manager is not None
        assert engine.memory_pool is None
    
    def test_engine_without_memory_pool(self):
        """测试无记忆池时的运行"""
        engine = RefluxEngine()
        
        result = asyncio.run(engine.run())
        
        assert result.success is False
        assert "Memory pool not set" in result.errors
    
    def test_engine_disabled_config(self):
        """测试禁用配置"""
        config = RefluxConfig(enabled=False)
        engine = RefluxEngine(config=config)
        
        result = asyncio.run(engine.run())
        
        assert result.success is True
        assert "Engine disabled" in result.errors


class TestRefluxScheduler:
    """回流调度器测试"""
    
    def test_scheduler_initialization(self):
        """测试调度器初始化"""
        engine = RefluxEngine()
        scheduler = RefluxScheduler(engine)
        
        # 默认任务
        tasks = scheduler.list_tasks()
        assert len(tasks) >= 2
    
    def test_add_remove_task(self):
        """测试添加/移除任务"""
        engine = RefluxEngine()
        scheduler = RefluxScheduler(engine)
        
        initial_count = len(scheduler.list_tasks())
        
        config = ScheduleConfig(
            schedule_type=ScheduleType.INTERVAL,
            expression="1800",  # 30 分钟
            description="30 分钟检查",
        )
        
        task_id = scheduler.add_task(config)
        
        assert len(scheduler.list_tasks()) == initial_count + 1
        
        scheduler.remove_task(task_id)
        
        assert len(scheduler.list_tasks()) == initial_count
    
    def test_enable_disable_task(self):
        """测试启用/禁用任务"""
        engine = RefluxEngine()
        scheduler = RefluxScheduler(engine)
        
        tasks = scheduler.list_tasks()
        first_task = tasks[0]
        
        # 禁用
        scheduler.disable_task(first_task.id)
        
        enabled = scheduler.list_tasks(enabled_only=True)
        assert first_task not in enabled
        
        # 启用
        scheduler.enable_task(first_task.id)
        
        enabled = scheduler.list_tasks(enabled_only=True)
        assert first_task in enabled
    
    def test_get_stats(self):
        """测试统计信息"""
        engine = RefluxEngine()
        scheduler = RefluxScheduler(engine)
        
        stats = scheduler.get_stats()
        
        assert "total_tasks" in stats
        assert "enabled_tasks" in stats


class TestRefluxIntegration:
    """回流集成测试"""
    
    def test_full_reflux_workflow(self, tmp_path):
        """测试完整回流流程"""
        from src.memory_pool import MemoryPool, MemoryLayer
        
        # 创建记忆池
        db_path = tmp_path / "reflux_test.db"
        pool = MemoryPool(str(db_path))
        
        # 写入 L2 记忆
        l2_entry = pool.write(
            content="测试任务记忆",
            layer=MemoryLayer.L2_TASK,
            domain="test",
            namespace="agent-1",
            source_agent="agent-1",
            confidence=0.95,
        )
        
        # 创建回流引擎
        engine = RefluxEngine()
        engine.set_memory_pool(pool)
        
        # 运行回流
        result = asyncio.run(engine.run())
        
        # 验证结果
        assert result.entries_processed >= 0
        assert result.duration_seconds >= 0
    
    def test_reflux_with_custom_strategy(self, tmp_path):
        """测试自定义策略回流"""
        from src.memory_pool import MemoryPool, MemoryLayer
        
        db_path = tmp_path / "reflux_custom.db"
        pool = MemoryPool(str(db_path))
        
        # 写入记忆
        pool.write(
            content="自定义策略测试",
            layer=MemoryLayer.L2_TASK,
            domain="test",
            namespace="custom",
            source_agent="agent-1",
            confidence=0.85,
        )
        
        # 创建自定义策略
        custom_strategy = RefluxStrategy(
            name="custom_test",
            description="自定义测试策略",
            source_layer="l2",
            target_layer="l1",
            confidence_threshold=0.8,
            auto_deduplicate=True,
        )
        
        # 创建引擎和策略管理器
        manager = RefluxPolicyManager()
        manager.register(custom_strategy, enabled=True, priority=50)
        
        engine = RefluxEngine(
            config=RefluxConfig(),
            policy_manager=manager,
        )
        engine.set_memory_pool(pool)
        
        # 运行
        result = asyncio.run(engine.run())
        
        assert result.entries_processed >= 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
