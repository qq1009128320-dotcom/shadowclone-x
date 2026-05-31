FROM python:3.11-slim

LABEL maintainer="ShadowClone Team"
LABEL version="0.4.0"
LABEL description="影分身 Agent 记忆协同系统"

# 设置环境变量
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# 设置工作目录
WORKDIR /app

# 安装系统依赖
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# 安装 Python 依赖
COPY pyproject.toml .
RUN pip install --no-cache-dir -e ".[dev]"

# 复制源代码
COPY src/ ./src/
COPY tests/ ./tests/
COPY config/ ./config/
COPY scripts/ ./scripts/
COPY README.md .

# 创建数据目录
RUN mkdir -p /app/data /app/logs

# 设置默认卷
VOLUME ["/app/data", "/app/logs"]

# 健康检查
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "from src.memory_pool import MemoryPool; print('OK')" || exit 1

# 默认命令
CMD ["python", "-m", "src.cli.main"]
