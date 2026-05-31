"""
影分身 Agent 记忆协同系统 - 回流引擎

核心回流执行引擎，负责：
1. 扫描待回流记忆
2. 应用回流策略
3. 执行回流操作
4. 记录回流结果

回流流程：
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│  扫描 L2     │────▶│  应用策略   │────▶│  写入 L1     │
│  待回流记忆  │     │  去重/过滤  │     │  更新状态   │
└─────────────┘     └─────────────┘     └─────────────┘
                                              │
                                              ▼
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│  写入 L0     │◀────│  应用策略   │◀────│  扫描 L1     │
│  更新状态   │     │  去重/过滤  │     │  待回流记忆  │
└─────────────┘     └─────────────┘     └─────────────┘
"""

import asyncio
from datetime import datetime, timezone, timedelta
from typing import List, Optional, Dict, Any, Callable
from dataclasses import dataclass, field
import logging

from .models import (
    RefluxEntry, RefluxStrategy, RefluxStatus, RefluxTrigger,
    RefluxConfig,
)
from .policy import RefluxPolicyManager, StrategyRegistration

logger = logging.getLogger("shadowclone.reflux")


@dataclass
class RefluxResult:
    """回流执行结果"""
    success: bool
    entries_processed: int
    entries_refluxed: int
    entries_skipped: int
    entries_failed: int
    duration_seconds: float
    errors: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "entries_processed": self.entries_processed,
            "entries_refluxed": self.entries_refluxed,
            "entries_skipped": self.entries_skipped,
            "entries_failed": self.entries_failed,
            "duration_seconds": self.duration_seconds,
            "errors": self.errors,
        }


