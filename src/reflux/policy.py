"""
影分身 Agent 记忆协同系统 - 回流策略管理器

管理回流策略的生命周期：
- 策略注册与查询
- 策略启用/禁用
- 策略优先级排序
- 策略冲突检测
"""

from typing import List, Optional, Dict, Any
from dataclasses import dataclass, field
from datetime import datetime, timezone
import uuid

from .models import RefluxStrategy, RefluxEntry, RefluxStatus, RefluxTrigger


@dataclass
class StrategyRegistration:
    """策略注册信息"""
    strategy: RefluxStrategy
    enabled: bool = True
    priority: int = 0
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: Optional[datetime] = None
    usage_count: int = 0
    success_count: int = 0
    failure_count: int = 0
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "strategy": self.strategy.to_dict(),
            "enabled": self.enabled,
            "priority": self.priority,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "usage_count": self.usage_count,
            "success_count": self.success_count,
            "failure_count": self.failure_count,
        }


class RefluxPolicyManager:
    """回流策略管理器"""
    
    def __init__(self):
        self._strategies: Dict[str, StrategyRegistration] = {}
        self._default_strategies = [
            RefluxStrategy.default_l2_to_l1(),
            RefluxStrategy.default_l1_to_l0(),
        ]
        self._load_default_strategies()
    
    def _load_default_strategies(self):
        """加载默认策略"""
        for strategy in self._default_strategies:
            self.register(strategy, enabled=True, priority=100)
    
    def register(
        self,
        strategy: RefluxStrategy,
        enabled: bool = True,
        priority: int = 0,
    ) -> str:
        """
        注册新策略
        
        Args:
            strategy: 策略配置
            enabled: 是否启用
            priority: 优先级（越高越先执行）
        
        Returns:
            策略 ID
        """
        strategy_id = strategy.name or str(uuid.uuid4())[:8]
        
        registration = StrategyRegistration(
            strategy=strategy,
            enabled=enabled,
            priority=priority,
        )
        
        self._strategies[strategy_id] = registration
        return strategy_id
    
    def unregister(self, strategy_id: str) -> bool:
        """
        注销策略
        
        Args:
            strategy_id: 策略 ID
        
        Returns:
            是否成功
        """
        if strategy_id in self._strategies:
            del self._strategies[strategy_id]
            return True
        return False
    
    def get_strategy(self, strategy_id: str) -> Optional[StrategyRegistration]:
        """获取策略注册信息"""
        return self._strategies.get(strategy_id)
    
    def list_strategies(self, enabled_only: bool = False) -> List[StrategyRegistration]:
        """列出所有策略"""
        strategies = list(self._strategies.values())
        
        if enabled_only:
            strategies = [s for s in strategies if s.enabled]
        
        # 按优先级排序
        strategies.sort(key=lambda s: s.priority, reverse=True)
        
        return strategies
    
    def get_applicable_strategies(
        self,
        source_layer: str,
        target_layer: str,
        enabled_only: bool = True,
    ) -> List[StrategyRegistration]:
        """
        获取适用策略
        
        Args:
            source_layer: 源层级
            target_layer: 目标层级
            enabled_only: 仅返回启用的策略
        
        Returns:
            适用策略列表（按优先级排序）
        """
        applicable = []
        
        for reg in self._strategies.values():
            strategy = reg.strategy
            if strategy.source_layer == source_layer and strategy.target_layer == target_layer:
                if not enabled_only or reg.enabled:
                    applicable.append(reg)
        
        # 按优先级排序
        applicable.sort(key=lambda r: r.priority, reverse=True)
        
        return applicable
    
    def enable_strategy(self, strategy_id: str) -> bool:
        """启用策略"""
        if strategy_id in self._strategies:
            self._strategies[strategy_id].enabled = True
            self._strategies[strategy_id].updated_at = datetime.now(timezone.utc)
            return True
        return False
    
    def disable_strategy(self, strategy_id: str) -> bool:
        """禁用策略"""
        if strategy_id in self._strategies:
            self._strategies[strategy_id].enabled = False
            self._strategies[strategy_id].updated_at = datetime.now(timezone.utc)
            return True
        return False
    
    def set_priority(self, strategy_id: str, priority: int) -> bool:
        """设置策略优先级"""
        if strategy_id in self._strategies:
            self._strategies[strategy_id].priority = priority
            self._strategies[strategy_id].updated_at = datetime.now(timezone.utc)
            return True
        return False
    
    def record_usage(self, strategy_id: str, success: bool = True):
        """记录策略使用情况"""
        if strategy_id in self._strategies:
            reg = self._strategies[strategy_id]
            reg.usage_count += 1
            if success:
                reg.success_count += 1
            else:
                reg.failure_count += 1
    
    def check_conflicts(self) -> List[Dict[str, Any]]:
        """
        检查策略冲突
        
        冲突类型：
        1. 相同源/目标层级的策略置信度阈值差异过大
        2. 策略优先级相同
        
        Returns:
            冲突列表
        """
        conflicts = []
        
        # 按源/目标层级分组
        groups: Dict[str, List[StrategyRegistration]] = {}
        
        for reg in self._strategies.values():
            key = f"{reg.strategy.source_layer}->{reg.strategy.target_layer}"
            if key not in groups:
                groups[key] = []
            groups[key].append(reg)
        
        # 检查每组内的冲突
        for key, regs in groups.items():
            if len(regs) < 2:
                continue
            
            # 检查置信度阈值差异
            thresholds = [r.strategy.confidence_threshold for r in regs]
            if max(thresholds) - min(thresholds) > 0.3:
                conflicts.append({
                    "type": "confidence_threshold_gap",
                    "layers": key,
                    "strategies": [r.strategy.name for r in regs],
                    "thresholds": thresholds,
                    "message": f"置信度阈值差异过大: {min(thresholds):.2f} - {max(thresholds):.2f}",
                })
            
            # 检查优先级相同
            priorities = [r.priority for r in regs]
            if len(priorities) != len(set(priorities)):
                conflicts.append({
                    "type": "duplicate_priority",
                    "layers": key,
                    "strategies": [r.strategy.name for r in regs],
                    "message": "存在相同优先级的策略",
                })
        
        return conflicts
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        total = len(self._strategies)
        enabled = sum(1 for r in self._strategies.values() if r.enabled)
        total_usage = sum(r.usage_count for r in self._strategies.values())
        total_success = sum(r.success_count for r in self._strategies.values())
        total_failure = sum(r.failure_count for r in self._strategies.values())
        
        return {
            "total_strategies": total,
            "enabled_strategies": enabled,
            "disabled_strategies": total - enabled,
            "total_usage": total_usage,
            "total_success": total_success,
            "total_failure": total_failure,
            "success_rate": total_success / total_usage if total_usage > 0 else 0,
        }
    
    def to_dict(self) -> Dict[str, Any]:
        """序列化为字典"""
        return {
            "strategies": [r.to_dict() for r in self.list_strategies()],
            "stats": self.get_stats(),
        }
    
    def get_entries(self, limit: int = 50) -> List:
        """获取回流记录（存根 - 无持久化存储）"""
        return []
    
    def preview_reflux(
        self,
        strategy_name: Optional[str] = None,
        source_layer: Optional[str] = None,
        target_layer: Optional[str] = None,
    ) -> List:
        """预览回流（存根）"""
        return []
    
    def execute_reflux(
        self,
        strategy_name: Optional[str] = None,
        source_layer: Optional[str] = None,
        target_layer: Optional[str] = None,
    ) -> Dict[str, int]:
        """执行回流（存根）"""
        return {"success": 0, "failed": 0}
    
    def get_config(self) -> Dict[str, Any]:
        """获取全局配置（存根）"""
        return {"enabled": True, "batch_size": 100, "max_retries": 3}
    
    def update_config(self, config: Dict[str, Any]) -> None:
        """更新全局配置（存根）"""
        pass
