"""
影分身API服务 - 单元测试
"""
import pytest
from fastapi.testclient import TestClient
import sys
import os

# 添加父目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.main import app


client = TestClient(app)


class TestHealthCheck:
    """健康检查测试"""
    
    def test_health_check(self):
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "version" in data


class TestRoot:
    """根路由测试"""
    
    def test_root(self):
        response = client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert "name" in data
        assert "endpoints" in data


class TestAuth:
    """认证测试"""
    
    def test_login(self):
        response = client.post("/api/v1/auth/login", json={
            "agent_id": "test-agent-001",
            "roles": ["commander"],
        })
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"
        assert data["expires_in"] > 0
    
    def test_verify_token(self):
        # 先获取令牌
        login_resp = client.post("/api/v1/auth/login", json={
            "agent_id": "test-agent-002",
            "roles": ["finance"],
        })
        token = login_resp.json()["access_token"]
        
        # 验证令牌
        response = client.get(
            "/api/v1/auth/verify",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["valid"] is True
        assert data["agent_id"] == "test-agent-002"
    
    def test_invalid_token(self):
        response = client.get(
            "/api/v1/auth/verify",
            headers={"Authorization": "Bearer invalid-token"},
        )
        assert response.status_code == 401


class TestMemory:
    """记忆操作测试"""
    
    def test_create_memory(self):
        # 先获取令牌
        login_resp = client.post("/api/v1/auth/login", json={
            "agent_id": "test-agent-003",
            "roles": ["commander"],
        })
        token = login_resp.json()["access_token"]
        
        # 写入记忆
        response = client.post(
            "/api/v1/memory/",
            json={
                "content": "测试记忆内容",
                "layer": "l0",
                "domain": "test",
                "namespace": "system",
                "source_agent": "test-agent-003",
                "confidence": 0.9,
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        data = response.json()
        assert "id" in data
        assert data["content"] == "测试记忆内容"
    
    def test_search_memory(self):
        # 先获取令牌
        login_resp = client.post("/api/v1/auth/login", json={
            "agent_id": "test-agent-004",
            "roles": ["commander"],
        })
        token = login_resp.json()["access_token"]
        
        # 搜索
        response = client.post(
            "/api/v1/memory/search",
            json={
                "query": "测试",
                "top_k": 5,
                "use_vector": False,  # 使用关键词搜索
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        data = response.json()
        assert "results" in data
        assert "total" in data


class TestAdmin:
    """管理操作测试"""
    
    def test_list_agents(self):
        response = client.get("/api/v1/admin/agents")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        # 应该有默认角色
        assert len(data) > 0
    
    def test_register_agent(self):
        # 需要commander角色
        login_resp = client.post("/api/v1/auth/login", json={
            "agent_id": "admin-user",
            "roles": ["commander"],
        })
        token = login_resp.json()["access_token"]
        
        response = client.post(
            "/api/v1/admin/agents",
            json={
                "agent_id": "new-agent-001",
                "roles": ["analyst"],
                "domains": ["finance", "customer"],
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["agent_id"] == "new-agent-001"


class TestStats:
    """统计测试"""
    
    def test_get_stats(self):
        response = client.get("/api/v1/stats/pool")
        assert response.status_code == 200
        data = response.json()
        assert "total_entries" in data
        assert "entries_by_layer" in data


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
