# 影分身Agent记忆协同系统 (ShadowClone-X)

> **项目全称**：影分身Agent记忆协同系统  
> **英文全称**：Shadow Clone Agent Memory Collaboration System  
> **简称**：影忆协同 (ShadowSync)  
> **版本**：0.1.0 (Phase 1)  
> **日期**：2026-05-31

---

## 项目愿景

构建一套**跨平台、多Agent、影分身式**的协同记忆系统，实现：

- ✅ **独立执行**：每个Agent有独立上下文，职责不混乱
- ✅ **知识共享**：记忆在Agent间安全共享，避免重复学习
- ✅ **记忆回流**：任务完成后的经验自动沉淀到共享层
- ✅ **防幻觉**：多源验证 + 置信度管理 + 引用溯源

---

## 三层记忆架构

| 层级 | 内容 | 访问权限 | 更新频率 |
|------|------|----------|----------|
| **L0 全局知识层** | 企业制度、通用规则、跨领域知识 | 所有Agent只读，指挥官可写 | 低频 |
| **L1 领域知识层** | 财务域/客户域/项目域/仓库域 | 按role授权，订阅制 | 中频 |
| **L2 任务/私有层** | 当前任务、执行日志、临时缓存 | 仅所属Agent可见 | 高频，任务完成后回流至L0/L1 |

---

## 快速开始

### 安装依赖

```bash
pip install -e ".[dev]"
```

### 运行演示

```bash
python scripts/demo.py
```

### 命令行使用

```bash
# 初始化记忆池
python -m shadowclone init --db-path memory.db

# 写入记忆
python -m shadowclone write "研发支出全部费用化" \
    --layer l0 --domain finance --namespace system --agent hermes

# 搜索记忆
python -m shadowclone search "财务" --domain finance --top-k 5

# 查看统计
python -m shadowclone stats

# 重建索引
python -m shadowclone rebuild
```

---

## 项目结构

```
shadowclone-x/
├── src/
│   └── memory_pool/       # 核心记忆池模块
│       ├── __init__.py
│       ├── models.py      # 数据模型 (MemoryEntry, TaskMemory, ProjectMemory)
│       ├── storage.py     # SQLite存储引擎
│       ├── index.py       # FAISS向量索引
│       └── pool.py        # 统一接口
│   ├── permissions/       # 权限系统 (Phase 2)
│   ├── hallucination/     # 防幻觉模块 (Phase 3)
│   ├── adapters/          # 跨平台适配器 (Phase 4)
│   ├── protocol/          # 通信协议 (Phase 4)
│   ├── reflux/            # 记忆回流 (Phase 5)
│   └── utils/             # 工具函数
├── tests/
│   └── unit/              # 单元测试
├── scripts/
│   └── demo.py            # 演示脚本
├── config/                # 配置文件
├── docs/                  # 文档
├── docker/                # Docker配置
├── pyproject.toml
└── README.md
```

---

## Phase 1 完成内容

| 模块 | 文件 | 功能 |
|------|------|------|
| 数据模型 | `models.py` | MemoryEntry, TaskMemory, ProjectMemory |
| 数据库Schema | `schema.sql` | 记忆条目、任务记忆、项目记忆、权限、审计表 |
| 存储引擎 | `storage.py` | SQLite CRUD、批量操作、统计 |
| 向量索引 | `index.py` | FAISS索引构建、相似度搜索 |
| 统一接口 | `pool.py` | MemoryPool 整合存储+索引 |
| CLI工具 | `cli/main.py` | 命令行接口 |
| 单元测试 | `tests/unit/test_storage.py` | 10个测试用例，全部通过 |

## Phase 2 完成内容

| 模块 | 文件 | 功能 |
|------|------|------|
| 权限系统 | `permissions/manager.py` | Agent角色、读/写/删除权限检查、L0/L1/L2三层策略 |
| 命名空间 | `permissions/namespace_manager.py` | Agent/Task/Domain/Project命名空间、访问控制 |
| 冲突解决 | `permissions/conflict_resolver.py` | 冲突检测、4种解决策略、解决日志 |
| 单元测试 | `tests/unit/test_permissions.py` | 19个测试用例，全部通过 |

## Phase 3 完成内容

| 模块 | 文件 | 功能 |
|------|------|------|
| 多源验证器 | `hallucination/verifier.py` | 多来源交叉验证、一致性评分、矛盾检测 |
| 置信度管理器 | `hallucination/confidence.py` | 时间衰减、验证奖励、一致性奖励、动态调整 |
| 溯源追踪器 | `hallucination/trace.py` | 记忆创建/转移/修改追踪、传播路径、Agent摘要 |
| 幻觉检测器 | `hallucination/detector.py` | 8种检测类型、5级严重程度、检测历史 |
| 单元测试 | `tests/unit/test_hallucination.py` | 27个测试用例，全部通过 |

## Phase 4 完成内容

| 模块 | 文件 | 功能 |
|------|------|------|
| 适配器基类 | `adapters/base.py` | 抽象基类、通用配置、消息/上下文格式、响应类型 |
| Hermes 适配器 | `adapters/hermes.py` | Hermes Agent stdio 协议、JSON-RPC、工具调用 |
| Claude 适配器 | `adapters/claude.py` | Anthropic Claude API、工具使用、流式响应、Assistants API |
| OpenAI 适配器 | `adapters/openai.py` | OpenAI Chat Completions、Assistants API、函数调用 |
| 适配器工厂 | `adapters/factory.py` | 统一创建接口、适配器注册表、便捷函数 |
| 单元测试 | `tests/unit/test_adapters.py` | 32个测试用例，全部通过 |

---

## 测试状态

### Phase 2: 权限与隔离

