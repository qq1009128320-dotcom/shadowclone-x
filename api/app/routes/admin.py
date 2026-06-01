"""
影分身API服务 - 管理路由
"""
from fastapi import APIRouter, Depends, HTTPException, status
from typing import List

from app.schemas.models import (
    AgentRoleCreate,
    AgentRoleResponse,
    PermissionGrantRequest,
    PermissionRevokeRequest,
    SuccessResponse,
    ErrorResponse,
)
from app.core.dependencies import (
    get_permission_system,
    check_write_permission,
    get_current_agent,
    convert_permission_level,
    require_role,
)

router = APIRouter()


@router.get(
    "/agents",
    response_model=List[AgentRoleResponse],
    summary="列出所有Agent",
    description="列出所有已注册的Agent及其权限",
)
async def list_agents(
    perm_system=Depends(get_permission_system),
):
    """列出所有Agent"""
    agents = perm_system.list_agents()
    return [
        AgentRoleResponse(
            agent_id=a["agent_id"],
            roles=a["roles"],
            domains=a["domains"],
            permissions={k: str(v) for k, v in a["permissions"].items()},
        )
        for a in agents
    ]


@router.post(
    "/agents",
    response_model=AgentRoleResponse,
    summary="注册Agent",
    description="注册新的Agent角色",
)
async def register_agent(
    request: AgentRoleCreate,
    agent_id: str = Depends(require_role("commander")),
    perm_system=Depends(get_permission_system),
):
    """注册新Agent"""
    role = perm_system.register_agent(
        agent_id=request.agent_id,
        roles=set(request.roles) if request.roles else None,
        domains=set(request.domains) if request.domains else None,
        permissions={
            k: convert_permission_level(v)
            for k, v in (request.permissions or {}).items()
        },
    )
    
    return AgentRoleResponse(
        agent_id=role.agent_id,
        roles=list(role.roles),
        domains=list(role.domains),
        permissions={k: v.name.lower() for k, v in role.permissions.items()},
    )


@router.post(
    "/agents/{agent_id}/grant",
    response_model=SuccessResponse,
    summary="授予权限",
    description="授予Agent某领域的权限",
)
async def grant_permission(
    request: PermissionGrantRequest,
    agent_id: str = Depends(require_role("commander")),
    perm_system=Depends(get_permission_system),
):
    """授予权限"""
    result = perm_system.grant_permission(
        agent_id=request.agent_id,
        domain=request.domain,
        level=convert_permission_level(request.level),
    )
    
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Agent '{request.agent_id}' not found",
        )
    
    return SuccessResponse(
        success=True,
        message=f"Permission granted: {request.agent_id} -> {request.domain} ({request.level.value})",
    )


@router.post(
    "/agents/{agent_id}/revoke",
    response_model=SuccessResponse,
    summary="撤销权限",
    description="撤销Agent某领域的权限",
)
async def revoke_permission(
    request: PermissionRevokeRequest,
    agent_id: str = Depends(require_role("commander")),
    perm_system=Depends(get_permission_system),
):
    """撤销权限"""
    result = perm_system.revoke_permission(
        agent_id=request.agent_id,
        domain=request.domain,
    )
    
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Agent '{request.agent_id}' not found or no permission for '{request.domain}'",
        )
    
    return SuccessResponse(
        success=True,
        message=f"Permission revoked: {request.agent_id} -> {request.domain}",
    )


@router.get(
    "/agents/{agent_id}/domains",
    response_model=List[str],
    summary="获取可访问领域",
    description="获取Agent可访问的所有领域",
)
async def get_agent_domains(
    agent_id: str,
    agent: str = Depends(get_current_agent),
    perm_system=Depends(get_permission_system),
):
    """获取Agent可访问的领域"""
    domains = perm_system.get_accessible_domains(agent_id)
    return list(domains)
