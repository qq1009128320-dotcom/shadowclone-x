"""
影分身API - Python SDK
"""
import requests
from typing import Optional, List, Dict, Any
from dataclasses import dataclass


@dataclass
class MemoryEntry:
    """记忆条目"""
    id: str
    content: str
    layer: str
    domain: str
    namespace: str
    source_agent: str
    confidence: float
    timestamp: str
    tags: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None
    score: Optional[float] = None


class ShadowCloneClient:
    """影分身API客户端"""
    
    def __init__(self, base_url: str = "http://localhost:8001", token: Optional[str] = None):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self._session = requests.Session()
        if token:
            self._session.headers["Authorization"] = f"Bearer {token}"
    
    def login(self, agent_id: str, roles: Optional[List[str]] = None) -> str:
        """登录获取令牌"""
        response = self._session.post(
            f"{self.base_url}/api/v1/auth/login",
            json={"agent_id": agent_id, "roles": roles or []},
        )
        response.raise_for_status()
        self.token = response.json()["access_token"]
        self._session.headers["Authorization"] = f"Bearer {self.token}"
        return self.token
    
    def write_memory(
        self,
        content: str,
        layer: str,
        domain: str,
        namespace: str,
        source_agent: str,
        tags: Optional[List[str]] = None,
        confidence: float = 0.8,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> MemoryEntry:
        """写入记忆"""
        response = self._session.post(
            f"{self.base_url}/api/v1/memory/",
            json={
                "content": content,
                "layer": layer,
                "domain": domain,
                "namespace": namespace,
                "source_agent": source_agent,
                "tags": tags,
                "confidence": confidence,
                "metadata": metadata,
            },
        )
        response.raise_for_status()
        data = response.json()
        return MemoryEntry(
            id=data["id"],
            content=data["content"],
            layer=data["layer"],
            domain=data["domain"],
            namespace=data["namespace"],
            source_agent=data["source_agent"],
            confidence=data["confidence"],
            timestamp=data["timestamp"],
            tags=data.get("tags"),
            metadata=data.get("metadata"),
        )
    
    def get_memory(self, entry_id: str) -> MemoryEntry:
        """获取记忆"""
        response = self._session.get(f"{self.base_url}/api/v1/memory/{entry_id}")
        response.raise_for_status()
        data = response.json()
        return MemoryEntry(
            id=data["id"],
            content=data["content"],
            layer=data["layer"],
            domain=data["domain"],
            namespace=data["namespace"],
            source_agent=data["source_agent"],
            confidence=data["confidence"],
            timestamp=data["timestamp"],
            tags=data.get("tags"),
            metadata=data.get("metadata"),
        )
    
    def search_memory(
        self,
        query: str,
        layer: Optional[str] = None,
        domain: Optional[str] = None,
        namespace: Optional[str] = None,
        top_k: int = 10,
        use_vector: bool = True,
    ) -> List[MemoryEntry]:
        """搜索记忆"""
        response = self._session.post(
            f"{self.base_url}/api/v1/memory/search",
            json={
                "query": query,
                "layer": layer,
                "domain": domain,
                "namespace": namespace,
                "top_k": top_k,
                "use_vector": use_vector,
            },
        )
        response.raise_for_status()
        data = response.json()
        return [
            MemoryEntry(
                id=r["id"],
                content=r["content"],
                layer=r["layer"],
                domain=r["domain"],
                namespace=r["namespace"],
                source_agent=r["source_agent"],
                confidence=r["confidence"],
                timestamp=r["timestamp"],
                tags=r.get("tags"),
                metadata=r.get("metadata"),
                score=r.get("score"),
            )
            for r in data["results"]
        ]
    
    def delete_memory(self, entry_id: str) -> bool:
        """删除记忆"""
        response = self._session.delete(f"{self.base_url}/api/v1/memory/{entry_id}")
        response.raise_for_status()
        return response.json().get("success", False)
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计"""
        response = self._session.get(f"{self.base_url}/api/v1/stats/pool")
        response.raise_for_status()
        return response.json()
    
    def list_agents(self) -> List[Dict[str, Any]]:
        """列出所有Agent"""
        response = self._session.get(f"{self.base_url}/api/v1/admin/agents")
        response.raise_for_status()
        return response.json()


# 便捷函数
def create_client(base_url: str = "http://localhost:8001", agent_id: str = "default") -> ShadowCloneClient:
    """创建客户端并自动登录"""
    client = ShadowCloneClient(base_url)
    client.login(agent_id, roles=["commander"])
    return client
