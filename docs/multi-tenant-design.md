# 影分身系统 - 多租户方案选型报告

## 调研结论

基于对 8 个主流记忆系统的调研，**字段隔离 + 租户上下文** 是最适合影分身系统的方案。

---

## 主流方案对比

| 方案 | 代表系统 | 隔离强度 | 性能 | 复杂度 | 适用场景 |
|------|----------|----------|------|--------|----------|
| 字段隔离 | Dify, LangGraph | ⭐⭐⭐ | ⭐⭐⭐⭐⭐ | ⭐ | 大多数场景 |
| 独立索引 | LlamaIndex, MemGPT | ⭐⭐⭐⭐ | ⭐⭐⭐ | ⭐⭐⭐ | 租户差异大 |
| 独立数据库 | 企业 SaaS | ⭐⭐⭐⭐⭐ | ⭐⭐ | ⭐⭐⭐⭐⭐ | 高安全需求 |
| Agent 级 | AutoGen, Coze | ⭐⭐⭐ | ⭐⭐⭐⭐ | ⭐⭐ | 多 Agent 场景 |
| Thread 级 | LangGraph | ⭐⭐ | ⭐⭐⭐⭐ | ⭐ | 对话场景 |

---

## 推荐方案：混合隔离策略

影分身系统的独特性（多 Agent 协同 + 三层记忆架构）决定了不能简单套用单一方案。

### 推荐架构

```
┌─────────────────────────────────────────────────────────┐
│                    租户层 (Tenant)                       │
│  ┌─────────────────────────────────────────────────┐   │
│  │              Agent 层 (Agent)                     │   │
│  │  ┌──────────┐  ┌──────────┐  ┌──────────┐      │   │
│  │  │ Agent-1  │  │ Agent-2  │  │ Agent-3  │      │   │
│  │  │  L0 记忆  │  │  L0 记忆  │  │  L0 记忆  │      │   │
│  │  │  L1 记忆  │  │  L1 记忆  │  │  L1 记忆  │      │   │
│  │  │  L2 记忆  │  │  L2 记忆  │  │  L2 记忆  │      │   │
│  │  └──────────┘  └──────────┘  └──────────┘      │   │
│  └─────────────────────────────────────────────────┘   │
│                        ↑                                │
│              三层记忆架构 (L0/L1/L2)                      │
└─────────────────────────────────────────────────────────┘
```

### 隔离策略

| 层级 | 隔离方式 | 说明 |
|------|----------|------|
| **租户层** | 字段隔离 + 租户上下文 | `tenant_id` 字段，所有查询强制过滤 |
| **Agent 层** | 命名空间隔离 | `namespace = tenant_id:agent_id` |
| **记忆层** | 逻辑分区 | L0/L1/L2 按 tenant_id + agent_id 分区 |

### 数据库设计

```sql
-- 租户表
CREATE TABLE tenants (
    id TEXT PRIMARY KEY,              -- 租户 ID (tenant_001)
    name TEXT NOT NULL,               -- 租户名称
    status TEXT DEFAULT 'active',     -- active/suspended/deleted
    quota_storage INTEGER DEFAULT 1073741824,  -- 1GB 默认
    quota_memory_entries INTEGER DEFAULT 10000,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP
);

-- 租户用户表
CREATE TABLE tenant_users (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    role TEXT DEFAULT 'member',       -- admin/member/guest
    permissions TEXT,                 -- JSON 权限列表
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id)
);

-- 记忆条目表（新增 tenant_id）
CREATE TABLE memory_entries (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,          -- 🔑 租户隔离字段
    agent_id TEXT,                    -- Agent ID
    layer TEXT NOT NULL,              -- l0/l1/l2
    domain TEXT,
    namespace TEXT,                   -- tenant_id:agent_id:domain
    content TEXT NOT NULL,
    embedding BLOB,                   -- 向量嵌入
    confidence REAL DEFAULT 0.8,
    metadata TEXT,                    -- JSON 元数据
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP,
    INDEX idx_tenant_layer (tenant_id, layer),
    INDEX idx_tenant_agent (tenant_id, agent_id),
    FOREIGN KEY (tenant_id) REFERENCES tenants(id)
);

-- 回流日志表（新增 tenant_id）
CREATE TABLE memory_reflux_log (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,          -- 🔑 租户隔离字段
    source_entry_id TEXT,
    source_layer TEXT,
    target_layer TEXT,
    status TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_tenant_status (tenant_id, status)
);
```

### 代码实现模式

