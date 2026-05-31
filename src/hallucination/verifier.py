"""
影分身Agent记忆协同系统 - 多源验证器

多源验证：从多个独立来源交叉验证记忆内容的准确性。

验证策略：
1. 来源多样性：需要至少 N 个独立来源
2. 一致性检查：不同来源的内容是否一致
3. 来源可信度：高可信度来源的权重更高
4. 时间新鲜度：较新的来源权重更高
"""

import hashlib
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any, Set
from dataclasses import dataclass, field
from enum import Enum


class VerificationStatus(Enum):
    """验证状态"""
    VERIFIED = "verified"           # 已验证，内容可信
    PARTIALLY_VERIFIED = "partially_verified"  # 部分验证，存在不一致
    UNVERIFIED = "unverified"       # 未验证，缺乏足够来源
    CONTRADICTED = "contradicted"   # 被矛盾，存在冲突证据
    SUSPECT = "suspect"             # 可疑，需要人工审查


class SourceType(Enum):
    """来源类型"""
    PRIMARY = "primary"      # 直接来源（一手信息）
    SECONDARY = "secondary"  # 间接来源（二手信息）
    TERTIARY = "tertiary"    # 第三方来源（转述信息）
    GENERATED = "generated"  # 生成内容（AI生成等）


@dataclass
class Source:
    """信息来源"""
    source_id: str
    source_type: SourceType
    content: str
    timestamp: datetime
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def get_content_hash(self) -> str:
        """获取内容哈希"""
        return hashlib.sha256(self.content.encode()).hexdigest()[:16]
    
    def to_dict(self) -> Dict:
        return {
            "source_id": self.source_id,
            "source_type": self.source_type.value,
            "content": self.content,
            "timestamp": self.timestamp.isoformat(),
            "metadata": self.metadata,
        }


@dataclass
class VerificationResult:
    """验证结果"""
    content_hash: str
    status: VerificationStatus
    sources: List[Source]
    consensus_score: float  # 一致性得分 0-1
    confidence_boost: float  # 置信度提升值
    contradictions: List[str]  # 矛盾点列表
    recommendations: List[str]  # 建议
    verified_at: datetime
    
    def is_reliable(self) -> bool:
        """是否可信"""
        return self.status in (VerificationStatus.VERIFIED, VerificationStatus.PARTIALLY_VERIFIED)
    
    def to_dict(self) -> Dict:
        return {
            "content_hash": self.content_hash,
            "status": self.status.value,
            "sources": [s.to_dict() for s in self.sources],
            "consensus_score": self.consensus_score,
            "confidence_boost": self.confidence_boost,
            "contradictions": self.contradictions,
            "recommendations": self.recommendations,
            "verified_at": self.verified_at.isoformat(),
        }


