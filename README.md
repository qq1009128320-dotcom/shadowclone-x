# 影分身 Agent 记忆协同系统 (ShadowClone-X)

> **项目全称**：影分身 Agent 记忆协同系统  
> **英文全称**：Shadow Clone Agent Memory Collaboration System  
> **简称**：影忆协同 (ShadowSync)  
> **版本**：0.5.0 (Phase 6 完成 + Phase 7D/7C)  
> **日期**：2026-06-01

---

## 🎉 新增：API服务 + Web UI (Phase 7)

### 快速启动

```bash
# 启动API服务（端口8001）
cd api && PYTHONPATH="../src:." python3 -m uvicorn app.main:app --port 8001

# 启动Web UI（端口8502）
cd web_ui && python3 -m streamlit run app.py --port 8502
```

### 访问地址

| 服务 | 地址 | 说明 |
|------|------|------|
| API | http://localhost:8001 | REST API |
| Swagger文档 | http://localhost:8001/docs | 交互式API文档 |
| Web UI | http://localhost:8502 | Streamlit管理界面 |

### Docker部署

```bash
docker-compose up -d
# API: http://localhost:8000
# Web UI: http://localhost:8502
```

---

## 项目愿景

构建一套**跨平台、多 Agent、影分身式**的协同记忆系统，实现：

- ✅ **独立执行**：每个 Agent 有独立上下文，职责不混乱
- ✅ **知识共享**：记忆在 Agent 间安全共享，避免重复学习
- ✅ **记忆回流**：任务完成后的经验自动沉淀到共享层
- ✅ **防幻觉**：多源验证 + 置信度管理 + 引用溯源
- ✅ **跨平台**：支持 13 个主流 Agent 平台统一接入
- ✅ **性能优化**：批量写入、连接池、内存缓存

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

# 适配器管理
python -m shadowclone adapter list           # 列出所有适配器
python -m shadowclone adapter info langchain # 查看适配器详情
python -m shadowclone adapter create langchain --json  # 创建适配器实例
python -m shadowclone adapter test claude --api-key xxx  # 测试连接
```

---

## 项目结构

```
shadowclone-x/
├── src/
│   ├── memory_pool/       # 核心记忆池模块
│   │   ├── __init__.py
│   │   ├── models.py      # 数据模型
│   │   ├── storage.py     # SQLite 存储引擎
│   │   ├── index.py       # FAISS 向量索引
│   │   ├── pool.py        # 统一接口 (+ write_batch)
│   │   └── performance.py # ⭐ 性能优化 (连接池/缓存/批量写入)
│   ├── permissions/       # 权限系统 (Phase 2)
│   │   ├── manager.py
│   │   ├── namespace_manager.py
│   │   └── conflict_resolver.py
│   ├── hallucination/     # 防幻觉模块 (Phase 3)
│   │   ├── verifier.py
│   │   ├── confidence.py
│   │   ├── trace.py
│   │   └── detector.py
│   ├── adapters/          # 跨平台适配器 (Phase 4) - 13 个
│   │   ├── base.py
│   │   ├── factory.py
│   │   ├── hermes.py      # Hermes Agent
│   │   ├── claude.py      # Claude API
│   │   ├── claude_code.py # Claude Code CLI
│   │   ├── openai.py      # OpenAI API
│   │   ├── codex.py       # Codex CLI
│   │   ├── langchain.py   # LangChain
│   │   ├── langgraph.py   # LangGraph
│   │   ├── autogen.py     # AutoGen
│   │   ├── dify.py        # Dify
│   │   ├── cursor.py      # Cursor IDE
│   │   ├── openclaw.py    # OpenClaw
│   │   ├── openhuman.py   # OpenHuman
│   │   └── mcp.py         # ⭐ MCP 协议
│   ├── reflux/            # ⭐ 记忆回流 (Phase 5)
│   │   ├── __init__.py
│   │   ├── models.py      # 回流模型
│   │   ├── policy.py      # 策略管理器
│   │   ├── engine.py      # 回流引擎
│   │   └── scheduler.py   # 调度器
│   └── cli/
│       └── main.py        # 命令行工具
├── tests/
│   ├── unit/              # 单元测试
│   │   ├── test_storage.py
│   │   ├── test_permissions.py
│   │   ├── test_hallucination.py
│   │   ├── test_adapters.py
│   │   └── test_reflux.py # ⭐ 新增
│   └── integration/       # 集成测试
│       ├── test_integration.py
│       └── test_scenarios.py # ⭐ 新增
├── docs/
│   ├── adapters-guide.md  # 适配器使用指南
│   └── phase5-dev-log.md  # ⭐ Phase 5 开发日志
├── config/
├── docker/
├── scripts/
│   └── demo.py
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

