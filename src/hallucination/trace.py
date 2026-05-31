"""
影分身Agent记忆协同系统 - 溯源追踪器

溯源追踪：记录记忆的来源、传播路径和演变历史。

溯源信息包括：
1. 原始来源：记忆的最初来源
2. 传播路径：记忆如何在Agent间传播
3. 演变历史：记忆内容的修改历史
4. 引用关系：记忆之间的引用和依赖
"""

import uuid
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any, Set
from dataclasses import dataclass, field
from enum import Enum


class TraceEventType(Enum):
    """溯源事件类型"""
    CREATED = "created"           # 记忆创建
    COPIED = "copied"             # 记忆复制
    TRANSFERRED = "transferred"   # 记忆转移
    MODIFIED = "modified"         # 记忆修改
    VERIFIED = "verified"         # 记忆验证
    DEGRADED = "degraded"         # 置信度降级
    DELETED = "deleted"           # 记忆删除


@dataclass
class TraceRecord:
    """溯源记录"""
    trace_id: str
    content_id: str
    event_type: TraceEventType
    timestamp: datetime
    source_agent: str
    target_agent: Optional[str] = None
    source_namespace: Optional[str] = None
    target_namespace: Optional[str] = None
    previous_content_hash: Optional[str] = None
    new_content_hash: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict:
        return {
            "trace_id": self.trace_id,
            "content_id": self.content_id,
            "event_type": self.event_type.value,
            "timestamp": self.timestamp.isoformat(),
            "source_agent": self.source_agent,
            "target_agent": self.target_agent,
            "source_namespace": self.source_namespace,
            "target_namespace": self.target_namespace,
            "previous_content_hash": self.previous_content_hash,
            "new_content_hash": self.new_content_hash,
            "metadata": self.metadata,
        }


@dataclass
class TracePath:
    """溯源路径"""
    content_id: str
    origin_agent: str
    origin_timestamp: datetime
    hops: List[TraceRecord]
    
    def get_propagation_depth(self) -> int:
        """获取传播深度"""
        return len(self.hops)
    
    def get_all_agents(self) -> Set[str]:
        """获取所有涉及的Agent"""
        agents = {self.origin_agent}
        for hop in self.hops:
            agents.add(hop.source_agent)
            if hop.target_agent:
                agents.add(hop.target_agent)
        return agents
    
    def to_dict(self) -> Dict:
        return {
            "content_id": self.content_id,
            "origin_agent": self.origin_agent,
            "origin_timestamp": self.origin_timestamp.isoformat(),
            "propagation_depth": self.get_propagation_depth(),
            "agents_involved": list(self.get_all_agents()),
            "hops": [h.to_dict() for h in self.hops],
        }


