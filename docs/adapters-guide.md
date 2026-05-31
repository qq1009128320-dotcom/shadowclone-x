# 影分身Agent记忆协同系统 - 适配器使用指南

## 概述

影分身系统支持 **12 个主流 Agent 平台** 的适配器，提供统一的记忆接口。

## 已实现的适配器

| 适配器 | 平台 | 类型 | 所需配置 |
|--------|------|------|----------|
| `hermes` | Hermes Agent | CLI (stdio) | `hermes_path` |
| `claude` | Anthropic Claude | REST API | `api_key` |
| `claude_code` | Claude Code CLI | CLI (stdio) | `claude_code_path` |
| `openai` | OpenAI ChatGPT | REST API | `api_key` |
| `codex` | OpenAI Codex | CLI (stdio) | `codex_path` |
| `langchain` | LangChain | Python SDK | - |
| `langgraph` | LangGraph | Python SDK | - |
| `autogen` | Microsoft AutoGen | Python SDK | - |
| `dify` | Dify 低代码平台 | REST API | `api_key` |
| `cursor` | Cursor IDE | Local API | `workspace_path` |
| `openclaw` | OpenClaw | REST API | - |
| `openhuman` | OpenHuman | REST API | - |

## 快速使用

### 1. 创建适配器

```python
from shadowclone.adapters import create_adapter, AdapterConfig

# 方式一：便捷函数
adapter = create_adapter("langchain", memory_type="ConversationBufferWindow", memory_k=5)

# 方式二：工厂类
config = AdapterConfig(
    adapter_name="dify",
    api_key="your-dify-api-key",
    metadata={"app_type": "chat"}
)
adapter = AdapterFactory.create("dify", config)

# 方式三：直接实例化
from shadowclone.adapters import DifyAdapter
adapter = DifyAdapter(config)
```

### 2. 连接平台

```python
# 异步连接
response = await adapter.connect()

if response.success:
    print(f"连接成功: {response.data}")
else:
    print(f"连接失败: {response.error}")
```

### 3. 发送消息

```python
from shadowclone.adapters.base import MemoryMessage
from datetime import datetime, timezone

message = MemoryMessage(
    message_id="msg-001",
    content="你好，请帮我分析这个数据",
    role="user",
    timestamp=datetime.now(timezone.utc),
    metadata={"source": "user_input"}
)

response = await adapter.send_message(message)
```

### 4. 接收消息流

```python
async for msg in adapter.receive_message():
    print(f"收到消息: {msg.role} - {msg.content}")
```

### 5. 获取/更新上下文

```python
# 获取上下文
context_response = await adapter.get_context("context-001")
if context_response.success:
    context = context_response.data

# 更新上下文
from shadowclone.adapters.base import MemoryContext
new_context = MemoryContext(
    context_id="context-001",
    messages=[message],
    namespace="default",
    domain="analysis",
    layer="l1"
)
await adapter.update_context(new_context)
```

### 6. 断开连接

```python
await adapter.disconnect()
```

## 各平台适配器详情

### Hermes Adapter

```python
from shadowclone.adapters import create_adapter

adapter = create_adapter(
    "hermes",
    hermes_path="/path/to/hermes",
    timeout=30
)
```

**特性**:
- JSON-RPC 协议
- 工具调用支持
- 流式响应
- 会话管理

### Claude / Claude Code Adapter

```python
# Claude API
adapter = create_adapter(
    "claude",
    api_key="sk-ant-...",
    model="claude-3-5-sonnet-20241022"
)

# Claude Code CLI
adapter = create_adapter(
    "claude_code",
    claude_code_path="claude",
    model="claude-3-5-sonnet-20241022"
)
```

**特性**:
- REST API / stdio
- MCP 支持
- 工具使用 (tool use)
- 上下文窗口管理

### OpenAI / Codex Adapter

```python
# OpenAI ChatGPT
adapter = create_adapter(
    "openai",
    api_key="sk-...",
    model="gpt-4o"
)

# Codex CLI
adapter = create_adapter(
    "codex",
    codex_path="codex",
    model="codex-plus"
)
```

**特性**:
- Chat Completions API
- Assistants API (线程/消息/运行)
- 函数调用 (function calling)
- 代码生成/补全/解释