## Phase 4 完成内容 (v0.3.0)

| 模块 | 文件 | 功能 |
|------|------|------|
| 适配器基类 | `adapters/base.py` | 抽象基类、通用配置、消息/上下文格式、响应类型 |
| Hermes 适配器 | `adapters/hermes.py` | Hermes Agent stdio 协议、JSON-RPC、工具调用 |
| Claude 适配器 | `adapters/claude.py` | Anthropic Claude API、工具使用、流式响应、Assistants API |
| Claude Code 适配器 | `adapters/claude_code.py` | Claude Code CLI、stdio 通信、代码执行 |
| OpenAI 适配器 | `adapters/openai.py` | OpenAI Chat Completions、Assistants API、函数调用 |
| Codex 适配器 | `adapters/codex.py` | OpenAI Codex CLI、stdio 通信、代码执行 |
| LangChain 适配器 | `adapters/langchain.py` | LangChain 框架、Tool 协议、Agent 执行 |
| LangGraph 适配器 | `adapters/langgraph.py` | LangGraph 图结构、状态管理、多Agent编排 |
| AutoGen 适配器 | `adapters/autogen.py` | Microsoft AutoGen、多Agent对话、组管理 |
| Dify 适配器 | `adapters/dify.py` | Dify 低代码平台、工作流、知识库 |
| Cursor 适配器 | `adapters/cursor.py` | Cursor IDE、代码库访问、编辑操作 |
| OpenClaw 适配器 | `adapters/openclaw.py` | OpenClaw 开源平台、工具注册、记忆同步 |
| OpenHuman 适配器 | `adapters/openhuman.py` | OpenHuman 行为模拟、记忆注入、场景重现 |
| **MCP 适配器** | `adapters/mcp.py` | **MCP 协议通用适配器、JSON-RPC 2.0、工具/资源/提示词** ⭐ |
| 适配器工厂 | `adapters/factory.py` | 统一创建接口、适配器注册表、便捷函数 |
| 单元测试 | `tests/unit/test_adapters.py` | 32个测试用例，全部通过 |
## Phase 4 完成内容 (v0.3.0)

| 模块 | 文件 | 功能 |
|------|------|------|
| 适配器基类 | `adapters/base.py` | 抽象基类、通用配置、消息/上下文格式、响应类型 |
| Hermes 适配器 | `adapters/hermes.py` | Hermes Agent stdio 协议、JSON-RPC、工具调用 |
| Claude 适配器 | `adapters/claude.py` | Anthropic Claude API、工具使用、流式响应、Assistants API |
| Claude Code 适配器 | `adapters/claude_code.py` | Claude Code CLI、stdio 通信、代码执行 |
| OpenAI 适配器 | `adapters/openai.py` | OpenAI Chat Completions、Assistants API、函数调用 |
| Codex 适配器 | `adapters/codex.py` | OpenAI Codex CLI、stdio 通信、代码执行 |
| LangChain 适配器 | `adapters/langchain.py` | LangChain 框架、Tool 协议、Agent 执行 |
| LangGraph 适配器 | `adapters/langgraph.py` | LangGraph 图结构、状态管理、多 Agent 编排 |
| AutoGen 适配器 | `adapters/autogen.py` | Microsoft AutoGen、多 Agent 对话、组管理 |
| Dify 适配器 | `adapters/dify.py` | Dify 低代码平台、工作流、知识库 |
| Cursor 适配器 | `adapters/cursor.py` | Cursor IDE、代码库访问、编辑操作 |
| OpenClaw 适配器 | `adapters/openclaw.py` | OpenClaw 开源平台、工具注册、记忆同步 |
| OpenHuman 适配器 | `adapters/openhuman.py` | OpenHuman 行为模拟、记忆注入、场景重现 |
| **MCP 适配器** | `adapters/mcp.py` | **MCP 协议通用适配器、JSON-RPC 2.0、工具/资源/提示词** |
| 适配器工厂 | `adapters/factory.py` | 统一创建接口、适配器注册表、便捷函数 |
| 单元测试 | `tests/unit/test_adapters.py` | 32 个测试用例，全部通过 |
| 集成测试 | `tests/integration/test_integration.py` | 20 个集成测试用例 |
| 使用指南 | `docs/adapters-guide.md` | 13 个适配器的详细使用文档 |

## Phase 5 完成内容 (v0.4.0) ⭐