```python
# 1. 租户上下文管理器
class TenantContext:
    _current_tenant: Optional[str] = None
    
    @classmethod
    def set(cls, tenant_id: str):
        cls._current_tenant = tenant_id
    
    @classmethod
    def get(cls) -> Optional[str]:
        return cls._current_tenant
    
    @classmethod
    def clear(cls):
        cls._current_tenant = None

# 2. 装饰器：自动注入 tenant_id
def require_tenant(func):
    async def wrapper(*args, **kwargs):
        tenant_id = TenantContext.get()
        if not tenant_id:
            raise TenantNotSetError("租户上下文未设置")
        kwargs['tenant_id'] = tenant_id
        return await func(*args, **kwargs)
    return wrapper

# 3. 记忆池：自动过滤 tenant_id
class MemoryPool:
    def write(self, content: str, tenant_id: Optional[str] = None, ...):
        tenant_id = tenant_id or TenantContext.get()
        if not tenant_id:
            raise TenantNotSetError()
        
        # 写入时自动注入 tenant_id
        entry = {
            'tenant_id': tenant_id,
            'agent_id': kwargs.get('agent_id'),
            'content': content,
            ...
        }
        self._storage.insert(entry)
    
    def search(self, query: str, tenant_id: Optional[str] = None, ...):
        tenant_id = tenant_id or TenantContext.get()
        if not tenant_id:
            raise TenantNotSetError()
        
        # 搜索时强制过滤 tenant_id
        results = self._storage.query(
            "SELECT * FROM memory_entries WHERE tenant_id = ? AND ...",
            (tenant_id,)
        )
        return results

# 4. 使用示例
async def process_memory():
    async with TenantScope("tenant_001"):
        pool = MemoryPool()
        pool.write(content="客户信息...", agent_id="sales-agent-1")
        results = pool.search(query="客户")
```

---

## 权限模型

### RBAC 设计

```
租户管理员 (admin)
├── 可以管理租户内所有资源
├── 可以邀请/移除成员
├── 可以查看审计日志
└── 可以修改配额

租户成员 (member)
├── 可以读写自己的记忆
├── 可以搜索租户内记忆
├── 可以创建 Agent
└── 不能管理租户配置

租户访客 (guest)
├── 只读权限
├── 只能查看共享的记忆
└── 不能创建/修改/删除
```

### 权限检查

```python
class TenantPermission:
    def __init__(self, tenant_id: str, user_id: str):
        self.tenant_id = tenant_id
        self.user_id = user_id
        self.role = self._get_role()
    
    def can(self, action: str, resource: str) -> bool:
        """检查权限"""
        permissions = {
            ('admin', '*'): ['*'],
            ('member', 'memory:read'): ['*'],
            ('member', 'memory:write'): ['own', 'shared'],
            ('guest', 'memory:read'): ['shared'],
        }
        return self._check(permissions.get((self.role, resource), []))
    
    def can_access_memory(self, memory_id: str) -> bool:
        """检查是否可以访问某条记忆"""
        memory = self._get_memory(memory_id)
        if memory['owner_id'] == self.user_id:
            return True
        if memory['visibility'] == 'public':
            return True
        if self.role == 'admin':
            return True
        return False
```

---

## 资源配额

```python
@dataclass
class TenantQuota:
    max_storage_bytes: int = 1073741824      # 1GB
    max_memory_entries: int = 10000
    max_agents: int = 10
    max_api_calls_per_day: int = 10000
    max_concurrent_requests: int = 5

class QuotaManager:
    def check_storage(self, tenant_id: str, new_size: int) -> bool:
        current = self._get_storage_usage(tenant_id)
        quota = self._get_quota(tenant_id)
        return current + new_size <= quota.max_storage_bytes
    
    def check_api_calls(self, tenant_id: str) -> bool:
        today = datetime.now().date()
        count = self._get_api_calls_count(tenant_id, today)
        quota = self._get_quota(tenant_id)
        return count < quota.max_api_calls_per_day
    
    def record_api_call(self, tenant_id: str):
        self._increment_api_calls(tenant_id)
```

---

## 实施计划

| 阶段 | 任务 | 预计时间 |
|------|------|----------|
| 1 | 数据库 schema 变更（添加 tenant_id） | 0.5 天 |
| 2 | 租户上下文管理器 | 0.5 天 |
| 3 | 记忆池 tenant_id 自动注入 | 1 天 |
| 4 | 租户权限系统（RBAC） | 1 天 |
| 5 | 资源配额管理 | 0.5 天 |
| 6 | 多租户测试 | 1 天 |
| 7 | 文档更新 | 0.5 天 |
| **总计** | | **5-6 天** |

---

## 关键决策

1. **为什么选择字段隔离而不是独立数据库？**
   - 影分身系统初期租户数量有限（<100），字段隔离足够
   - 独立数据库运维成本高，不适合早期阶段
   - 未来可平滑升级到独立数据库（通过数据迁移）

2. **为什么保留 Agent 级隔离？**
   - 影分身系统的核心是多 Agent 协同
   - Agent 级隔离符合系统架构（L0/L1/L2 三层记忆）
   - 租户下多 Agent 可共享 L0 记忆（全局知识）

3. **为什么需要租户上下文？**
   - 避免在每个函数调用中传递 tenant_id
   - 与事件系统、回流系统天然集成
   - 支持异步上下文（asyncio.ContextVar）
