"""
影分身Agent记忆协同系统 - 共享记忆池

MemoryPool: 统一接口，整合存储引擎和向量索引
提供：记忆写入、检索、回流、统计等核心功能
"""

import json
from pathlib import Path
from typing import List, Optional, Dict, Any
from datetime import datetime

from .models import MemoryEntry, MemoryLayer, TaskMemory, ProjectMemory
from .storage import SharedMemoryStorage, MemoryNotFoundError
from .index import FaissIndex


class MemoryPool:
    """共享记忆池 - 统一接口"""
    
    def __init__(self, db_path: str, index_path: Optional[str] = None):
        """
        初始化记忆池
        
        Args:
            db_path: SQLite数据库路径
            index_path: FAISS索引路径（可选）
        """
        self.storage = SharedMemoryStorage(db_path)
        try:
            self.index = FaissIndex(db_path, index_path)
        except ImportError:
            import warnings
            warnings.warn("FAISS not available. Vector search disabled. Install with: pip install faiss-cpu")
            self.index = None
    
    def write(
        self,
        content: str,
        layer: MemoryLayer,
        domain: str,
        namespace: str,
        source_agent: str,
        tags: Optional[List[str]] = None,
        confidence: float = 0.8,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> MemoryEntry:
        """
        写入记忆条目
        
        Args:
            content: 记忆内容
            layer: 记忆层级
            domain: 领域
            namespace: 命名空间
            source_agent: 来源 Agent
            tags: 标签
            confidence: 置信度
            metadata: 元数据
            
        Returns:
            写入的记忆条目
        """
        entry = MemoryEntry(
            content=content,
            layer=layer,
            domain=domain,
            namespace=namespace,
            source_agent=source_agent,
            tags=tags,
            confidence=confidence,
            metadata=metadata,
        )
        
        # 写入存储
        self.storage.insert(entry)
        
        # 更新索引
        if self.index:
            self.index.add(entry.id, content)
        
        return entry
    
    def write_batch(
        self,
        entries: List[Dict[str, Any]],
    ) -> List[MemoryEntry]:
        """
        批量写入记忆条目（性能优化）
        
        Args:
            entries: 记忆条目列表，每个元素为字典格式：
                {
                    "content": str,
                    "layer": MemoryLayer | str,
                    "domain": str,
                    "namespace": str,
                    "source_agent": str,
                    "tags": Optional[List[str]],
                    "confidence": float,
                    "metadata": Optional[Dict],
                }
        
        Returns:
            写入的记忆条目列表
        """
        if not entries:
            return []
        
        parsed_entries = []
        for e in entries:
            if not isinstance(e, dict):
                continue
            
            content = e.get("content")
            domain = e.get("domain")
            namespace = e.get("namespace")
            source_agent = e.get("source_agent")
            
            # 跳过缺少必填字段的条目
            if not all([content, domain, namespace, source_agent]):
                continue
            
            layer = e.get("layer")
            if isinstance(layer, str):
                layer = MemoryLayer(layer)
            elif layer is None:
                continue
            
            entry = MemoryEntry(
                content=content,
                layer=layer,
                domain=domain,
                namespace=namespace,
                source_agent=source_agent,
                tags=e.get("tags"),
                confidence=e.get("confidence", 0.8),
                metadata=e.get("metadata"),
            )
            parsed_entries.append(entry)
        
        # 批量插入存储
        self.storage.batch_insert(parsed_entries)
        
        # 批量添加索引
        if self.index:
            for entry in parsed_entries:
                self.index.add(entry.id, entry.content)
        
        return parsed_entries
    
    def write_task(
        self,
        content: str,
        task_id: str,
        domain: str,
        namespace: str,
        source_agent: str,
        task_status: str = "pending",
        tags: Optional[List[str]] = None,
    ) -> TaskMemory:
        """写入任务记忆"""
        task_memory = TaskMemory(
            content=content,
            layer=MemoryLayer.L2_TASK,
            domain=domain,
            namespace=namespace,
            source_agent=source_agent,
            task_id=task_id,
            task_status=task_status,
            tags=tags,
        )
        
        entry_id = self.storage.insert_task_memory(task_memory)
        if self.index:
            self.index.add(entry_id, content)
        
        return task_memory
    
    def search(
        self,
        query: str,
        layer: Optional[MemoryLayer] = None,
        domain: Optional[str] = None,
        namespace: Optional[str] = None,
        source_agent: Optional[str] = None,
        top_k: int = 10,
        use_vector: bool = True,
        min_confidence: float = 0.0,
    ) -> List[MemoryEntry]:
        """
        检索记忆条目
        
        Args:
            query: 查询文本
            layer: 层级过滤
            domain: 领域过滤
            namespace: 命名空间过滤
            source_agent: 来源Agent过滤
            top_k: 返回数量
            use_vector: 是否使用向量搜索
            min_confidence: 最小置信度
            
        Returns:
            记忆条目列表
        """
        entries = []
        
        if use_vector and self.index:
            # 向量搜索
            results = self.index.search(
                query=query,
                top_k=top_k * 2,  # 多取一些用于过滤
                filter_domain=domain,
                filter_layer=layer.value if layer else None,
            )
            
            # 获取完整条目
            for entry_id, score in results:
                try:
                    entry = self.storage.get(entry_id)
                    # 过滤
                    if layer and entry.layer != layer:
                        continue
                    if namespace and entry.namespace != namespace:
                        continue
                    if source_agent and entry.source_agent != source_agent:
                        continue
                    if entry.confidence < min_confidence:
                        continue
                    entries.append(entry)
                except MemoryNotFoundError:
                    continue
        else:
            # 关键词搜索
            entries = self.storage.search(
                query=query,
                layer=layer,
                domain=domain,
                namespace=namespace,
                source_agent=source_agent,
                min_confidence=min_confidence,
                limit=top_k,
            )
        
        return entries[:top_k]
    
    def get(self, entry_id: str) -> MemoryEntry:
        """获取记忆条目"""
        return self.storage.get(entry_id)
    
    def update(self, entry: MemoryEntry) -> None:
        """更新记忆条目"""
        self.storage.update(entry)
        # 增量更新索引：移除旧条目重新添加，避免全量重建
        if self.index:
            try:
                self.index.remove(entry.id)
            except Exception:
                pass
            self.index.add(entry.id, entry.content)
    
    def delete(self, entry_id: str) -> bool:
        """删除记忆条目"""
        result = self.storage.delete(entry_id)
        if result and self.index:
            self.index.remove(entry_id)
        return result
    
    def get_stats(self) -> Dict[str, Any]:
        """获取记忆池统计信息"""
        storage_stats = self.storage.get_stats()
        index_stats = self.index.get_stats() if self.index else {"index_type": "None", "total_vectors": 0}
        
        return {
            "storage": storage_stats,
            "index": index_stats,
            "timestamp": datetime.utcnow().isoformat(),
        }
    
    def close(self):
        """关闭记忆池"""
        self.storage.close()


# ============================================================
# 便捷函数
# ============================================================

def create_memory_pool(db_path: str = "memory.db") -> MemoryPool:
    """创建记忆池实例"""
    return MemoryPool(db_path)


def get_memory_pool(db_path: str = "memory.db") -> MemoryPool:
    """获取记忆池实例（单例模式）"""
    # 简化实现，实际应使用单例
    return MemoryPool(db_path)