class TraceManager:
    """溯源追踪器"""
    
    def __init__(self):
        """初始化溯源追踪器"""
        self._trace_records: Dict[str, List[TraceRecord]] = {}  # content_id -> records
        self._trace_paths: Dict[str, TracePath] = {}  # content_id -> path
        self._content_origin: Dict[str, Dict[str, Any]] = {}  # content_id -> origin info
    
    def record_creation(self, 
                        content_id: str,
                        agent_id: str,
                        namespace: str,
                        content_hash: str,
                        metadata: Optional[Dict[str, Any]] = None) -> TraceRecord:
        """
        记录记忆创建
        
        Args:
            content_id: 记忆内容ID
            agent_id: 创建者Agent ID
            namespace: 命名空间
            content_hash: 内容哈希
            metadata: 额外元数据
            
        Returns:
            TraceRecord
        """
        record = TraceRecord(
            trace_id=str(uuid.uuid4()),
            content_id=content_id,
            event_type=TraceEventType.CREATED,
            timestamp=datetime.now(timezone.utc),
            source_agent=agent_id,
            target_agent=agent_id,
            source_namespace=namespace,
            target_namespace=namespace,
            new_content_hash=content_hash,
            metadata=metadata or {},
        )
        
        self._add_record(record)
        
        # 初始化溯源路径
        if content_id not in self._trace_paths:
            self._trace_paths[content_id] = TracePath(
                content_id=content_id,
                origin_agent=agent_id,
                origin_timestamp=record.timestamp,
                hops=[record],
            )
        
        # 记录原始来源
        self._content_origin[content_id] = {
            "agent": agent_id,
            "namespace": namespace,
            "timestamp": record.timestamp.isoformat(),
            "content_hash": content_hash,
        }
        
        return record
    
    def record_transfer(self,
                        content_id: str,
                        source_agent: str,
                        target_agent: str,
                        source_namespace: str,
                        target_namespace: str,
                        content_hash: str,
                        metadata: Optional[Dict[str, Any]] = None) -> TraceRecord:
        """
        记录记忆转移
        
        Args:
            content_id: 记忆内容ID
            source_agent: 来源Agent
            target_agent: 目标Agent
            source_namespace: 来源命名空间
            target_namespace: 目标命名空间
            content_hash: 内容哈希
            metadata: 额外元数据
            
        Returns:
            TraceRecord
        """
        # 获取之前的内容哈希
        prev_hash = None
        if content_id in self._trace_records and self._trace_records[content_id]:
            prev_hash = self._trace_records[content_id][-1].new_content_hash
        
        record = TraceRecord(
            trace_id=str(uuid.uuid4()),
            content_id=content_id,
            event_type=TraceEventType.TRANSFERRED,
            timestamp=datetime.now(timezone.utc),
            source_agent=source_agent,
            target_agent=target_agent,
            source_namespace=source_namespace,
            target_namespace=target_namespace,
            previous_content_hash=prev_hash,
            new_content_hash=content_hash,
            metadata=metadata or {},
        )
        
        self._add_record(record)
        
        # 更新溯源路径
        if content_id in self._trace_paths:
            self._trace_paths[content_id].hops.append(record)
        
        return record
    
    def record_modification(self,
                            content_id: str,
                            agent_id: str,
                            namespace: str,
                            old_content_hash: str,
                            new_content_hash: str,
                            metadata: Optional[Dict[str, Any]] = None) -> TraceRecord:
        """
        记录记忆修改
        
        Args:
            content_id: 记忆内容ID
            agent_id: 修改者Agent ID
            namespace: 命名空间
            old_content_hash: 修改前内容哈希
            new_content_hash: 修改后内容哈希
            metadata: 额外元数据
            
        Returns:
            TraceRecord
        """
        record = TraceRecord(
            trace_id=str(uuid.uuid4()),
            content_id=content_id,
            event_type=TraceEventType.MODIFIED,
            timestamp=datetime.now(timezone.utc),
            source_agent=agent_id,
            target_agent=agent_id,
            source_namespace=namespace,
            target_namespace=namespace,
            previous_content_hash=old_content_hash,
            new_content_hash=new_content_hash,
            metadata=metadata or {},
        )
        
        self._add_record(record)
        
        # 更新溯源路径
        if content_id in self._trace_paths:
            self._trace_paths[content_id].hops.append(record)
        
        return record
    
    def record_verification(self,
                            content_id: str,
                            agent_id: str,
                            namespace: str,
                            verification_result: str,
                            metadata: Optional[Dict[str, Any]] = None) -> TraceRecord:
        """
        记录记忆验证
        
        Args:
            content_id: 记忆内容ID
            agent_id: 验证者Agent ID
            namespace: 命名空间
            verification_result: 验证结果
            metadata: 额外元数据
            
        Returns:
            TraceRecord
        """
        # 获取当前内容哈希
        current_hash = None
        if content_id in self._trace_records and self._trace_records[content_id]:
            current_hash = self._trace_records[content_id][-1].new_content_hash
        
        record = TraceRecord(
            trace_id=str(uuid.uuid4()),
            content_id=content_id,
            event_type=TraceEventType.VERIFIED,
            timestamp=datetime.now(timezone.utc),
            source_agent=agent_id,
            target_agent=agent_id,
            source_namespace=namespace,
            target_namespace=namespace,
            new_content_hash=current_hash,
            metadata={**{"verification_result": verification_result}, **(metadata or {})},
        )
        
        self._add_record(record)
        
        # 更新溯源路径
        if content_id in self._trace_paths:
            self._trace_paths[content_id].hops.append(record)
        
        return record
    
    def _add_record(self, record: TraceRecord):
        """添加记录"""
        content_id = record.content_id
        if content_id not in self._trace_records:
            self._trace_records[content_id] = []
        self._trace_records[content_id].append(record)
    
    def get_trace_path(self, content_id: str) -> Optional[TracePath]:
        """获取记忆的溯源路径"""
        return self._trace_paths.get(content_id)
    
    def get_trace_records(self, content_id: str) -> List[TraceRecord]:
        """获取记忆的所有溯源记录"""
        return self._trace_records.get(content_id, []).copy()
    
    def get_origin(self, content_id: str) -> Optional[Dict[str, Any]]:
        """获取记忆的原始来源"""
        return self._content_origin.get(content_id)
    
    def get_propagation_info(self, content_id: str) -> Dict[str, Any]:
        """获取记忆传播信息"""
        path = self._trace_paths.get(content_id)
        if not path:
            return {"error": "No trace path found"}
        
        return {
            "origin_agent": path.origin_agent,
            "propagation_depth": path.get_propagation_depth(),
            "agents_involved": list(path.get_all_agents()),
            "total_transfers": sum(
                1 for hop in path.hops 
                if hop.event_type == TraceEventType.TRANSFERRED
            ),
            "total_modifications": sum(
                1 for hop in path.hops 
                if hop.event_type == TraceEventType.MODIFIED
            ),
        }
    
    def list_all_traces(self) -> List[Dict[str, Any]]:
        """列出所有溯源路径"""
        return [path.to_dict() for path in self._trace_paths.values()]
    
    def get_agent_trace_summary(self, agent_id: str) -> Dict[str, Any]:
        """获取Agent的溯源摘要"""
        created = 0
        transferred_out = 0
        transferred_in = 0
        modified = 0
        verified = 0
        
        for path in self._trace_paths.values():
            for hop in path.hops:
                if hop.source_agent == agent_id:
                    if hop.event_type == TraceEventType.CREATED:
                        created += 1
                    elif hop.event_type == TraceEventType.TRANSFERRED:
                        transferred_out += 1
                    elif hop.event_type == TraceEventType.MODIFIED:
                        modified += 1
                    elif hop.event_type == TraceEventType.VERIFIED:
                        verified += 1
                
                if hop.target_agent == agent_id and hop.source_agent != agent_id:
                    transferred_in += 1
        
        return {
            "agent_id": agent_id,
            "memories_created": created,
            "memories_transferred_out": transferred_out,
            "memories_transferred_in": transferred_in,
            "memories_modified": modified,
            "memories_verified": verified,
        }


# ============================================================
# 便捷函数
# ============================================================

def create_trace_manager() -> TraceManager:
    """创建溯源追踪器实例"""
    return TraceManager()
