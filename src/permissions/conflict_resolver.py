"""
影分身Agent记忆协同系统 - 冲突解决机制

当多个Agent写入相同领域/命名空间的记忆时，可能发生冲突。
冲突解决策略：
1. 版本控制：保留最新版本
2. 置信度优先：高置信度覆盖低置信度
3. 时间戳优先：新写入覆盖旧写入
4. 合并策略：内容合并（适用于非互斥信息）
"""

import hashlib
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List
from dataclasses import dataclass
from enum import Enum

from src.memory_pool.models import MemoryEntry, MemoryLayer


class ConflictStrategy(Enum):
    """冲突解决策略"""
    VERSION_LATEST = "version_latest"      # 版本最新的优先
    CONFIDENCE_HIGHEST = "confidence_highest"  # 置信度最高的优先
    TIMESTAMP_LATEST = "timestamp_latest"  # 时间戳最新的优先
    MERGE = "merge"                        # 内容合并
    MANUAL = "manual"                      # 手动解决


@dataclass
class Conflict:
    """冲突定义"""
    entry_id: str
    conflicting_entries: List[MemoryEntry]
    strategy: ConflictStrategy
    resolved: bool = False
    resolved_entry: Optional[MemoryEntry] = None
    
    def detect(self) -> bool:
        """检测是否存在冲突"""
        if len(self.conflicting_entries) < 2:
            return False
        
        # 检查是否为同一内容的不同版本
        contents = [e.content for e in self.conflicting_entries]
        if len(set(contents)) == 1:
            return False  # 内容相同，非冲突
        
        return True
    
    def resolve(self) -> Optional[MemoryEntry]:
        """根据策略解决冲突"""
        if not self.detect():
            # 内容相同，返回最新版本
            return max(self.conflicting_entries, key=lambda e: e.timestamp)
        
        if self.strategy == ConflictStrategy.VERSION_LATEST:
            self.resolved_entry = max(self.conflicting_entries, key=lambda e: e.version)
        
        elif self.strategy == ConflictStrategy.CONFIDENCE_HIGHEST:
            self.resolved_entry = max(self.conflicting_entries, key=lambda e: e.confidence)
        
        elif self.strategy == ConflictStrategy.TIMESTAMP_LATEST:
            self.resolved_entry = max(self.conflicting_entries, key=lambda e: e.timestamp)
        
        elif self.strategy == ConflictStrategy.MERGE:
            self.resolved_entry = self._merge_entries()
        
        elif self.strategy == ConflictStrategy.MANUAL:
            # 手动解决，返回None等待人工干预
            return None
        
        self.resolved = True
        return self.resolved_entry
    
    def _merge_entries(self) -> MemoryEntry:
        """合并多个条目"""
        # 取置信度最高的作为基础
        base = max(self.conflicting_entries, key=lambda e: e.confidence)
        
        # 合并内容（简化：取所有内容的并集）
        all_contents = [e.content for e in self.conflicting_entries]
        merged_content = "\n\n".join(all_contents)
        
        # 合并标签
        all_tags = set()
        for e in self.conflicting_entries:
            all_tags.update(e.tags)
        
        # 合并元数据
        merged_metadata = {}
        for e in self.conflicting_entries:
            merged_metadata.update(e.metadata)
        
        merged = MemoryEntry(
            content=merged_content,
            layer=base.layer,
            domain=base.domain,
            namespace=base.namespace,
            source_agent=base.source_agent,
            tags=list(all_tags),
            confidence=max(e.confidence for e in self.conflicting_entries),
            metadata=merged_metadata,
        )
        
        return merged


class ConflictResolver:
    """冲突解决器"""
    
    def __init__(self, default_strategy: ConflictStrategy = ConflictStrategy.CONFIDENCE_HIGHEST):
        """
        初始化冲突解决器
        
        Args:
            default_strategy: 默认冲突解决策略
        """
        self.default_strategy = default_strategy
        self._conflicts: Dict[str, Conflict] = {}
        self._resolution_log: List[Dict[str, Any]] = []
    
    def detect_conflict(self, entry: MemoryEntry, 
                        existing_entries: List[MemoryEntry]) -> Optional[Conflict]:
        """
        检测新条目与现有条目是否存在冲突
        
        冲突判定规则：
        1. 同一命名空间 + 同一领域
        2. 内容不同但语义相似（占位符，实际需向量相似度）
        3. 同一任务的不同版本
        """
        if not existing_entries:
            return None
        
        # 检查是否为同一内容的更新
        for existing in existing_entries:
            if existing.namespace == entry.namespace and existing.domain == entry.domain:
                # 检查内容相似度（简化：直接比较）
                if existing.content != entry.content:
                    conflict = Conflict(
                        entry_id=entry.id,
                        conflicting_entries=existing_entries + [entry],
                        strategy=self.default_strategy,
                    )
                    self._conflicts[entry.id] = conflict
                    return conflict
        
        return None
    
    def resolve(self, conflict: Conflict) -> Optional[MemoryEntry]:
        """解决冲突"""
        result = conflict.resolve()
        
        # 记录解决日志
        self._resolution_log.append({
            "entry_id": conflict.entry_id,
            "strategy": conflict.strategy.value,
            "resolved": conflict.resolved,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "conflicting_count": len(conflict.conflicting_entries),
        })
        
        return result
    
    def get_conflict(self, entry_id: str) -> Optional[Conflict]:
        """获取某条目的冲突"""
        return self._conflicts.get(entry_id)
    
    def list_pending_conflicts(self) -> List[Conflict]:
        """列出所有待解决的冲突"""
        return [c for c in self._conflicts.values() if not c.resolved]
    
    def get_resolution_log(self) -> List[Dict[str, Any]]:
        """获取解决日志"""
        return self._resolution_log.copy()
    
    def set_strategy(self, entry_id: str, strategy: ConflictStrategy):
        """为特定条目设置解决策略"""
        if entry_id in self._conflicts:
            self._conflicts[entry_id].strategy = strategy
    
    def clear_resolved(self):
        """清除已解决的冲突"""
        resolved = [k for k, v in self._conflicts.items() if v.resolved]
        for k in resolved:
            del self._conflicts[k]


# ============================================================
# 便捷函数
# ============================================================

def create_conflict_resolver(strategy: ConflictStrategy = ConflictStrategy.CONFIDENCE_HIGHEST) -> ConflictResolver:
    """创建冲突解决器实例"""
    return ConflictResolver(default_strategy=strategy)
