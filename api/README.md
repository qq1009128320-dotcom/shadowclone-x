# 影分身API服务 - 快速开始

## 目录结构

```
shadowclone-x/
├── api/                    # FastAPI服务
│   ├── app/
│   │   ├── main.py         # 主应用
│   │   ├── core/           # 核心依赖（JWT/权限/记忆池）
│   │   ├── routes/         # API路由
│   │   ├── schemas/        # Pydantic模型
│   │   └── services/       # 业务服务
│   ├── config/             # 配置
│   ├── sdk/                # Python SDK
│   ├── tests/              # 测试
│   └── requirements.txt
├── web_ui/                 # Streamlit Web UI
│   └── app.py
├── src/                    # 影分身核心库
├── docker-compose.yml      # Docker编排
└── Dockerfile.*            # Docker镜像
```

## 快速启动

### 方式1：直接运行（推荐开发）

```bash
# 启动API服务（端口8001）
cd /home/administrator/shadowclone-x/api
PYTHONPATH="/home/administrator/shadowclone-x/src:/home/administrator/shadowclone-x/api" \
    python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8001

# 启动Web UI（端口8502）
cd /home/administrator/shadowclone-x/web_ui
python3 -m streamlit run app.py --server.port 8502
```

### 方式2：Docker部署（推荐生产）

```bash
# 构建并启动
docker-compose up -d

# 访问
# API: http://localhost:8000
# Web UI: http://localhost:8502
# Swagger文档: http://localhost:8000/docs
```

## API端点

| 端点 | 方法 | 描述 |
|------|------|------|
| `/health` | GET | 健康检查 |
| `/api/v1/auth/login` | POST | 登录获取JWT令牌 |
| `/api/v1/memory/` | POST | 写入记忆 |
| `/api/v1/memory/{id}` | GET | 获取记忆 |
| `/api/v1/memory/search` | POST | 搜索记忆 |
| `/api/v1/memory/{id}` | DELETE | 删除记忆 |
| `/api/v1/stats/pool` | GET | 统计信息 |
| `/api/v1/admin/agents` | GET | 列出Agent |
| `/api/v1/admin/agents` | POST | 注册Agent |

## Python SDK

```python
from sdk import create_client

# 创建客户端（自动登录）
client = create_client("http://localhost:8001", "my-agent")

# 写入记忆
entry = client.write_memory(
    content="研发支出全部费用化",
    layer="l0",
    domain="finance",
    namespace="system",
    source_agent="my-agent",
)

# 搜索记忆
results = client.search_memory("研发", top_k=10)

# 获取统计
stats = client.get_stats()
```

## 认证

所有写/删操作需要JWT令牌：

```bash
# 获取令牌
curl -X POST http://localhost:8001/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"agent_id": "my-agent", "roles": ["commander"]}'

# 使用令牌
curl -X POST http://localhost:8001/api/v1/memory/ \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"content": "...", "layer": "l0", ...}'
```

## 权限说明

- **commander**: 可读写删除所有记忆
- **finance**: 可读写finance领域
- **customer**: 可读写customer领域
- **analyst**: 只读finance和customer领域
- **viewer**: 无权限

自动注册：首次使用的Agent会自动注册为普通角色。
