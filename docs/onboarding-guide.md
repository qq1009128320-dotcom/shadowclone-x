# 影分身接入教程 — Hermes + OpenClaw 协同测试

> 目标：让当前设备的 Hermes 和另一台设备的 OpenClaw 通过影分身系统共享记忆

---

## 架构一览

```
┌─────────────────────────────┐    ┌─────────────────────────────┐
│  设备 A (当前设备)           │    │  设备 B (另一台电脑)        │
│                             │    │                             │
│  Hermes Agent ───┐         │    │  OpenClaw ───┐              │
│                  │         │    │              │              │
│                  ▼         │    │              ▼              │
│  Python SDK      │         │    │  Python SDK   │             │
│  (shadowclone)   │         │    │  (shadowclone)│             │
│                  │         │    │              │              │
└──────────────────┼─────────┘    └──────────────┼──────────────┘
                   │                              │
                   │         HTTPS / 内网         │
                   └──────────────┬──────────────┘
                                  │
                                  ▼
                   ┌──────────────────────────────┐
                   │  影分身 API 服务 (8001)       │
                   │                              │
                   │  ┌────────────────────────┐  │
                   │  │  L0 全局记忆           │  │
                   │  │  L1 领域记忆           │  │
                   │  │  L2 任务记忆           │  │
                   │  └────────────────────────┘  │
                   │                              │
                   │  Hermes 适配器 → 读写记忆     │
                   │  OpenClaw 适配器 → 读写记忆   │
                   └──────────────────────────────┘
```

---

## 第一步：启动影分身服务端

### 1.1 在服务器上启动 API

```bash
# 进入项目目录
cd /home/administrator/shadowclone-x

# 启动 API 服务（默认端口 8001）
cd api && PYTHONPATH="../src:." python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8001
```

> 参数说明：
> - `--host 0.0.0.0` — 允许局域网其他设备访问
> - `--port 8001` — API 端口

### 1.2 确认服务运行

```bash
# 在服务器上访问
curl http://localhost:8001/health

# 预期返回：
# {"status": "healthy", "version": "1.0.0"}
```

### 1.3 获取服务器 IP

```bash
# 查看内网 IP
ip addr show | grep "inet " | grep -v 127.0.0.1

# 示例输出：inet 192.168.1.100/24 ...
# 记下这个 IP，客户端需要用它连接
```

