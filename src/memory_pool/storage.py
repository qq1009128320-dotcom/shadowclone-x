"""
影分身Agent记忆协同系统 - 共享记忆池存储引擎

SharedMemoryStorage: SQLite存储引擎，负责记忆的CRUD操作
支持：插入、检索、更新、删除、批量操作
"""

import sqlite3
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Dict, Any
from contextlib import contextmanager

from .models import MemoryEntry, MemoryLayer, TaskMemory, ProjectMemory


class StorageError(Exception):
    """存储层异常基类"""
    pass


class MemoryNotFoundError(StorageError):
    """记忆条目不存在"""
    pass


class PermissionDeniedError(StorageError):
    """权限不足"""
    pass


class SharedMemoryStorage:
    """共享记忆池存储引擎"""
    
    def __init__(self, db_path: str):
        """
        初始化存储引擎
        
        Args:
            db_path: SQLite数据库文件路径
        """
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: Optional[sqlite3.Connection] = None
        self._init_db()
    
    @contextmanager
    def _get_conn(self):
        """获取数据库连接上下文管理器"""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
        finally:
            conn.close()
    
    def _init_db(self):
        """初始化数据库（执行schema.sql）"""
        schema_path = Path(__file__).parent / "schema.sql"
        if not schema_path.exists():
            raise StorageError(f"Schema file not found: {schema_path}")
        
        with self._get_conn() as conn:
            with open(schema_path, 'r', encoding='utf-8') as f:
                conn.executescript(f.read())
            conn.commit()
    
    def insert(self, entry: MemoryEntry) -> str:
        """
        插入记忆条目
        
        Args:
            entry: 记忆条目对象
            
        Returns:
            插入的记忆条目ID
        """
        with self._get_conn() as conn:
            cursor = conn.execute("""
                INSERT INTO memory_entries (
                    id, content, layer, domain, namespace, source_agent,
                    timestamp, version, confidence, tags, expires_at,
                    reference_sources, metadata, created_by, last_accessed, access_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                entry.id,
                entry.content,
                entry.layer.value,
                entry.domain,
                entry.namespace,
                entry.source_agent,
                entry.timestamp.isoformat(),
                entry.version,
                entry.confidence,
                json.dumps(entry.tags),
                entry.expires_at.isoformat() if entry.expires_at else None,
                json.dumps(entry.reference_sources),
                json.dumps(entry.metadata),
                entry.created_by,
                entry.last_accessed.isoformat() if entry.last_accessed else None,
                entry.access_count,
            ))
            conn.commit()
        return entry.id
    
    def insert_task_memory(self, task_memory: TaskMemory) -> str:
        """插入任务记忆"""
        entry_id = self.insert(task_memory)
        with self._get_conn() as conn:
            conn.execute("""
                INSERT INTO task_memories (id, task_id, entry_id, task_status, 
                    result_summary, output_files, lessons_learned, metrics)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                entry_id,
                task_memory.task_id,
                entry_id,
                task_memory.task_status,
                task_memory.result_summary,
                json.dumps(task_memory.output_files),
                json.dumps(task_memory.lessons_learned),
                json.dumps(task_memory.metrics),
            ))
            conn.commit()
        return entry_id
    
    def insert_project_memory(self, project_memory: ProjectMemory) -> str:
        """插入项目记忆"""
        entry_id = self.insert(project_memory)
        with self._get_conn() as conn:
            conn.execute("""
                INSERT INTO project_memories (id, project_id, entry_id, phase,
                    progress, blockers, next_actions, milestones)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                entry_id,
                project_memory.project_id,
                entry_id,
                project_memory.phase,
                project_memory.progress,
                json.dumps(project_memory.blockers),
                json.dumps(project_memory.next_actions),
                json.dumps(project_memory.milestones),
            ))
            conn.commit()
        return entry_id
    
    def get(self, entry_id: str) -> MemoryEntry:
        """
        获取记忆条目
        
        Args:
            entry_id: 记忆条目ID
            
        Returns:
            记忆条目对象
            
        Raises:
            MemoryNotFoundError: 条目不存在
        """
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT * FROM memory_entries WHERE id = ?", (entry_id,)
            ).fetchone()
            
            if not row:
                raise MemoryNotFoundError(f"Memory entry not found: {entry_id}")
            
            entry = MemoryEntry(
                content=row["content"],
                layer=MemoryLayer(row["layer"]),
                domain=row["domain"],
                namespace=row["namespace"],
                source_agent=row["source_agent"],
                tags=json.loads(row["tags"]) if row["tags"] else [],
                confidence=row["confidence"],
                metadata=json.loads(row["metadata"]) if row["metadata"] else {},
                expires_at=datetime.fromisoformat(row["expires_at"]) if row["expires_at"] else None,
                reference_sources=json.loads(row["reference_sources"]) if row["reference_sources"] else [],
            )
            entry.id = row["id"]
            entry.timestamp = datetime.fromisoformat(row["timestamp"])
            entry.version = row["version"]
            entry.created_by = row["created_by"]
            if row["last_accessed"]:
                entry.last_accessed = datetime.fromisoformat(row["last_accessed"])
            entry.access_count = row["access_count"]
            
            # 更新访问计数
            conn.execute(
                "UPDATE memory_entries SET access_count = access_count + 1, last_accessed = ? WHERE id = ?",
                (datetime.now(timezone.utc).isoformat(), entry_id)
            )
            conn.commit()
        
        return entry
    
    def search(
        self,
        query: str,
        layer: Optional[MemoryLayer] = None,
        domain: Optional[str] = None,
        namespace: Optional[str] = None,
        source_agent: Optional[str] = None,
        min_confidence: float = 0.0,
        limit: int = 10,
    ) -> List[MemoryEntry]:
        """
        检索记忆条目（关键词搜索，后续FAISS向量搜索会增强此功能）
        
        Args:
            query: 搜索关键词
            layer: 过滤层级
            domain: 过滤领域
            namespace: 过滤命名空间
            source_agent: 过滤来源Agent
            min_confidence: 最小置信度
            limit: 返回数量限制
            
        Returns:
            记忆条目列表
        """
        conditions = ["1=1"]
        params: List[Any] = []
        
        if layer:
            conditions.append("layer = ?")
            params.append(layer.value)
        if domain:
            conditions.append("domain = ?")
            params.append(domain)
        if namespace:
            conditions.append("namespace = ?")
            params.append(namespace)
        if source_agent:
            conditions.append("source_agent = ?")
            params.append(source_agent)
        
        # 关键词搜索（内容中包含query）
        conditions.append("content LIKE ?")
        params.append(f"%{query}%")
        
        # 置信度过滤
        conditions.append("confidence >= ?")
        params.append(min_confidence)
        
        # 过期时间过滤
        conditions.append("(expires_at IS NULL OR expires_at > ?)")
        params.append(datetime.now(timezone.utc).isoformat())
        
        query_sql = f"""
            SELECT * FROM memory_entries
            WHERE {" AND ".join(conditions)}
            ORDER BY confidence DESC, timestamp DESC
            LIMIT ?
        """
        params.append(limit)
        
        entries = []
        with self._get_conn() as conn:
            for row in conn.execute(query_sql, params):
                entry = MemoryEntry(
                    content=row["content"],
                    layer=MemoryLayer(row["layer"]),
                    domain=row["domain"],
                    namespace=row["namespace"],
                    source_agent=row["source_agent"],
                    tags=json.loads(row["tags"]) if row["tags"] else [],
                    confidence=row["confidence"],
                    metadata=json.loads(row["metadata"]) if row["metadata"] else {},
                    expires_at=datetime.fromisoformat(row["expires_at"]) if row["expires_at"] else None,
                    reference_sources=json.loads(row["reference_sources"]) if row["reference_sources"] else [],
                )
                entry.id = row["id"]
                entry.timestamp = datetime.fromisoformat(row["timestamp"])
                entry.version = row["version"]
                entries.append(entry)
        
        return entries
    
    def update(self, entry: MemoryEntry) -> None:
        """
        更新记忆条目
        
        Args:
            entry: 更新后的记忆条目
        """
        with self._get_conn() as conn:
            conn.execute("""
                UPDATE memory_entries SET
                    content = ?, layer = ?, domain = ?, namespace = ?,
                    source_agent = ?, version = version + 1, confidence = ?,
                    tags = ?, expires_at = ?, reference_sources = ?, metadata = ?
                WHERE id = ?
            """, (
                entry.content,
                entry.layer.value,
                entry.domain,
                entry.namespace,
                entry.source_agent,
                entry.confidence,
                json.dumps(entry.tags),
                entry.expires_at.isoformat() if entry.expires_at else None,
                json.dumps(entry.reference_sources),
                json.dumps(entry.metadata),
                entry.id,
            ))
            conn.commit()
    
    def delete(self, entry_id: str) -> bool:
        """
        删除记忆条目
        
        Args:
            entry_id: 记忆条目ID
            
        Returns:
            是否成功删除
        """
        with self._get_conn() as conn:
            cursor = conn.execute("DELETE FROM memory_entries WHERE id = ?", (entry_id,))
            conn.commit()
            return cursor.rowcount > 0
    
    def batch_insert(self, entries: List[MemoryEntry]) -> List[str]:
        """
        批量插入记忆条目
        
        Args:
            entries: 记忆条目列表
            
        Returns:
            插入的ID列表
        """
        ids = []
        with self._get_conn() as conn:
            for entry in entries:
                conn.execute("""
                    INSERT INTO memory_entries (
                        id, content, layer, domain, namespace, source_agent,
                        timestamp, version, confidence, tags, expires_at,
                        reference_sources, metadata, created_by, last_accessed, access_count
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    entry.id, entry.content, entry.layer.value, entry.domain,
                    entry.namespace, entry.source_agent, entry.timestamp.isoformat(),
                    entry.version, entry.confidence, json.dumps(entry.tags),
                    entry.expires_at.isoformat() if entry.expires_at else None,
                    json.dumps(entry.reference_sources), json.dumps(entry.metadata),
                    entry.created_by,
                    entry.last_accessed.isoformat() if entry.last_accessed else None,
                    entry.access_count,
                ))
                ids.append(entry.id)
            conn.commit()
        return ids
    
    def get_stats(self) -> Dict[str, Any]:
        """获取存储统计信息"""
        with self._get_conn() as conn:
            stats = {}
            
            # 各层级统计
            for layer in MemoryLayer:
                row = conn.execute(
                    "SELECT COUNT(*) as count FROM memory_entries WHERE layer = ?",
                    (layer.value,)
                ).fetchone()
                stats[f"{layer.value}_count"] = row["count"]
            
            # 总条目数
            row = conn.execute("SELECT COUNT(*) as count FROM memory_entries").fetchone()
            stats["total_count"] = row["count"]
            
            # 各领域统计
            domains = conn.execute("""
                SELECT domain, COUNT(*) as count FROM memory_entries
                GROUP BY domain ORDER BY count DESC LIMIT 10
            """).fetchall()
            stats["top_domains"] = {d["domain"]: d["count"] for d in domains}
            
            # 各Agent统计
            agents = conn.execute("""
                SELECT source_agent, COUNT(*) as count FROM memory_entries
                GROUP BY source_agent ORDER BY count DESC LIMIT 10
            """).fetchall()
            stats["top_agents"] = {a["source_agent"]: a["count"] for a in agents}
        
        return stats
    
    def close(self):
        """关闭数据库连接（如有）"""
        if self._conn:
            self._conn.close()
            self._conn = None