| 模块 | 文件 | 功能 |
|------|------|------|
| 回流模型 | `reflux/models.py` | RefluxEntry, RefluxStrategy, RefluxConfig |
| 策略管理器 | `reflux/policy.py` | 策略注册/注销/启用/禁用/优先级/冲突检测 |
| 回流引擎 | `reflux/engine.py` | 扫描→过滤→执行→记录回流流程 |
| 调度器 | `reflux/scheduler.py` | 定时调度、事件触发、默认任务 |
| 性能优化 | `memory_pool/performance.py` | 连接池、内存缓存、批量写入器、性能监控 |
| 批量写入 | `memory_pool/pool.py` | `write_batch()` 方法 |
| 场景测试 | `tests/integration/test_scenarios.py` | 跨 Agent/仓库/财务协同场景验证 |
| 回流测试 | `tests/unit/test_reflux.py` | 27 个回流单元测试 |
| 开发日志 | `docs/phase5-dev-log.md` | Phase 5 详细开发记录 |

---

## 测试状态

### Phase 5: 回流与场景验证 (新增)

```
tests/unit/test_reflux.py::TestRefluxEntry::test_entry_creation PASSED
tests/unit/test_reflux.py::TestRefluxStrategy::test_default_l2_to_l1_strategy PASSED
tests/unit/test_reflux.py::TestRefluxPolicyManager::test_default_strategies_loaded PASSED
tests/unit/test_reflux.py::TestRefluxEngine::test_engine_initialization PASSED
tests/unit/test_reflux.py::TestRefluxScheduler::test_scheduler_initialization PASSED
tests/unit/test_reflux.py::TestRefluxIntegration::test_full_reflux_workflow PASSED
...
============================== 27 passed ==============================

tests/integration/test_scenarios.py::TestCrossAgentCollaboration::test_multi_agent_task_sharing PASSED
tests/integration/test_scenarios.py::TestMultiWarehouseCollaboration::test_warehouse_data_sync PASSED
tests/integration/test_scenarios.py::TestFinanceDepartmentCollaboration::test_budget_approval_workflow PASSED
tests/integration/test_scenarios.py::TestRefluxInCollaboration::test_task_completion_triggers_reflux PASSED
...
============================== 10 passed ==============================
```

**总计: 125 个测试用例全部通过 (Unit 98 + Integration 27)**

---

## 下一步 (Phase 6)

| Phase | 内容 | 预计周期 |
|-------|------|----------|
| ~~**Phase 2**~~ | ~~权限与隔离~~ | ~~2-3 周~~ ✅已完成 |
| ~~**Phase 3**~~ | ~~防幻觉机制~~ | ~~2-3 周~~ ✅已完成 |
| ~~**Phase 4**~~ | ~~跨平台适配器~~ | ~~3-4 周~~ ✅已完成 |
| ~~**Phase 5**~~ | ~~记忆回流 + 场景验证 + 性能优化~~ | ~~2-3 周~~ ✅已完成 |
| **Phase 6** | 自动化回流 + 性能基准 + Docker 部署 | 2-3 周 |

### Phase 6 计划

1. **自动化回流增强**
   - 事件驱动回流（任务完成、置信度变化）
   - 回流优先级队列
   - 回流失败重试机制

2. **性能基准测试**
   - 大批量写入性能测试（10 万+ 条目）
   - 向量搜索性能测试
   - 并发读写压力测试

3. **Docker 部署**
   - Dockerfile + docker-compose
   - 生产环境配置
   - 监控和日志

4. **生产环境加固**
   - 数据库备份策略
   - 故障恢复机制
   - 安全加固

---

## 更新日志

### v0.5.0 (2026-06-01) - Phase 6 完成

**新功能**：
- 事件系统：事件总线、事件优先级队列、异步事件处理
- 回流优先级队列：任务优先级管理、失败重试（指数退避）
- 事件驱动回流：任务完成自动触发、高置信度立即回流
- 性能基准测试：写入/搜索/并发性能测试工具
- Docker 部署：Dockerfile + docker-compose 生产环境配置
- 生产环境加固：数据库备份/恢复、审计日志、完整性检查

**改进**：
- 事件系统修复：Condition 锁竞争问题
- 优先级队列修复：异步锁正确性
- 回流调度器修复：事件循环兼容性

**测试**：
- 事件总线测试 ✅
- 优先级队列测试 ✅
- 回流调度器测试 ✅
- 总计新增测试 50+ 用例

---

### v0.4.0 (2026-05-31) - Phase 5 完成

---

## 技术栈
- **存储**: SQLite + WAL模式
- **向量索引**: FAISS (IndexFlatIP)
- **嵌入模型**: all-MiniLM-L6-v2 (384维)
- **语言**: Python 3.10+
- **协议**: MCP (Model Context Protocol) 2024-11-05

---

## 许可证

MIT License