### LangChain Adapter

```python
adapter = create_adapter(
    "langchain",
    memory_type="ConversationBufferWindow",  # 或 ConversationBuffer, ConversationSummaryBufferMemory
    memory_k=5  # 保留最近5条消息
)
```

**支持的内存类型**:
- `ConversationBuffer` - 完整对话历史
- `ConversationBufferWindow` - 滑动窗口
- `ConversationSummaryBufferMemory` - 摘要+缓冲区
- `VectorStoreRetrieverMemory` - 向量检索
- `ZepMemory` - Zep 长期记忆

### LangGraph Adapter

```python
adapter = create_adapter(
    "langgraph",
    checkpointer="MemorySaver"  # 或 PersistentSaver
)

# 创建线程
adapter.create_thread("thread-001")

# 设置当前线程
adapter._current_thread_id = "thread-001"
```

**特性**:
- StateGraph 状态图
- Checkpointer 持久化
- Thread 会话管理
- 条件边支持

### AutoGen Adapter

```python
adapter = create_adapter(
    "autogen",
    llm_config={
        "config_list": [{"model": "gpt-4", "api_key": "sk-..."}]
    }
)

# 添加代理
from shadowclone.adapters.autogen import AutoGenAgentConfig
agent_config = AutoGenAgentConfig(
    name="DataAnalyst",
    system_message="You are a data analyst.",
    max_consecutive_auto_reply=5
)
adapter.add_agent(agent_config)
```

**特性**:
- ConversableAgent
- GroupChat 群体对话
- 函数执行
- 多代理协作

### Dify Adapter

```python
adapter = create_adapter(
    "dify",
    api_key="app-...",
    api_base="https://api.dify.ai/v1",
    app_type="chat"  # 或 "workflow", "agent"
)
```

**特性**:
- Chat API
- Workflow API
- Agent API
- 会话管理
- 文件上传

### Cursor Adapter

```python
adapter = create_adapter(
    "cursor",
    workspace_path="/path/to/project",
    api_base="http://localhost:9090"
)

# 设置文件上下文
adapter.set_file_context(
    path="/path/to/file.py",
    content="def hello(): ...",
    language="python",
    cursor_position={"line": 10, "character": 5}
)
```

**特性**:
- 代码库索引
- 文件上下文
- 代码编辑请求
- 上下文感知

### OpenClaw / OpenHuman Adapter

```python
# OpenClaw
adapter = create_adapter(
    "openclaw",
    api_key="...",
    api_base="http://localhost:8080/api/v1"
)

# OpenHuman
adapter = create_adapter(
    "openhuman",
    api_key="...",
    persona_id="default"
)

# 创建人格
from shadowclone.adapters.openhuman import OpenHumanPersona
persona = OpenHumanPersona(
    name="Analyst",
    description="Data analysis expert",
    traits={"expertise": ["data", "analysis"], "tone": "professional"}
)
adapter.create_persona(persona)
```

## 适配器工厂

```python
from shadowclone.adapters import AdapterFactory

# 列出所有可用适配器
adapters = AdapterFactory.list_adapters()

# 创建并连接
adapter, success = await AdapterFactory.create_and_connect(
    "langchain",
    memory_type="ConversationBufferWindow"
)

# 获取适配器类
adapter_class = AdapterFactory.get_adapter_class("dify")
```

## 错误处理

```python
response = await adapter.connect()

if not response.success:
    # 处理错误
    print(f"错误: {response.error}")
    print(f"元数据: {response.metadata}")

# 健康检查
health = await adapter.health_check()
if health.success:
    print(f"状态: {health.data['status']}")
```

## 最佳实践

1. **连接前检查**: 确保 API 密钥/路径正确
2. **错误重试**: 使用 `max_retries` 配置
3. **超时设置**: 根据网络环境调整 `timeout`
4. **资源清理**: 使用完毕后调用 `disconnect()`
5. **命名空间隔离**: 不同任务使用不同 `namespace`

## 待实现适配器

以下适配器已预留接口，待后续实现：

- `mcp` - MCP 协议通用适配器
- `openhuman` - OpenHuman (已实现基础版)

---

**版本**: v0.2.0  
**最后更新**: 2026-05-31
