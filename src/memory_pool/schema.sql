-- 影分身Agent记忆协同系统 - 数据库Schema
-- 版本: 1.0.0
-- 日期: 2026-05-31

-- ============================================================
-- 核心表：记忆条目
-- ============================================================
CREATE TABLE IF NOT EXISTS memory_entries (
    id TEXT PRIMARY KEY,
    content TEXT NOT NULL,
    layer TEXT NOT NULL CHECK(layer IN ('l0', 'l1', 'l2')),
    domain TEXT NOT NULL,
    namespace TEXT NOT NULL,
    source_agent TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    version INTEGER DEFAULT 1,
    confidence REAL DEFAULT 0.8,
    tags TEXT,  -- JSON数组
    expires_at TEXT,
    reference_sources TEXT,  -- JSON数组
    metadata TEXT,  -- JSON对象
    created_by TEXT,
    last_accessed TEXT,
    access_count INTEGER DEFAULT 0,
    
    -- 索引
    created_at TEXT DEFAULT (datetime('now'))
);

-- 记忆条目向量嵌入表（FAISS索引源）
CREATE TABLE IF NOT EXISTS memory_embeddings (
    id TEXT PRIMARY KEY,
    embedding BLOB NOT NULL,  -- 384维float32向量
    entry_id TEXT NOT NULL,
    created_at TEXT DEFAULT (datetime('now')),
    FOREIGN KEY (entry_id) REFERENCES memory_entries(id) ON DELETE CASCADE
);

-- ============================================================
-- 扩展表：任务记忆
-- ============================================================
CREATE TABLE IF NOT EXISTS task_memories (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL UNIQUE,
    entry_id TEXT NOT NULL,
    task_status TEXT DEFAULT 'pending' CHECK(task_status IN ('pending', 'running', 'completed', 'failed')),
    result_summary TEXT,
    output_files TEXT,  -- JSON数组
    lessons_learned TEXT,  -- JSON数组
    metrics TEXT,  -- JSON对象
    created_at TEXT DEFAULT (datetime('now')),
    updated_at TEXT DEFAULT (datetime('now')),
    FOREIGN KEY (entry_id) REFERENCES memory_entries(id) ON DELETE CASCADE
);

-- ============================================================
-- 扩展表：项目记忆
-- ============================================================
CREATE TABLE IF NOT EXISTS project_memories (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL UNIQUE,
    entry_id TEXT NOT NULL,
    phase TEXT,
    progress REAL DEFAULT 0.0,
    blockers TEXT,  -- JSON数组
    next_actions TEXT,  -- JSON数组
    milestones TEXT,  -- JSON数组
    created_at TEXT DEFAULT (datetime('now')),
    updated_at TEXT DEFAULT (datetime('now')),
    FOREIGN KEY (entry_id) REFERENCES memory_entries(id) ON DELETE CASCADE
);

-- ============================================================
-- 权限表
-- ============================================================
CREATE TABLE IF NOT EXISTS agent_roles (
    id TEXT PRIMARY KEY,
    agent_id TEXT NOT NULL UNIQUE,
    roles TEXT,  -- JSON数组，如 ["finance", "customer", "commander"]
    domains TEXT,  -- JSON数组，可访问的领域
    permissions TEXT,  -- JSON对象，如 {"finance": 2, "customer": 1}
    created_at TEXT DEFAULT (datetime('now')),
    updated_at TEXT DEFAULT (datetime('now'))
);

-- ============================================================
-- 记忆回流表
-- ============================================================
CREATE TABLE IF NOT EXISTS memory_reflux_log (
    id TEXT PRIMARY KEY,
    source_entry_id TEXT NOT NULL,
    target_layer TEXT NOT NULL,
    target_domain TEXT,
    content TEXT NOT NULL,
    source_agent TEXT NOT NULL,
    task_id TEXT,
    project_id TEXT,
    status TEXT DEFAULT 'pending' CHECK(status IN ('pending', 'completed', 'failed')),
    created_at TEXT DEFAULT (datetime('now')),
    completed_at TEXT,
    FOREIGN KEY (source_entry_id) REFERENCES memory_entries(id)
);

-- ============================================================
-- 审计日志表
-- ============================================================
CREATE TABLE IF NOT EXISTS audit_log (
    id TEXT PRIMARY KEY,
    action TEXT NOT NULL,  -- create | read | update | delete | search
    entity_type TEXT NOT NULL,  -- memory | task | project | permission
    entity_id TEXT,
    agent_id TEXT NOT NULL,
    details TEXT,  -- JSON对象
    ip_address TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);

-- ============================================================
-- 索引
-- ============================================================
-- 按层级+领域快速检索
CREATE INDEX IF NOT EXISTS idx_memory_layer_domain ON memory_entries(layer, domain);
-- 按命名空间检索（任务/私有上下文）
CREATE INDEX IF NOT EXISTS idx_memory_namespace ON memory_entries(namespace);
-- 按来源Agent检索
CREATE INDEX IF NOT EXISTS idx_memory_source_agent ON memory_entries(source_agent);
-- 按时间排序
CREATE INDEX IF NOT EXISTS idx_memory_timestamp ON memory_entries(timestamp DESC);
-- 按置信度排序
CREATE INDEX IF NOT EXISTS idx_memory_confidence ON memory_entries(confidence DESC);
-- 标签搜索（JSON提取）
CREATE INDEX IF NOT EXISTS idx_memory_tags ON memory_entries(tags);

-- ============================================================
-- 视图：活跃记忆统计
-- ============================================================
CREATE VIEW IF NOT EXISTS v_memory_stats AS
SELECT 
    layer,
    domain,
    COUNT(*) as entry_count,
    AVG(confidence) as avg_confidence,
    MIN(timestamp) as oldest_entry,
    MAX(timestamp) as newest_entry
FROM memory_entries
WHERE expires_at IS NULL OR expires_at > datetime('now')
GROUP BY layer, domain;

-- ============================================================
-- 触发器：自动更新updated_at
-- ============================================================
CREATE TRIGGER IF NOT EXISTS trg_task_memories_updated 
AFTER UPDATE ON task_memories
BEGIN
    UPDATE task_memories SET updated_at = datetime('now') WHERE id = NEW.id;
END;

-- ============================================================
-- 初始化默认数据
-- ============================================================
-- L0全局知识层示例
INSERT OR IGNORE INTO memory_entries (id, content, layer, domain, namespace, source_agent, confidence)
VALUES ('init-l0-001', '系统初始化完成', 'l0', 'system', 'system', 'system', 1.0);