> **跨外网访问？** 如果两台设备不在同一局域网：
> - 方案 A：使用 [Tailscale](https://tailscale.com) 组建虚拟局域网
> - 方案 B：使用 [ngrok](https://ngrok.com) 暴露内网端口

---

## 第二步：设备 A 的 Hermes 接入

Hermes 在当前设备（设备 A）上运行，通过 Python SDK 直接连接 API。

### 2.1 安装 SDK

```bash
# 在 shadowclone-x 项目根目录
cd /home/administrator/shadowclone-x

# 安装 SDK 依赖
pip install requests  # SDK 依赖

# 验证 SDK 可用
python3 -c "from api.sdk.client import ShadowCloneClient, create_client; print('SDK OK')"
```

### 2.2 测试连接（在 Hermes 中运行）

下面是一个 Python 测试脚本，你可以在 Hermes 的对话中让我执行，也可以在终端直接运行。

```python
# test_hermes_connect.py
import sys
sys.path.insert(0, "/home/administrator/shadowclone-x")

from api.sdk.client import create_client

# 连接 API（替换为实际 IP）
SERVER_IP = "127.0.0.1"  # 同机测试用 127.0.0.1
client = create_client(
    base_url=f"http://{SERVER_IP}:8001",
    agent_id="hermes-agent",
)

# 写入一条记忆
entry = client.write_memory(
    content="Hermes 已完成 Phase 2 测试，结果正常。",
    layer="l1",
    domain="testing",
    namespace="hermes",
    source_agent="hermes-agent",
    tags=["hermes", "phase2"],
    confidence=0.9,
)
print(f"✅ 写入成功: {entry.id}")

# 搜索记忆
results = client.search_memory(query="Phase", domain="testing")
print(f"✅ 搜索到 {len(results)} 条结果")
for r in results:
    print(f"   [{r.source_agent}] {r.content[:60]}...")
```

运行方式：

```bash
cd /home/administrator/shadowclone-x
python3 test_hermes_connect.py
```

---

## 第三步：设备 B 的 OpenClaw 接入

> 假设设备 B 的 IP 为 `192.168.1.200`

### 3.1 复制 SDK 到设备 B

```bash
# 在设备 B 上操作

# 方案 A：从 Git 仓库拉取
git clone https://github.com/qq1009128320-dotcom/shadowclone-x.git
cd shadowclone-x

# 方案 B：直接从服务器 scp（如果没上 git）
scp -r administrator@192.168.1.100:/home/administrator/shadowclone-x/api/sdk ./sdk
```

### 3.2 安装依赖

```bash
pip install requests
```

### 3.3 创建 OpenClaw 连接脚本

在设备 B 上创建 `openclaw_test.py`：

```python
# openclaw_test.py
import sys
sys.path.insert(0, ".")  # 当前目录

# 如果 SDK 是独立拷贝的
from sdk.client import create_client

# 如果从完整项目运行
# from api.sdk.client import create_client

# 连接服务器（替换为设备 A 的 IP）
SERVER_IP = "192.168.1.100"  # 设备 A 的 IP
client = create_client(
    base_url=f"http://{SERVER_IP}:8001",
    agent_id="openclaw-agent",
)

# 检查服务器健康
import requests
resp = requests.get(f"http://{SERVER_IP}:8001/health")
print(f"服务器状态: {resp.json()}")

# 写入一条记忆（从 OpenClaw 的视角）
entry = client.write_memory(
    content="OpenClaw 已成功接入影分身系统，开始协同测试。",
    layer="l1",
    domain="testing",
    namespace="openclaw",
    source_agent="openclaw-agent",
    tags=["openclaw", "onboarding"],
    confidence=0.85,
)
print(f"✅ OpenClaw 写入成功: {entry.id}")

# 搜索 Hermes 之前写入的记忆
results = client.search_memory(query="Phase", domain="testing")
print(f"✅ 搜索到 {len(results)} 条结果")
for r in results:
    print(f"   [{r.source_agent}] {r.content[:60]}...")
```

运行：

```bash
cd /path/to/sdk
python3 openclaw_test.py
```

---

## 第四步：协同测试

### 4.1 基础测试：Hermes 写 → OpenClaw 读

| 步骤 | 操作 | 预期 |
|------|------|------|
| 1 | Hermes 写入 L1/testing 记忆 | ✅ 返回 entry_id |
| 2 | OpenClaw 搜索 "testing" | ✅ 搜到 Hermes 写入的内容 |

### 4.2 反向测试：OpenClaw 写 → Hermes 读

| 步骤 | 操作 | 预期 |
|------|------|------|
| 1 | OpenClaw 写入 L1/testing 记忆 | ✅ 返回 entry_id |
| 2 | Hermes 搜索 "testing" | ✅ 搜到 OpenClaw 写入的内容 |

### 4.3 全流程测试脚本

在 **设备 A** 上创建并运行：

```python
# test_collaboration.py
"""
影分身协同测试 — Hermes + OpenClaw 跨设备记忆共享
"""
import sys
import time
sys.path.insert(0, "/home/administrator/shadowclone-x")

from api.sdk.client import create_client, ShadowCloneClient

# 连接
client = create_client("http://127.0.0.1:8001", agent_id="hermes-agent")

print("=" * 60)
print("影分身协同测试")
print("=" * 60)

# 1. 写入 Hermes 的记忆
print("\n📝 [Hermes] 写入测试记忆...")
m1 = client.write_memory(
    content="Hermes-OpenClaw 协同测试：第1条记忆",
    layer="l1",
    domain="testing",
    namespace="hermes",
    source_agent="hermes-agent",
    tags=["test", "collaboration"],
    confidence=0.9,
)
print(f"   ✅ ID: {m1.id}")

# 2. 搜索全部 testing 领域的记忆（应包含 OpenClaw 写入的）
print("\n🔍 [Hermes] 搜索全部 testing 记忆...")
results = client.search_memory(query="协同测试", domain="testing")
print(f"   共 {len(results)} 条结果:")
for r in results:
    namespace = r.namespace or "system"
    print(f"   [{r.source_agent}]({namespace}) {r.content}")

# 3. 按来源 Agent 过滤
print("\n🔍 [Hermes] 只搜 OpenClaw 的记忆...")
openclaw_results = client.search_memory(
    query="", domain="testing", namespace="openclaw"
)
print(f"   OpenClaw 记忆: {len(openclaw_results)} 条")

hermes_results = client.search_memory(
    query="", domain="testing", namespace="hermes"
)
print(f"   Hermes 记忆: {len(hermes_results)} 条")

# 4. 统计
print("\n📊 [系统] 记忆池统计...")
stats = client.get_stats()
print(f"   总记忆数: {stats.get('storage', {}).get('total_count', 'N/A')}")
print(f"   各层级: {stats.get('storage', {}).get('entries_by_layer', {})}")
print(f"   各领域: {stats.get('storage', {}).get('top_domains', {})}")

print("\n" + "=" * 60)
print("✅ 测试完成")
print("=" * 60)
```

---

## 第五步：通过 Hermes 直接操作（在你当前的对话中）

你不需要手动运行脚本，我可以帮你直接操作。比如：

> **"帮我连接到影分身系统，写一条记忆"**

我会执行以下操作：

```python
import sys, requests
sys.path.insert(0, "/home/administrator/shadowclone-x")
from api.sdk.client import create_client

client = create_client("http://127.0.0.1:8001", agent_id="hermes-agent")
entry = client.write_memory(
    content="当前任务状态...",
    layer="l1", domain="testing",
    namespace="hermes",
    source_agent="hermes-agent",
)
print(f"写入成功: {entry.id}")
```

> **"帮我查一下OpenClaw写了什么记忆"**

```python
results = client.search_memory(query="", domain="testing", namespace="openclaw")
for r in results:
    print(f"[{r.timestamp}] {r.content}")
```

---

## 故障排查

### ❌ 连接不上服务器

```bash
# 在客户端检查网络
ping 192.168.1.100

# 检查端口
curl http://192.168.1.100:8001/health

# 如果不通：
# 1. 检查服务器防火墙
sudo ufw status
sudo ufw allow 8001

# 2. 检查服务是否在 0.0.0.0 监听
netstat -tlnp | grep 8001
# 应该显示 0.0.0.0:8001，不是 127.0.0.1:8001
```

### ❌ 搜索不到对方写的记忆

```
原因 1：namespace 不同
  → Hermes 写的时候 namespace="hermes"
  → OpenClaw 搜索时没有指定 namespace（默认搜索全部）

原因 2：权限问题
  → 确保两个 agent 都有 'testing' 域的读权限
  → 可以在 SDK 登录时加 roles 参数
```

### ❌ JWT 令牌过期

```
JWT 默认 60 分钟过期
重新登录：client.login("agent_id", roles=["commander"])
```

---

## API 速查表

| 操作 | SDK 方法 | HTTP 端点 |
|------|----------|-----------|
| 登录 | `client.login(agent_id, roles)` | POST /api/v1/auth/login |
| 写记忆 | `client.write_memory(...)` | POST /api/v1/memory/ |
| 读记忆 | `client.get_memory(entry_id)` | GET /api/v1/memory/{id} |
| 搜记忆 | `client.search_memory(query, ...)` | POST /api/v1/memory/search |
| 删记忆 | `client.delete_memory(entry_id)` | DELETE /api/v1/memory/{id} |
| 统计 | `client.get_stats()` | GET /api/v1/stats/pool |
| 列Agent | `client.list_agents()` | GET /api/v1/admin/agents |