```
tests/unit/test_permissions.py::TestPermissionSystem::test_default_roles_created PASSED
tests/unit/test_permissions.py::TestPermissionSystem::test_commander_has_full_access PASSED
tests/unit/test_permissions.py::TestPermissionSystem::test_finance_role_domain_access PASSED
tests/unit/test_permissions.py::TestPermissionSystem::test_analyst_read_only PASSED
tests/unit/test_permissions.py::TestPermissionSystem::test_l0_only_commander_write PASSED
tests/unit/test_permissions.py::TestPermissionSystem::test_l2_only_owner_access PASSED
tests/unit/test_permissions.py::TestPermissionSystem::test_register_new_agent PASSED
tests/unit/test_permissions.py::TestPermissionSystem::test_grant_permission PASSED
tests/unit/test_permissions.py::TestPermissionSystem::test_revoke_permission PASSED
tests/unit/test_permissions.py::TestPermissionSystem::test_unregistered_agent_denied PASSED
tests/unit/test_permissions.py::TestNamespaceManager::test_system_namespaces_exist PASSED
tests/unit/test_permissions.py::TestNamespaceManager::test_parse_namespace PASSED
tests/unit/test_permissions.py::TestNamespaceManager::test_agent_namespace_access PASSED
tests/unit/test_permissions.py::TestNamespaceManager::test_public_namespace_access PASSED
tests/unit/test_permissions.py::TestNamespaceManager::test_get_accessible_namespaces PASSED
tests/unit/test_permissions.py::TestConflictResolver::test_no_conflict_single_entry PASSED
tests/unit/test_permissions.py::TestConflictResolver::test_confidence_strategy PASSED
tests/unit/test_permissions.py::TestConflictResolver::test_version_strategy PASSED
tests/unit/test_permissions.py::TestConflictResolver::test_merge_strategy PASSED

============================== 19 passed in 0.10s ==============================
```

### Phase 3: 防幻觉机制

```
tests/unit/test_hallucination.py::TestMultiSourceVerifier::test_unverified_without_sources PASSED
tests/unit/test_hallucination.py::TestMultiSourceVerifier::test_verified_with_multiple_sources PASSED
tests/unit/test_hallucination.py::TestMultiSourceVerifier::test_partially_verified_with_partial_consensus PASSED
tests/unit/test_hallucination.py::TestMultiSourceVerifier::test_contradicted_with_conflicting_sources PASSED
tests/unit/test_hallucination.py::TestMultiSourceVerifier::test_source_type_weights PASSED
tests/unit/test_hallucination.py::TestMultiSourceVerifier::test_require_primary_source PASSED
tests/unit/test_hallucination.py::TestConfidenceManager::test_new_memory_full_confidence PASSED
tests/unit/test_hallucination.py::TestConfidenceManager::test_old_memory_decayed_confidence PASSED
tests/unit/test_hallucination.py::TestConfidenceManager::test_very_old_memory_zero_confidence PASSED
tests/unit/test_hallucination.py::TestConfidenceManager::test_verification_bonus PASSED
tests/unit/test_hallucination.py::TestConfidenceManager::test_consistency_bonus PASSED
tests/unit/test_hallucination.py::TestConfidenceManager::test_confidence_bounds PASSED
tests/unit/test_hallucination.py::TestConfidenceManager::test_degrade_by_age PASSED
tests/unit/test_hallucination.py::TestConfidenceManager::test_degrade_by_contradiction PASSED
tests/unit/test_hallucination.py::TestTraceManager::test_record_creation PASSED
tests/unit/test_hallucination.py::TestTraceManager::test_record_transfer PASSED
tests/unit/test_hallucination.py::TestTraceManager::test_trace_path PASSED
tests/unit/test_hallucination.py::TestTraceManager::test_propagation_info PASSED
tests/unit/test_hallucination.py::TestTraceManager::test_agent_trace_summary PASSED
tests/unit/test_hallucination.py::TestHallucinationDetector::test_detect_internal_contradiction PASSED
tests/unit/test_hallucination.py::TestHallucinationDetector::test_detect_unverified_source PASSED
tests/unit/test_hallucination.py::TestHallucinationDetector::test_detect_low_confidence PASSED
tests/unit/test_hallucination.py::TestHallucinationDetector::test_detect_stale_memory PASSED
tests/unit/test_hallucination.py::TestHallucinationDetector::test_detect_time_inconsistency PASSED
tests/unit/test_hallucination.py::TestHallucinationDetector::test_detect_logic_error PASSED
tests/unit/test_hallucination.py::TestHallucinationDetector::test_detection_summary PASSED
tests/unit/test_hallucination.py::TestHallucinationDetector::test_future_time_detection PASSED

============================== 27 passed in 0.04s ==============================
```

**总计: 78 个单元测试全部通过 (Phase 2 + Phase 3 + Phase 4)**

---

## 下一步 (Phase 5)

| Phase | 内容 | 预计周期 |
|-------|------|----------|
| ~~**Phase 2**~~ | ~~权限与隔离~~ | ~~2-3周~~ ✅已完成 |
| ~~**Phase 3**~~ | ~~防幻觉机制~~ | ~~2-3周~~ ✅已完成 |
| ~~**Phase 4**~~ | ~~跨平台适配器~~ | ~~3-4周~~ ✅已完成 |
| **Phase 5** | 场景验证（跨Agent协作、多地仓库、多部门协同） | 2-3周 |

---

## 技术栈

- **存储**: SQLite + WAL模式
- **向量索引**: FAISS (IndexFlatIP)
- **嵌入模型**: all-MiniLM-L6-v2 (384维)
- **语言**: Python 3.10+

---

## 许可证

MIT License
