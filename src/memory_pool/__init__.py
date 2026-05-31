"""
影分身Agent记忆协同系统 - 共享记忆池模块

核心模块：
- models: 数据模型（MemoryEntry, TaskMemory, ProjectMemory）
- storage: SQLite存储引擎
- index: FAISS向量索引
- pool: 统一接口
"""

from .models import MemoryEntry, MemoryLayer, TaskMemory, ProjectMemory
from .storage import SharedMemoryStorage, MemoryNotFoundError
from .index import FaissIndex
from .pool import MemoryPool, create_memory_pool

__all__ = [
    "MemoryEntry",
    "MemoryLayer",
    "TaskMemory",
    "ProjectMemory",
    "SharedMemoryStorage",
    "MemoryNotFoundError",
    "FaissIndex",
    "MemoryPool",
    "create_memory_pool",
]

__version__ = "0.1.0"
