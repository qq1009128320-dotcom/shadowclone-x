# 影分身系统 - Docker 部署指南

## 快速开始

### 1. 构建镜像

```bash
cd shadowclone-x
docker build -t shadowclone-x:0.4.0 -f docker/Dockerfile .
```

### 2. 运行容器

```bash
# 使用 docker-compose
docker-compose -f docker/docker-compose.yml up -d

# 或直接运行
docker run -d \
  --name shadowclone \
  -v $(pwd)/data:/app/data \
  -v $(pwd)/logs:/app/logs \
  -p 8500:8500 \
  shadowclone-x:0.4.0
```

### 3. 查看日志

```bash
docker logs -f shadowclone
```

### 4. 进入容器

```bash
docker exec -it shadowclone bash
```

---

## 配置说明

### 环境变量

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `MEMORY_DB_PATH` | `/app/data/memory.db` | 数据库路径 |
| `LOG_LEVEL` | `INFO` | 日志级别 |
| `REFLOW_ENABLED` | `true` | 是否启用回流 |
| `REFLOW_INTERVAL_HOURS` | `1` | 回流间隔（小时） |

### 卷映射

| 容器路径 | 宿主机路径 | 说明 |
|----------|-----------|------|
| `/app/data` | `./data` | 数据库文件 |
| `/app/logs` | `./logs` | 日志文件 |
| `/app/config` | `./config` | 配置文件（只读） |

---

## 生产环境部署

### 1. 资源限制

```yaml
deploy:
  resources:
    limits:
      cpus: '2'
      memory: 2G
    reservations:
      cpus: '0.5'
      memory: 512M
```

### 2. 重启策略

```yaml
restart: unless-stopped
```

### 3. 健康检查

```yaml
healthcheck:
  test: ["CMD", "python", "-c", "from src.memory_pool import MemoryPool; print('OK')"]
  interval: 30s
  timeout: 10s
  retries: 3
```

---

## 数据备份

### 备份数据库

```bash
docker exec shadowclone cp /app/data/memory.db /app/data/memory.db.backup
```

### 恢复数据库

```bash
docker cp ./memory.db.backup shadowclone:/app/data/memory.db
```

---

## 监控

### 查看容器状态

```bash
docker stats shadowclone
```

### 查看资源使用

```bash
docker inspect shadowclone --format='{{.HostConfig.Memory}}'
```

---

## 故障排查

### 容器无法启动

```bash
# 查看日志
docker logs shadowclone

# 检查配置
docker exec shadowclone cat /app/config/settings.yaml
```

### 数据库损坏

```bash
# 备份旧数据
docker exec shadowclone cp /app/data/memory.db /app/data/memory.db.corrupted

# 重新初始化
docker exec shadowclone python -m src.cli.main init --db-path /app/data/memory.db
```

### 内存不足

```bash
# 增加内存限制
docker update --memory="4g" shadowclone
```
