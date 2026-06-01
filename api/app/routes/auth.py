"""
影分身API服务 - 认证路由
"""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from app.core.dependencies import create_access_token, verify_token
from app.schemas.models import SuccessResponse, ErrorResponse

router = APIRouter()


class TokenRequest(BaseModel):
    """令牌请求"""
    agent_id: str
    roles: list = []


class TokenResponse(BaseModel):
    """令牌响应"""
    access_token: str
    token_type: str = "bearer"
    expires_in: int


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="登录获取令牌",
    description="为Agent生成JWT访问令牌",
)
async def login(request: TokenRequest):
    """登录获取JWT令牌"""
    if not request.agent_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="agent_id is required",
        )
    
    token = create_access_token(
        agent_id=request.agent_id,
        roles=request.roles,
    )
    
    # 从配置获取过期时间（秒）
    from config.settings import settings
    expires_in = settings.JWT_EXPIRATION_MINUTES * 60
    
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in=expires_in,
    )


@router.get(
    "/verify",
    summary="验证令牌",
    description="验证当前JWT令牌是否有效",
)
async def verify_token_endpoint(payload: dict = Depends(verify_token)):
    """验证令牌"""
    return {
        "valid": True,
        "agent_id": payload["sub"],
        "roles": payload.get("roles", []),
    }


@router.post(
    "/logout",
    response_model=SuccessResponse,
    summary="登出",
    description="登出（客户端删除令牌）",
)
async def logout():
    """登出"""
    # JWT是无状态的，登出由客户端处理
    return SuccessResponse(
        success=True,
        message="Logged out successfully (client should delete token)",
    )
