"""
影分身Agent记忆协同系统 - 核心数据模型

MemoryEntry: 记忆条目（基础模型）
TaskMemory: 任务记忆（扩展）
ProjectMemory: 项目记忆（扩展）
"""

from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional, Dict, Any
from uuid import uuid4


class MemoryLayer(Enum):
    """记忆层级"""
    L0_GLOBAL = "l0"      # 全局知识 - 企业制度、通用规则
    L1_DOMAIN = "l1"      # 领域知识 - 按领域划分
    L2_TASK = "l2"        # 任务/私有上下文


class MemoryEntry:
    """记忆条目 - 核心数据模型"""
    
    def __init__(
        self,
        content: str,
        layer: MemoryLayer,
        domain: str,
        namespace: str,
        source_agent: str,
        tags: Optional[List[str]] = None,
        confidence: float = 0.8,
        metadata: Optional[Dict[str, Any]] = None,
        expires_at: Optional[datetime] = None,
        reference_sources: Optional[List[str]] = None,
    ):
        self.id = str(uuid4())
        self.content = content
        self.layer = layer
        self.domain = domain
        self.namespace = namespace  # agent_id 或 task_id
        self.source_agent = source_agent
        self.tags = tags or []
        self.confidence = confidence
        self.metadata = metadata or {}
        self.expires_at = expires_at
        self.reference_sources = reference_sources or []
        
        # 系统字段
        self.timestamp = datetime.now(timezone.utc)
        self.version = 1
        self.created_by = source_agent
        self.last_accessed: Optional[datetime] = None
        self.access_count = 0
    
    def to_dict(self) -> Dict[str, Any]:
        """序列化为字典"""
        return {
            "id": self.id,
            "content": self.content,
            "layer": self.layer.value,
            "domain": self.domain,
            "namespace": self.namespace,
            "source_agent": self.source_agent,
            "tags": self.tags,
            "confidence": self.confidence,
            "metadata": self.metadata,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "reference_sources": self.reference_sources,
            "timestamp": self.timestamp.isoformat(),
            "version": self.version,
            "created_by": self.created_by,
            "last_accessed": self.last_accessed.isoformat() if self.last_accessed else None,
            "access_count": self.access_count,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MemoryEntry":
        """从字典反序列化"""
        entry = cls(
            content=data["content"],
            layer=MemoryLayer(data["layer"]),
            domain=data["domain"],
            namespace=data["namespace"],
            source_agent=data["source_agent"],
            tags=data.get("tags", []),
            confidence=data.get("confidence", 0.8),
            metadata=data.get("metadata", {}),
            expires_at=datetime.fromisoformat(data["expires_at"]) if data.get("expires_at") else None,
            reference_sources=data.get("reference_sources", []),
        )
        entry.id = data.get("id", entry.id)
        entry.timestamp = datetime.fromisoformat(data["timestamp"]) if data.get("timestamp") else datetime.now(timezone.utc)
        entry.version = data.get("version", 1)
        entry.created_by = data.get("created_by", entry.source_agent)
        if data.get("last_accessed"):
            entry.last_accessed = datetime.fromisoformat(data["last_accessed"])
        entry.access_count = data.get("access_count", 0)
        return entry
    
    def __repr__(self) -> str:
        return f"MemoryEntry(id={self.id[:8]}..., layer={self.layer.value}, domain={self.domain})"


class TaskMemory(MemoryEntry):
    """任务记忆 - 扩展MemoryEntry"""
    
    def __init__(self, task_id: str, **kwargs):
        super().__init__(**kwargs)
        self.task_id = task_id
        self.task_status: str = "pending"  # pending | running | completed | failed
        self.result_summary: Optional[str] = None
        self.output_files: List[str] = []
        self.lessons_learned: List[str] = []
        self.metrics: Dict[str, Any] = {}
    
    def to_dict(self) -> Dict[str, Any]:
        base = super().to_dict()
        base.update({
            "task_id": self.task_id,
            "task_status": self.task_status,
            "result_summary": self.result_summary,
            "output_files": self.output_files,
            "lessons_learned": self.lessons_learned,
            "metrics": self.metrics,
        })
        return base
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TaskMemory":
        entry = cls(
            task_id=data["task_id"],
            content=data["content"],
            layer=MemoryLayer(data["layer"]),
            domain=data["domain"],
            namespace=data["namespace"],
            source_agent=data["source_agent"],
            tags=data.get("tags", []),
            confidence=data.get("confidence", 0.8),
            metadata=data.get("metadata", {}),
        )
        entry.id = data.get("id", entry.id)
        entry.timestamp = datetime.fromisoformat(data["timestamp"]) if data.get("timestamp") else datetime.now(timezone.utc)
        entry.version = data.get("version", 1)
        entry.created_by = data.get("created_by", entry.source_agent)
        if data.get("last_accessed"):
            entry.last_accessed = datetime.fromisoformat(data["last_accessed"])
        entry.access_count = data.get("access_count", 0)
        entry.task_status = data.get("task_status", "pending")
        entry.result_summary = data.get("result_summary")
        entry.output_files = data.get("output_files", [])
        entry.lessons_learned = data.get("lessons_learned", [])
        entry.metrics = data.get("metrics", {})
        return entry


class ProjectMemory(MemoryEntry):
    """项目记忆 - 扩展MemoryEntry"""
    
    def __init__(self, project_id: str, **kwargs):
        super().__init__(**kwargs)
        self.project_id = project_id
        self.phase: str = ""
        self.progress: float = 0.0
        self.blockers: List[str] = []
        self.next_actions: List[str] = []
        self.milestones: List[Dict[str, Any]] = []
    
    def to_dict(self) -> Dict[str, Any]:
        base = super().to_dict()
        base.update({
            "project_id": self.project_id,
            "phase": self.phase,
            "progress": self.progress,
            "blockers": self.blockers,
            "next_actions": self.next_actions,
            "milestones": self.milestones,
        })
        return base
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ProjectMemory":
        entry = cls(
            project_id=data["project_id"],
            content=data["content"],
            layer=MemoryLayer(data["layer"]),
            domain=data["domain"],
            namespace=data["namespace"],
            source_agent=data["source_agent"],
        )
        entry.id = data.get("id", entry.id)
        entry.timestamp = datetime.fromisoformat(data["timestamp"]) if data.get("timestamp") else datetime.now(timezone.utc)
        entry.version = data.get("version", 1)
        entry.created_by = data.get("created_by", entry.source_agent)
        if data.get("last_accessed"):
            entry.last_accessed = datetime.fromisoformat(data["last_accessed"])
        entry.access_count = data.get("access_count", 0)
        entry.phase = data.get("phase", "")
        entry.progress = data.get("progress", 0.0)
        entry.blockers = data.get("blockers", [])
        entry.next_actions = data.get("next_actions", [])
        entry.milestones = data.get("milestones", [])
        return entry
