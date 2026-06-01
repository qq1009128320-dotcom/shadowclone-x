"""
影分身API服务 - Pydantic 数据模型
"""
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from enum import Enum
from datetime import datetime


class MemoryLayer(str, Enum):
    """记忆层级"""
    L0_GLOBAL = "l0"
    L1_DOMAIN = "l1"
    L2_TASK = "l2"


class PermissionLevel(str, Enum):
    """权限级别"""
    NONE = "none"
    READ = "read"
    WRITE = "write"
    ADMIN = "admin"


# ============================================================
# 记忆相关模型
# ============================================================

class MemoryEntryBase(BaseModel):
    """记忆条目基础模型"""
    content: str = Field(..., min_length=1, max_length=10000, description="记忆内容")
    layer: MemoryLayer = Field(..., description="记忆层级 (l0/l1/l2)")
    domain: str = Field(..., description="领域 (如 finance, customer)")
    namespace: str = Field(..., description="命名空间 (如 agent-001, system)")
    source_agent: str = Field(..., description="来源Agent")
    tags: Optional[List[str]] = Field(default=None, description="标签")
    confidence: float = Field(default=0.8, ge=0.0, le=1.0, description="置信度")
    metadata: Optional[Dict[str, Any]] = Field(default=None, description="元数据")


class MemoryEntryCreate(MemoryEntryBase):
    """创建记忆请求"""
    pass


class MemoryEntryResponse(MemoryEntryBase):
    """记忆响应"""
    id: str
    timestamp: datetime  # 使用timestamp而非created_at
    version: int = 1
    score: Optional[float] = Field(default=None, description="向量搜索相似度分数")

    class Config:
        from_attributes = True


class MemorySearchRequest(BaseModel):
    """搜索请求"""
    query: str = Field(..., min_length=1, description="搜索关键词")
    layer: Optional[MemoryLayer] = Field(default=None, description="层级过滤")
    domain: Optional[str] = Field(default=None, description="领域过滤")
    namespace: Optional[str] = Field(default=None, description="命名空间过滤")
    source_agent: Optional[str] = Field(default=None, description="来源Agent过滤")
    top_k: int = Field(default=10, ge=1, le=100, description="返回数量")
    use_vector: bool = Field(default=True, description="是否使用向量搜索")
    min_confidence: float = Field(default=0.0, ge=0.0, le=1.0, description="最小置信度")


class MemorySearchResponse(BaseModel):
    """搜索响应"""
    results: List[MemoryEntryResponse]
    total: int
    query: str
    search_type: str  # "vector" or "keyword"


class MemoryStatsResponse(BaseModel):
    """统计信息响应"""
    total_entries: int
    total_tasks: int
    entries_by_layer: Dict[str, int]
    entries_by_domain: Dict[str, int]
    index_size: int
    timestamp: str


# ============================================================
# 权限相关模型
# ============================================================

class AgentRoleCreate(BaseModel):
    """创建Agent角色"""
    agent_id: str
    roles: Optional[List[str]] = Field(default=None)
    domains: Optional[List[str]] = Field(default=None)
    permissions: Optional[Dict[str, PermissionLevel]] = Field(default=None)


class AgentRoleResponse(BaseModel):
    """Agent角色响应"""
    agent_id: str
    roles: List[str]
    domains: List[str]
    permissions: Dict[str, str]

    class Config:
        from_attributes = True


class PermissionGrantRequest(BaseModel):
    """授予权限请求"""
    agent_id: str
    domain: str
    level: PermissionLevel


class PermissionRevokeRequest(BaseModel):
    """撤销权限请求"""
    agent_id: str
    domain: str


# ============================================================
# 通用响应模型
# ============================================================

class SuccessResponse(BaseModel):
    """成功响应"""
    success: bool = True
    message: str
    data: Optional[Dict[str, Any]] = None


class ErrorResponse(BaseModel):
    """错误响应"""
    success: bool = False
    error: str
    message: str
    details: Optional[Dict[str, Any]] = None


class PaginatedResponse(BaseModel):
    """分页响应"""
    items: List[Dict[str, Any]]
    total: int
    page: int
    page_size: int
    total_pages: int
