"""
影分身 Agent 记忆协同系统 - 回流数据模型

定义回流相关的核心数据模型：
- RefluxEntry: 回流记录
- RefluxStrategy: 回流策略配置
- RefluxConfig: 回流全局配置
"""

from datetime import datetime, timezone
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, List, Dict, Any
import uuid


class RefluxLevel(str, Enum):
    """回流层级"""
    L2_TO_L1 = "l2_to_l1"      # 任务记忆 → 领域知识
    L1_TO_L0 = "l1_to_l0"      # 领域知识 → 全局知识
    DIRECT_L2_TO_L0 = "l2_to_l0"  # 直接沉淀到全局


class RefluxStatus(str, Enum):
    """回流状态"""
    PENDING = "pending"         # 待回流
    PROCESSING = "processing"   # 处理中
    COMPLETED = "completed"     # 已完成
    FAILED = "failed"          # 失败
    SKIPPED = "skipped"        # 跳过（重复/低置信度）


class RefluxTrigger(str, Enum):
    """回流触发类型"""
    TASK_COMPLETE = "task_complete"      # 任务完成
    TIME_WINDOW = "time_window"          # 时间窗口
    CONFIDENCE_THRESHOLD = "confidence_threshold"  # 置信度达标
    MANUAL = "manual"                    # 手动触发
    SCHEDULED = "scheduled"              # 定时调度


@dataclass
class RefluxEntry:
    """回流记录"""
    id: str
    source_id: str                    # 源记忆 ID
    source_layer: str                 # 源层级 (l0/l1/l2)
    target_layer: str                 # 目标层级 (l0/l1/l2)
    content: str                      # 记忆内容
    domain: str                       # 领域
    namespace: str                    # 命名空间
    source_agent: str                 # 来源 Agent
    confidence: float                 # 置信度
    trigger: RefluxTrigger            # 触发类型
    status: RefluxStatus              # 状态
    created_at: datetime              # 创建时间
    completed_at: Optional[datetime] = None  # 完成时间
    target_id: Optional[str] = None   # 目标记忆 ID（回流后）
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """序列化为字典"""
        return {
            "id": self.id,
            "source_id": self.source_id,
            "source_layer": self.source_layer,
            "target_layer": self.target_layer,
            "content": self.content,
            "domain": self.domain,
            "namespace": self.namespace,
            "source_agent": self.source_agent,
            "confidence": self.confidence,
            "trigger": self.trigger.value,
            "status": self.status.value,
            "created_at": self.created_at.isoformat(),
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "target_id": self.target_id,
            "metadata": self.metadata,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RefluxEntry":
        """从字典反序列化"""
        return cls(
            id=data["id"],
            source_id=data["source_id"],
            source_layer=data["source_layer"],
            target_layer=data["target_layer"],
            content=data["content"],
            domain=data["domain"],
            namespace=data["namespace"],
            source_agent=data["source_agent"],
            confidence=data["confidence"],
            trigger=RefluxTrigger(data["trigger"]),
            status=RefluxStatus(data["status"]),
            created_at=datetime.fromisoformat(data["created_at"]),
            completed_at=datetime.fromisoformat(data["completed_at"]) if data.get("completed_at") else None,
            target_id=data.get("target_id"),
            metadata=data.get("metadata", {}),
        )
    
    @classmethod
    def create(
        cls,
        source_id: str,
        source_layer: str,
        target_layer: str,
        content: str,
        domain: str,
        namespace: str,
        source_agent: str,
        confidence: float,
        trigger: RefluxTrigger = RefluxTrigger.TASK_COMPLETE,
    ) -> "RefluxEntry":
        """创建回流记录"""
        return cls(
            id=str(uuid.uuid4()),
            source_id=source_id,
            source_layer=source_layer,
            target_layer=target_layer,
            content=content,
            domain=domain,
            namespace=namespace,
            source_agent=source_agent,
            confidence=confidence,
            trigger=trigger,
            status=RefluxStatus.PENDING,
            created_at=datetime.now(timezone.utc),
        )


@dataclass
class RefluxStrategy:
    """回流策略配置"""
    name: str
    description: str
    source_layer: str
    target_layer: str
    confidence_threshold: float = 0.7
    time_window_hours: Optional[int] = None  # 时间窗口（小时）
    min_age_hours: Optional[int] = None      # 最小年龄（小时）
    max_age_hours: Optional[int] = None      # 最大年龄（小时）
    auto_deduplicate: bool = True
    require_primary_source: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "source_layer": self.source_layer,
            "target_layer": self.target_layer,
            "confidence_threshold": self.confidence_threshold,
            "time_window_hours": self.time_window_hours,
            "min_age_hours": self.min_age_hours,
            "max_age_hours": self.max_age_hours,
            "auto_deduplicate": self.auto_deduplicate,
            "require_primary_source": self.require_primary_source,
            "metadata": self.metadata,
        }
    
    @classmethod
    def default_l2_to_l1(cls) -> "RefluxStrategy":
        """默认 L2→L1 策略"""
        return cls(
            name="l2_to_l1_default",
            description="任务完成后将高置信度记忆回流到领域层",
            source_layer="l2",
            target_layer="l1",
            confidence_threshold=0.8,
            time_window_hours=24,
            auto_deduplicate=True,
        )
    
    @classmethod
    def default_l1_to_l0(cls) -> "RefluxStrategy":
        """默认 L1→L0 策略"""
        return cls(
            name="l1_to_l0_default",
            description="领域知识沉淀到全局层",
            source_layer="l1",
            target_layer="l0",
            confidence_threshold=0.9,
            min_age_hours=168,  # 1 周
            auto_deduplicate=True,
            require_primary_source=True,
        )


@dataclass
class RefluxConfig:
    """回流全局配置"""
    enabled: bool = True
    batch_size: int = 100
    max_retries: int = 3
    retry_delay_seconds: float = 5.0
    log_level: str = "INFO"
    strategies: List[RefluxStrategy] = field(default_factory=list)
    
    def __post_init__(self):
        if not self.strategies:
            # 默认策略
            self.strategies = [
                RefluxStrategy.default_l2_to_l1(),
                RefluxStrategy.default_l1_to_l0(),
            ]
    
    def get_strategy(self, name: str) -> Optional[RefluxStrategy]:
        """获取指定策略"""
        for strategy in self.strategies:
            if strategy.name == name:
                return strategy
        return None
    
    def get_applicable_strategies(
        self, 
        source_layer: str, 
        target_layer: str
    ) -> List[RefluxStrategy]:
        """获取适用策略"""
        return [
            s for s in self.strategies
            if s.source_layer == source_layer and s.target_layer == target_layer
        ]
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "enabled": self.enabled,
            "batch_size": self.batch_size,
            "max_retries": self.max_retries,
            "retry_delay_seconds": self.retry_delay_seconds,
            "log_level": self.log_level,
            "strategies": [s.to_dict() for s in self.strategies],
        }