class MultiSourceVerifier:
    """多源验证器"""
    
    # 来源类型权重
    SOURCE_WEIGHTS = {
        SourceType.PRIMARY: 1.0,
        SourceType.SECONDARY: 0.7,
        SourceType.TERTIARY: 0.4,
        SourceType.GENERATED: 0.2,
    }
    
    # 验证阈值
    MIN_SOURCES_FOR_VERIFICATION = 2  # 最少来源数
    MIN_CONSENSUS_FOR_VERIFICATION = 0.6  # 最低一致性阈值
    MIN_CONSENSUS_FOR_PARTIAL = 0.3  # 部分验证阈值
    
    def __init__(self):
        """初始化验证器"""
        self._sources: Dict[str, List[Source]] = {}  # content_hash -> sources
        self._verification_history: List[VerificationResult] = []
    
    def add_source(self, source: Source):
        """添加信息来源"""
        content_hash = source.get_content_hash()
        if content_hash not in self._sources:
            self._sources[content_hash] = []
        self._sources[content_hash].append(source)
    
    def add_sources(self, sources: List[Source]):
        """批量添加来源"""
        for source in sources:
            self.add_source(source)
    
    def verify(self, content: str, 
               min_sources: int = MIN_SOURCES_FOR_VERIFICATION,
               require_primary: bool = False) -> VerificationResult:
        """
        验证内容
        
        Args:
            content: 待验证内容
            min_sources: 最少需要的独立来源数
            require_primary: 是否要求至少一个primary来源
            
        Returns:
            VerificationResult
        """
        content_hash = hashlib.sha256(content.encode()).hexdigest()[:16]
        sources = self._sources.get(content_hash, [])
        
        # 计算一致性得分
        consensus_score = self._calculate_consensus(sources)
        
        # 检查来源多样性
        source_types = set(s.source_type for s in sources)
        unique_sources = len(sources)
        
        # 检查是否有primary来源
        has_primary = any(s.source_type == SourceType.PRIMARY for s in sources)
        
        # 确定验证状态
        contradictions = self._detect_contradictions(sources)
        
        if unique_sources == 0:
            status = VerificationStatus.UNVERIFIED
            confidence_boost = 0.0
            recommendations = ["需要添加更多来源以验证内容"]
        
        elif unique_sources < min_sources:
            status = VerificationStatus.UNVERIFIED
            confidence_boost = consensus_score * 0.1
            recommendations = [
                f"当前只有 {unique_sources} 个来源，需要至少 {min_sources} 个",
                "建议从更多独立来源获取信息",
            ]
        
        elif require_primary and not has_primary:
            status = VerificationStatus.SUSPECT
            confidence_boost = consensus_score * 0.15
            recommendations = [
                "缺乏一手来源，内容可信度存疑",
                "建议获取primary来源的直接证据",
            ]
        
        elif contradictions:
            status = VerificationStatus.CONTRADICTED
            confidence_boost = -0.2
            recommendations = [
                f"发现 {len(contradictions)} 个矛盾点",
                "建议人工审查矛盾内容",
            ]
        
        elif consensus_score >= self.MIN_CONSENSUS_FOR_VERIFICATION:
            status = VerificationStatus.VERIFIED
            confidence_boost = min(0.3, consensus_score * 0.2)
            recommendations = ["内容已通过多源验证"]
        
        elif consensus_score >= self.MIN_CONSENSUS_FOR_PARTIAL:
            status = VerificationStatus.PARTIALLY_VERIFIED
            confidence_boost = consensus_score * 0.1
            recommendations = [
                "内容部分验证，存在轻微不一致",
                "建议补充更多来源",
            ]
        
        else:
            status = VerificationStatus.SUSPECT
            confidence_boost = 0.0
            recommendations = [
                "来源间一致性较低",
                "建议进一步验证",
            ]
        
        result = VerificationResult(
            content_hash=content_hash,
            status=status,
            sources=sources,
            consensus_score=consensus_score,
            confidence_boost=confidence_boost,
            contradictions=contradictions,
            recommendations=recommendations,
            verified_at=datetime.now(timezone.utc),
        )
        
        self._verification_history.append(result)
        return result
    
    def _calculate_consensus(self, sources: List[Source]) -> float:
        """计算来源间一致性得分"""
        if len(sources) <= 1:
            return 1.0 if sources else 0.0
        
        # 基于内容相似度计算一致性
        # 简化：检查内容是否相同或高度相似
        content_hashes = [s.get_content_hash() for s in sources]
        unique_hashes = set(content_hashes)
        
        if len(unique_hashes) == 1:
            return 1.0  # 完全一致
        
        # 计算加权一致性
        total_weight = 0.0
        consistent_weight = 0.0
        
        for source in sources:
            weight = self.SOURCE_WEIGHTS.get(source.source_type, 0.5)
            total_weight += weight
            
            # 检查与其他来源的一致性
            for other in sources:
                if source.source_id != other.source_id:
                    if source.get_content_hash() == other.get_content_hash():
                        consistent_weight += weight * self.SOURCE_WEIGHTS.get(other.source_type, 0.5)
        
        return consistent_weight / (total_weight * len(sources)) if total_weight > 0 else 0.0
    
    def _detect_contradictions(self, sources: List[Source]) -> List[str]:
        """检测矛盾点"""
        contradictions = []
        
        if len(sources) < 2:
            return contradictions
        
        # 检查内容差异
        for i, s1 in enumerate(sources):
            for s2 in sources[i+1:]:
                if s1.get_content_hash() != s2.get_content_hash():
                    # 内容不同，检查是否矛盾
                    if self._is_contradictory(s1.content, s2.content):
                        contradictions.append(
                            f"来源 {s1.source_id} 与 {s2.source_id} 内容矛盾"
                        )
        
        return contradictions
    
    def _is_contradictory(self, content1: str, content2: str) -> bool:
        """检查两段内容是否矛盾"""
        # 简化：检查是否有明显的否定关系
        # 实际应用中可以使用语义相似度模型
        negation_patterns = ["不", "非", "无", "没有", "不是", "never", "no", "not"]
        
        for pattern in negation_patterns:
            if pattern in content1 and pattern not in content2:
                # 一个包含否定词，另一个不包含，可能是矛盾
                return True
        
        return False
    
    def get_verification_history(self) -> List[VerificationResult]:
        """获取验证历史"""
        return self._verification_history.copy()
    
    def get_source_stats(self) -> Dict[str, Any]:
        """获取来源统计"""
        total_sources = sum(len(s) for s in self._sources.values())
        type_counts = {}
        for source_type in SourceType:
            count = sum(
                1 for sources in self._sources.values()
                for s in sources if s.source_type == source_type
            )
            type_counts[source_type.value] = count
        
        return {
            "total_sources": total_sources,
            "unique_contents": len(self._sources),
            "by_type": type_counts,
        }


# ============================================================
# 便捷函数
# ============================================================

def create_verifier() -> MultiSourceVerifier:
    """创建多源验证器实例"""
    return MultiSourceVerifier()
