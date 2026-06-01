"""
影分身API服务 - 核心依赖
"""
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from typing import Optional, Dict
import time
from collections import defaultdict
import jwt

from config.settings import settings
from app.schemas.models import MemoryLayer, PermissionLevel


# ============================================================
# JWT 认证
# ============================================================

security = HTTPBearer()


def create_access_token(agent_id: str, roles: Optional[list] = None) -> str:
    """创建JWT访问令牌"""
    payload = {
        "sub": agent_id,
        "roles": roles or [],
        "exp": time.time() + settings.JWT_EXPIRATION_MINUTES * 60,
        "iat": time.time(),
    }
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token


def verify_token(credentials: HTTPAuthorizationCredentials = Depends(security)) -> Dict:
    """验证JWT令牌"""
    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM]
        )
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
            headers={"WWW-Authenticate": "Bearer"},
        )


def get_current_agent(payload: Dict = Depends(verify_token)) -> str:
    """获取当前Agent ID"""
    return payload["sub"]


def require_role(required_role: str):
    """依赖：要求特定角色"""
    async def dependency(payload: Dict = Depends(verify_token)):
        roles = payload.get("roles", [])
        if required_role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Required role '{required_role}' not found",
            )
        return payload
    return dependency


# ============================================================
# 速率限制
# ============================================================

class RateLimiter:
    """基于IP的速率限制器"""
    
    def __init__(self, max_requests: int, window_seconds: int):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._requests: Dict[str, list] = defaultdict(list)
    
    def is_allowed(self, client_ip: str) -> bool:
        """检查是否允许请求"""
        now = time.time()
        # 清理过期请求
        self._requests[client_ip] = [
            t for t in self._requests[client_ip]
            if now - t < self.window_seconds
        ]
        
        if len(self._requests[client_ip]) >= self.max_requests:
            return False
        
        self._requests[client_ip].append(now)
        return True
    
    def get_remaining(self, client_ip: str) -> int:
        """获取剩余请求数"""
        now = time.time()
        self._requests[client_ip] = [
            t for t in self._requests[client_ip]
            if now - t < self.window_seconds
        ]
        return max(0, self.max_requests - len(self._requests[client_ip]))


# 全局速率限制器
rate_limiter = RateLimiter(
    max_requests=settings.RATE_LIMIT_REQUESTS,
    window_seconds=settings.RATE_LIMIT_WINDOW
)


async def rate_limit_dependency(request: Request):
    """速率限制中间件依赖"""
    client_ip = request.client.host if request.client else "unknown"
    
    if not rate_limiter.is_allowed(client_ip):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded. {settings.RATE_LIMIT_REQUESTS} requests per {settings.RATE_LIMIT_WINDOW}s",
            headers={
                "X-RateLimit-Limit": str(settings.RATE_LIMIT_REQUESTS),
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Reset": str(int(time.time()) + settings.RATE_LIMIT_WINDOW),
            },
        )
    
    # 添加速率限制头
    remaining = rate_limiter.get_remaining(client_ip)
    request.state.rate_limit_remaining = remaining
    return True


# ============================================================
# 记忆池依赖
# ============================================================

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', '..'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', '..', 'src'))

from memory_pool.pool import MemoryPool
from memory_pool.models import MemoryLayer as SCMemoryLayer
from permissions.manager import PermissionSystem, PermissionLevel as SCPermissionLevel


class PoolDependency:
    """记忆池单例依赖"""
    
    def __init__(self):
        self._pool: Optional[MemoryPool] = None
    
    def get_pool(self) -> MemoryPool:
        if self._pool is None:
            self._pool = MemoryPool(settings.MEMORY_DB_PATH)
        return self._pool
    
    def close(self):
        if self._pool:
            self._pool.close()


pool_dependency = PoolDependency()


def get_memory_pool() -> MemoryPool:
    """获取记忆池实例"""
    return pool_dependency.get_pool()


class PermissionDependency:
    """权限系统单例依赖"""
    
    def __init__(self):
        self._system: Optional[PermissionSystem] = None
    
    def get_system(self) -> PermissionSystem:
        if self._system is None:
            self._system = PermissionSystem()
        return self._system


permission_dependency = PermissionDependency()


def get_permission_system() -> PermissionSystem:
    """获取权限系统实例"""
    return permission_dependency.get_system()


# ============================================================
# 权限检查依赖
# ============================================================

def check_read_permission(
    agent_id: str = Depends(get_current_agent),
    perm_system: PermissionSystem = Depends(get_permission_system),
):
    """检查读权限 - 简化版：自动注册未注册agent"""
    role = perm_system.get_agent_role(agent_id)
    if not role:
        # 自动注册
        perm_system.register_agent(agent_id)
    return agent_id


def check_write_permission(
    agent_id: str = Depends(get_current_agent),
    perm_system: PermissionSystem = Depends(get_permission_system),
):
    """检查写权限 - 简化版：自动注册未注册agent"""
    role = perm_system.get_agent_role(agent_id)
    if not role:
        # 自动注册
        perm_system.register_agent(agent_id)
    return agent_id


def check_delete_permission(
    agent_id: str = Depends(get_current_agent),
    perm_system: PermissionSystem = Depends(get_permission_system),
):
    """检查删除权限 - 简化版：commander可删除"""
    role = perm_system.get_agent_role(agent_id)
    if not role or not role.is_commander():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Delete permission denied - requires commander role",
        )
    return agent_id


# ============================================================
# 工具函数
# ============================================================

def convert_layer(layer: MemoryLayer) -> SCMemoryLayer:
    """转换Pydantic层到ShadowClone层"""
    return SCMemoryLayer(layer.value)


def convert_permission_level(level: PermissionLevel) -> SCPermissionLevel:
    """转换Pydantic权限到ShadowClone权限"""
    return SCPermissionLevel(level.value)
