"""
影分身Agent记忆协同系统 - FAISS向量索引引擎

FaissIndex: 使用FAISS进行向量相似度搜索
支持：向量化、索引构建、相似度检索、增量更新
"""

import json
import sqlite3
import numpy as np
from pathlib import Path
from typing import List, Optional, Tuple, Dict, Any
from contextlib import contextmanager
from datetime import datetime

try:
    import faiss
    FAISS_AVAILABLE = True
except ImportError:
    FAISS_AVAILABLE = False
    print("Warning: FAISS not installed. Install with: pip install faiss-cpu")


class IndexError(Exception):
    """索引层异常基类"""
    pass


class FaissIndex:
    """FAISS向量索引引擎"""
    
    EMBEDDING_DIM = 384  # all-MiniLM-L6-v2 维度
    MAX_INDEX_SIZE = 500_000  # 最大索引条目数
    
    def __init__(self, db_path: str, index_path: Optional[str] = None):
        """
        初始化向量索引
        
        Args:
            db_path: SQLite数据库路径
            index_path: FAISS索引文件路径（可选）
        """
        if not FAISS_AVAILABLE:
            raise ImportError("FAISS is required for vector indexing. Install with: pip install faiss-cpu")
        
        self.db_path = Path(db_path)
        self.index_path = Path(index_path) if index_path else self.db_path.parent / "memory_index.faiss"
        self.index: Optional[faiss.IndexFlatIP] = None
        self.id_map: Dict[int, str] = {}  # FAISS内部ID -> 记忆条目ID
        self._reverse_id_map: Dict[str, int] = {}  # 记忆条目ID -> FAISS内部ID
        self._embedding_cache: Dict[str, np.ndarray] = {}
        
        self._init_index()
    
    @contextmanager
    def _get_conn(self):
        """获取数据库连接"""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()
    
    def _init_index(self):
        """初始化FAISS索引"""
        # 使用内积索引（适合归一化后的嵌入向量）
        self.index = faiss.IndexFlatIP(self.EMBEDDING_DIM)
        
        # 如果存在已有索引文件，加载
        if self.index_path.exists():
            self._load_index()
        else:
            # 从数据库重建索引
            self._rebuild_from_db()
    
    def _load_index(self):
        """加载已有索引"""
        try:
            self.index = faiss.read_index(str(self.index_path))
            
            # 重建ID映射
            with self._get_conn() as conn:
                rows = conn.execute(
                    "SELECT id FROM memory_entries ORDER BY rowid"
                ).fetchall()
                
                for i, row in enumerate(rows):
                    entry_id = row["id"]
                    self.id_map[i] = entry_id
                    self._reverse_id_map[entry_id] = i
                    
            print(f"Loaded index with {self.index.ntotal} entries from {self.index_path}")
        except Exception as e:
            print(f"Failed to load index: {e}, rebuilding from database...")
            self._rebuild_from_db()
    
    def _rebuild_from_db(self):
        """从数据库重建索引"""
        print("Rebuilding FAISS index from database...")
        
        with self._get_conn() as conn:
            rows = conn.execute("""
                SELECT id, content FROM memory_entries
            """).fetchall()
        
        if not rows:
            print("No entries to index")
            return
        
        # 批量嵌入（这里使用占位符，实际应调用嵌入模型）
        # 实际实现中应调用 SentenceTransformer 或其他嵌入模型
        embeddings = []
        entry_ids = []
        
        for row in rows:
            entry_id = row["id"]
            content = row["content"]
            
            # 占位符：实际应调用嵌入模型生成384维向量
            # 这里用随机向量演示
            embedding = self._embed_text(content)
            embeddings.append(embedding)
            entry_ids.append(entry_id)
        
        # 构建索引
        embeddings_np = np.vstack(embeddings).astype(np.float32)
        
        # 归一化（内积索引需要）
        faiss.normalize_L2(embeddings_np)
        
        # 清空并重建
        self.index = faiss.IndexFlatIP(self.EMBEDDING_DIM)
        self.index.add(embeddings_np)
        
        # 重建ID映射
        self.id_map.clear()
        self._reverse_id_map.clear()
        for i, entry_id in enumerate(entry_ids):
            self.id_map[i] = entry_id
            self._reverse_id_map[entry_id] = i
        
        # 保存索引
        self._save_index()
        print(f"Rebuilt index with {self.index.ntotal} entries")
    
    def _embed_text(self, text: str) -> np.ndarray:
        """
        将文本转换为向量嵌入
        
        注意：实际实现中应调用 SentenceTransformer 或其他嵌入模型
        这里使用随机向量作为占位符
        """
        # 占位符实现 - 实际应调用：
        # from sentence_transformers import SentenceTransformer
        # model = SentenceTransformer('all-MiniLM-L6-v2')
        # embedding = model.encode(text)
        
        # 模拟：使用文本hash生成伪随机但确定性的向量
        np.random.seed(hash(text) % 2**32)
        embedding = np.random.randn(self.EMBEDDING_DIM).astype(np.float32)
        faiss.normalize_L2(embedding.reshape(1, -1))
        return embedding.reshape(-1)
    
    def add(self, entry_id: str, content: str) -> int:
        """
        添加记忆条目到索引
        
        Args:
            entry_id: 记忆条目ID
            content: 文本内容
            
        Returns:
            FAISS内部ID
        """
        if not FAISS_AVAILABLE:
            raise ImportError("FAISS not available")
        
        embedding = self._embed_text(content)
        embedding = embedding.reshape(1, -1)
        faiss.normalize_L2(embedding)
        
        internal_id = self.index.ntotal
        self.index.add(embedding)
        
        self.id_map[internal_id] = entry_id
        self._reverse_id_map[entry_id] = internal_id
        # 缓存向量，供 get_embedding 使用
        self._embedding_cache[entry_id] = embedding.reshape(-1)
        
        # 检查是否需要保存
        if self.index.ntotal % 1000 == 0:
            self._save_index()
        
        return internal_id
    
    def search(
        self,
        query: str,
        top_k: int = 10,
        min_score: float = -1.0,
        filter_domain: Optional[str] = None,
        filter_layer: Optional[str] = None,
    ) -> List[Tuple[str, float]]:
        """
        向量相似度搜索
        
        Args:
            query: 查询文本
            top_k: 返回数量
            min_score: 最小相似度分数
            filter_domain: 领域过滤
            filter_layer: 层级过滤
            
        Returns:
            [(entry_id, score), ...] 按相似度降序排列
        """
        if not FAISS_AVAILABLE or self.index is None:
            return []
        
        if self.index.ntotal == 0:
            return []
        
        # 生成查询向量
        query_embedding = self._embed_text(query).reshape(1, -1)
        faiss.normalize_L2(query_embedding)
        
        # 搜索
        scores, indices = self.index.search(query_embedding, top_k)
        
        results = []
        for idx, score in zip(indices[0], scores[0]):
            if score < min_score:
                continue
            
            entry_id = self.id_map.get(idx)
            if entry_id:
                # 可选：应用领域/层级过滤
                if filter_domain or filter_layer:
                    with self._get_conn() as conn:
                        row = conn.execute(
                            "SELECT domain, layer FROM memory_entries WHERE id = ?",
                            (entry_id,)
                        ).fetchone()
                        if row:
                            if filter_domain and row["domain"] != filter_domain:
                                continue
                            if filter_layer and row["layer"] != filter_layer:
                                continue
                
                results.append((entry_id, float(score)))
        
        return results
    
    def get_embedding(self, entry_id: str) -> Optional[np.ndarray]:
        """获取记忆条目的嵌入向量"""
        if entry_id not in self._reverse_id_map:
            return None
        
        internal_id = self._reverse_id_map[entry_id]
        # FAISS不直接支持获取单个向量，需要遍历
        # 这里从缓存获取
        return self._embedding_cache.get(entry_id)
    
    def remove(self, entry_id: str) -> bool:
        """
        从索引移除记忆条目
        
        注意：FAISS不支持直接删除，需要重建索引
        """
        if entry_id not in self._reverse_id_map:
            return False
        
        # 标记为删除，下次重建时移除
        # 实际实现需要更复杂的逻辑
        del self._reverse_id_map[entry_id]
        
        # 标记需要重建
        self._mark_for_rebuild()
        return True
    
    def _save_index(self):
        """保存索引到文件"""
        faiss.write_index(self.index, str(self.index_path))
    
    def _mark_for_rebuild(self):
        """标记索引需要重建"""
        # 简化实现：直接重建
        self._rebuild_from_db()
    
    def rebuild(self):
        """重建整个索引"""
        self._rebuild_from_db()
    
    def get_stats(self) -> Dict[str, Any]:
        """获取索引统计信息"""
        return {
            "index_type": "IndexFlatIP",
            "dimension": self.EMBEDDING_DIM,
            "total_vectors": self.index.ntotal if self.index else 0,
            "index_file": str(self.index_path),
            "index_file_size_mb": self.index_path.stat().st_size / (1024 * 1024) if self.index_path.exists() else 0,
        }
    
    def clear(self):
        """清空索引"""
        self.index = faiss.IndexFlatIP(self.EMBEDDING_DIM)
        self.id_map.clear()
        self._reverse_id_map.clear()
        self._embedding_cache.clear()
        if self.index_path.exists():
            self.index_path.unlink()