class RefluxEngine:
    """回流引擎"""
    
    def __init__(
        self,
        config: Optional[RefluxConfig] = None,
        policy_manager: Optional[RefluxPolicyManager] = None,
        memory_pool=None,  # MemoryPool 实例（延迟导入避免循环依赖）
    ):
        self.config = config or RefluxConfig()
        self.policy_manager = policy_manager or RefluxPolicyManager()
        self._memory_pool = memory_pool
        self._running = False
        self._stats = {
            "total_runs": 0,
            "total_entries_processed": 0,
            "total_entries_refluxed": 0,
            "total_errors": 0,
        }
    
    @property
    def memory_pool(self):
        """获取记忆池（延迟初始化）"""
        return self._memory_pool
    
    def set_memory_pool(self, pool):
        """设置记忆池"""
        self._memory_pool = pool
    
    async def run(self, trigger: RefluxTrigger = RefluxTrigger.SCHEDULED) -> RefluxResult:
        """
        执行回流
        
        Args:
            trigger: 触发类型
        
        Returns:
            回流结果
        """
        start_time = datetime.now(timezone.utc)
        
        if not self.config.enabled:
            logger.warning("Reflux engine is disabled")
            return RefluxResult(
                success=True,
                entries_processed=0,
                entries_refluxed=0,
                entries_skipped=0,
                entries_failed=0,
                duration_seconds=0,
                errors=["Engine disabled"],
            )
        
        if not self._memory_pool:
            return RefluxResult(
                success=False,
                entries_processed=0,
                entries_refluxed=0,
                entries_skipped=0,
                entries_failed=0,
                duration_seconds=0,
                errors=["Memory pool not set"],
            )
        
        self._running = True
        errors = []
        entries_processed = 0
        entries_refluxed = 0
        entries_skipped = 0
        entries_failed = 0
        
        try:
            # 获取所有适用的策略
            all_strategies = self.policy_manager.list_strategies(enabled_only=True)
            
            for strategy_reg in all_strategies:
                strategy = strategy_reg.strategy
                
                # 扫描待回流记忆
                entries = await self._scan_entries(strategy, trigger)
                
                for entry in entries:
                    entries_processed += 1
                    
                    # 检查是否满足策略条件
                    should_reflux, skip_reason = self._check_entry(entry, strategy)
                    
                    if not should_reflux:
                        entries_skipped += 1
                        logger.debug(f"Skipping entry {entry.id}: {skip_reason}")
                        continue
                    
                    # 执行回流
                    success = await self._execute_reflux(entry, strategy)
                    
                    if success:
                        entries_refluxed += 1
                        self.policy_manager.record_usage(strategy_reg.strategy.name, success=True)
                    else:
                        entries_failed += 1
                        self.policy_manager.record_usage(strategy_reg.strategy.name, success=False)
                        errors.append(f"Failed to reflux entry {entry.id}")
            
            # 更新统计
            self._stats["total_runs"] += 1
            self._stats["total_entries_processed"] += entries_processed
            self._stats["total_entries_refluxed"] += entries_refluxed
            self._stats["total_errors"] += len(errors)
            
        except Exception as e:
            logger.error(f"Reflux run failed: {e}")
            errors.append(str(e))
        
        finally:
            self._running = False
        
        duration = (datetime.now(timezone.utc) - start_time).total_seconds()
        
        return RefluxResult(
            success=len(errors) == 0,
            entries_processed=entries_processed,
            entries_refluxed=entries_refluxed,
            entries_skipped=entries_skipped,
            entries_failed=entries_failed,
            duration_seconds=duration,
            errors=errors,
        )
    
    async def _scan_entries(
        self,
        strategy: RefluxStrategy,
        trigger: RefluxTrigger,
    ) -> List[RefluxEntry]:
        """
        扫描待回流记忆
        
        Args:
            strategy: 回流策略
            trigger: 触发类型
        
        Returns:
            待回流记忆列表
        """
        if not self._memory_pool:
            return []
        
        # 按层级搜索
        layer_map = {"l0": 0, "l1": 1, "l2": 2}
        source_layer_value = layer_map.get(strategy.source_layer, 2)
        
        # 搜索该层级的记忆
        results = self._memory_pool.search(
            query="",  # 空查询返回所有
            layer=None,  # 不过滤层级，手动处理
            top_k=self.config.batch_size,
        )
        
        # 过滤出源层级的记忆
        entries = []
        now = datetime.now(timezone.utc)
        
        for result in results:
            # 检查层级
            if result.layer.value != source_layer_value:
                continue
            
            # 检查置信度
            if result.confidence < strategy.confidence_threshold:
                continue
            
            # 检查时间窗口
            if strategy.time_window_hours:
                age_hours = (now - result.created_at).total_seconds() / 3600
                if age_hours > strategy.time_window_hours:
                    continue
            
            # 检查最小年龄
            if strategy.min_age_hours:
                age_hours = (now - result.created_at).total_seconds() / 3600
                if age_hours < strategy.min_age_hours:
                    continue
            
            # 检查最大年龄
            if strategy.max_age_hours:
                age_hours = (now - result.created_at).total_seconds() / 3600
                if age_hours > strategy.max_age_hours:
                    continue
            
            entries.append(RefluxEntry(
                id=result.id,
                source_id=result.id,
                source_layer=strategy.source_layer,
                target_layer=strategy.target_layer,
                content=result.content,
                domain=result.domain,
                namespace=result.namespace,
                source_agent=result.source_agent,
                confidence=result.confidence,
                trigger=trigger,
                status=RefluxStatus.PENDING,
                created_at=result.created_at,
            ))
        
        return entries
    
    def _check_entry(
        self,
        entry: RefluxEntry,
        strategy: RefluxStrategy,
    ) -> tuple[bool, str]:
        """
        检查记忆是否满足回流条件
        
        Returns:
            (是否回流, 跳过原因)
        """
        # 检查置信度
        if entry.confidence < strategy.confidence_threshold:
            return False, f"Confidence {entry.confidence:.2f} < threshold {strategy.confidence_threshold:.2f}"
        
        # 检查去重
        if strategy.auto_deduplicate and self._memory_pool:
            existing = self._memory_pool.search(
                query=entry.content[:100],  # 使用部分内容搜索
                domain=entry.domain,
                top_k=5,
            )
            
            for existing_entry in existing:
                if existing_entry.content == entry.content:
                    return False, "Duplicate content exists"
        
        # 检查主要来源要求
        if strategy.require_primary_source:
            # 需要检查记忆是否有主要来源（如官方文档、权威来源）
            # 这里简化处理，假设 metadata 中包含来源信息
            if "primary_source" not in entry.metadata:
                return False, "No primary source specified"
        
        return True, ""
    
    async def _execute_reflux(
        self,
        entry: RefluxEntry,
        strategy: RefluxStrategy,
    ) -> bool:
        """
        执行回流操作
        
        Args:
            entry: 回流条目
            strategy: 回流策略
        
        Returns:
            是否成功
        """
        if not self._memory_pool:
            return False
        
        try:
            # 写入目标层级
            target_entry = self._memory_pool.write(
                content=entry.content,
                layer=self._parse_layer(strategy.target_layer),
                domain=entry.domain,
                namespace=entry.namespace,
                source_agent=entry.source_agent,
                confidence=entry.confidence,
                tags=entry.metadata.get("tags"),
            )
            
            # 更新回流记录
            entry.status = RefluxStatus.COMPLETED
            entry.completed_at = datetime.now(timezone.utc)
            entry.target_id = target_entry.id
            
            logger.info(
                f"Refluxed entry {entry.id} → {target_entry.id} "
                f"({strategy.source_layer} → {strategy.target_layer})"
            )
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to reflux entry {entry.id}: {e}")
            entry.status = RefluxStatus.FAILED
            return False
    
    def _parse_layer(self, layer_str: str):
        """解析层级字符串为 MemoryLayer"""
        from memory_pool import MemoryLayer
        return MemoryLayer(layer_str)
    
    def get_stats(self) -> Dict[str, Any]:
        """获取引擎统计"""
        return {
            **self._stats,
            "config": self.config.to_dict(),
            "policy_stats": self.policy_manager.get_stats(),
        }
    
    @property
    def is_running(self) -> bool:
        """是否正在运行"""
        return self._running
