"""
影分身Agent记忆协同系统 - 幻觉检测器

幻觉检测：检测记忆中的不一致、可疑和幻觉内容。

检测类型：
1. 内部一致性：记忆内部是否存在矛盾
2. 外部一致性：记忆与其他记忆是否一致
3. 来源可信度：来源是否可靠
4. 时间合理性：时间线是否合理
5. 逻辑合理性：内容是否符合逻辑
"""

import re
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum


class DetectionSeverity(Enum):
    """检测严重程度"""
    INFO = "info"           # 信息提示
    LOW = "low"             # 低风险
    MEDIUM = "medium"       # 中等风险
    HIGH = "high"           # 高风险
    CRITICAL = "critical"   # 严重问题


class DetectionType(Enum):
    """检测类型"""
    INTERNAL_CONTRADICTION = "internal_contradiction"  # 内部矛盾
    EXTERNAL_CONTRADICTION = "external_contradiction"  # 外部矛盾
    UNVERIFIED_SOURCE = "unverified_source"            # 未验证来源
    TIME_INCONSISTENCY = "time_inconsistency"          # 时间不一致
    LOGIC_ERROR = "logic_error"                        # 逻辑错误
    LOW_CONFIDENCE = "low_confidence"                  # 低置信度
    STALE_MEMORY = "stale_memory"                      # 过时记忆
    DUPLICATE_CONTENT = "duplicate_content"            # 重复内容


@dataclass
class DetectionResult:
    """检测结果"""
    detection_id: str
    detection_type: DetectionType
    severity: DetectionSeverity
    content_id: str
    description: str
    evidence: List[str]
    recommendations: List[str]
    detected_at: datetime
    
    def to_dict(self) -> Dict:
        return {
            "detection_id": self.detection_id,
            "detection_type": self.detection_type.value,
            "severity": self.severity.value,
            "content_id": self.content_id,
            "description": self.description,
            "evidence": self.evidence,
            "recommendations": self.recommendations,
            "detected_at": self.detected_at.isoformat(),
        }


class HallucinationDetector:
    """幻觉检测器"""
    
    # 检测阈值
    LOW_CONFIDENCE_THRESHOLD = 0.3
    STALE_MEMORY_DAYS = 90
    DUPLICATE_SIMILARITY_THRESHOLD = 0.9
    
    # 逻辑检查模式
    LOGIC_PATTERNS = [
        # 时间矛盾
        r"\d{4}年\d{1,2}月.*\d{4}年\d{1,2}月",  # 两个时间
        # 数值矛盾
        r"\d+.*\d+",  # 两个数值
        # 否定词
        r"不|非|无|没有|不是|never|no|not",
    ]
    
    def __init__(self):
        """初始化检测器"""
        self._detection_history: List[DetectionResult] = []
        self._content_cache: Dict[str, Dict[str, Any]] = {}
    
    def register_content(self, content_id: str, content: str, 
                         metadata: Dict[str, Any]) -> None:
        """
        注册待检测内容
        
        Args:
            content_id: 内容ID
            content: 内容文本
            metadata: 元数据（来源、时间、置信度等）
        """
        self._content_cache[content_id] = {
            "content": content,
            "metadata": metadata,
            "registered_at": datetime.now(timezone.utc),
        }
    
    def detect_all(self, content_id: str) -> List[DetectionResult]:
        """
        执行所有检测
        
        Args:
            content_id: 内容ID
            
        Returns:
            检测结果列表
        """
        if content_id not in self._content_cache:
            return []
        
        content_info = self._content_cache[content_id]
        content = content_info["content"]
        metadata = content_info["metadata"]
        
        results = []
        
        # 执行各项检测
        results.extend(self._check_internal_contradiction(content_id, content))
        results.extend(self._check_external_contradiction(content_id, content))
        results.extend(self._check_source_credibility(content_id, metadata))
        results.extend(self._check_time_consistency(content_id, metadata))
        results.extend(self._check_logic_validity(content_id, content))
        results.extend(self._check_confidence_level(content_id, metadata))
        results.extend(self._check_memory_age(content_id, metadata))
        results.extend(self._check_duplicate_content(content_id, content))
        
        self._detection_history.extend(results)
        return results
    
    def _check_internal_contradiction(self, content_id: str, content: str) -> List[DetectionResult]:
        """检查内部矛盾"""
        results = []
        
        # 检查否定词冲突
        negation_count = 0
        for pattern in ["不", "非", "无", "没有", "不是"]:
            negation_count += content.count(pattern)
        
        if negation_count >= 3:
            results.append(DetectionResult(
                detection_id=f"int-{content_id}",
                detection_type=DetectionType.INTERNAL_CONTRADICTION,
                severity=DetectionSeverity.LOW,
                content_id=content_id,
                description=f"内容包含 {negation_count} 个否定词，可能存在内部矛盾",
                evidence=[f"否定词数量: {negation_count}"],
                recommendations=["检查内容是否存在自我否定", "确认否定词的使用场景"],
                detected_at=datetime.now(timezone.utc),
            ))
        
        # 检查时间矛盾
        time_pattern = r"\d{4}[年/-]\d{1,2}[月/-]?\d{0,2}[日]?"
        times = re.findall(time_pattern, content)
        if len(times) >= 2:
            results.append(DetectionResult(
                detection_id=f"time-{content_id}",
                detection_type=DetectionType.TIME_INCONSISTENCY,
                severity=DetectionSeverity.MEDIUM,
                content_id=content_id,
                description=f"内容包含多个时间点: {times}",
                evidence=[f"发现时间点: {times}"],
                recommendations=["确认时间线是否正确", "检查是否存在时间冲突"],
                detected_at=datetime.now(timezone.utc),
            ))
        
        return results
    
    def _check_external_contradiction(self, content_id: str, content: str) -> List[DetectionResult]:
        """检查外部矛盾（与其他记忆的冲突）"""
        # 简化：实际应用中需要与其他记忆进行语义比较
        results = []
        
        # 检查是否有明显的对立陈述
        opposing_pairs = [
            ("是", "不是"),
            ("有", "没有"),
            ("能", "不能"),
            ("会", "不会"),
        ]
        
        for yes, no in opposing_pairs:
            if yes in content and no in content:
                results.append(DetectionResult(
                    detection_id=f"ext-{content_id}-{yes}",
                    detection_type=DetectionType.EXTERNAL_CONTRADICTION,
                    severity=DetectionSeverity.HIGH,
                    content_id=content_id,
                    description=f"内容同时包含 '{yes}' 和 '{no}'",
                    evidence=[f"对立词对: {yes} vs {no}"],
                    recommendations=["检查是否存在事实错误", "需要进一步验证"],
                    detected_at=datetime.now(timezone.utc),
                ))
        
        return results
    
    def _check_source_credibility(self, content_id: str, metadata: Dict[str, Any]) -> List[DetectionResult]:
        """检查来源可信度"""
        results = []
        
        source = metadata.get("source", "unknown")
        source_type = metadata.get("source_type", "unknown")
        
        if source_type == "generated":
            results.append(DetectionResult(
                detection_id=f"src-{content_id}",
                detection_type=DetectionType.UNVERIFIED_SOURCE,
                severity=DetectionSeverity.MEDIUM,
                content_id=content_id,
                description=f"内容来源于AI生成: {source}",
                evidence=[f"来源类型: {source_type}"],
                recommendations=["需要人工验证生成内容", "建议从原始来源获取信息"],
                detected_at=datetime.now(timezone.utc),
            ))
        
        if source == "unknown" or not source:
            results.append(DetectionResult(
                detection_id=f"src-unknown-{content_id}",
                detection_type=DetectionType.UNVERIFIED_SOURCE,
                severity=DetectionSeverity.HIGH,
                content_id=content_id,
                description="内容来源未知",
                evidence=["来源字段为空"],
                recommendations=["补充来源信息", "追溯内容出处"],
                detected_at=datetime.now(timezone.utc),
            ))
        
        return results
    
    def _check_time_consistency(self, content_id: str, metadata: Dict[str, Any]) -> List[DetectionResult]:
        """检查时间一致性"""
        results = []
        
        created_at = metadata.get("created_at")
        if created_at:
            try:
                if isinstance(created_at, str):
                    created = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
                else:
                    created = created_at
                
                now = datetime.now(timezone.utc)
                if created.tzinfo is None:
                    created = created.replace(tzinfo=timezone.utc)
                
                age_days = (now - created).total_seconds() / 86400
                
                if age_days < 0:
                    results.append(DetectionResult(
                        detection_id=f"time-future-{content_id}",
                        detection_type=DetectionType.TIME_INCONSISTENCY,
                        severity=DetectionSeverity.CRITICAL,
                        content_id=content_id,
                        description="记忆创建时间在未来",
                        evidence=[f"创建时间: {created_at}"],
                        recommendations=["检查系统时间设置", "修正时间戳"],
                        detected_at=datetime.now(timezone.utc),
                    ))
            except (ValueError, TypeError):
                results.append(DetectionResult(
                    detection_id=f"time-parse-{content_id}",
                    detection_type=DetectionType.TIME_INCONSISTENCY,
                    severity=DetectionSeverity.LOW,
                    content_id=content_id,
                    description="时间戳格式无法解析",
                    evidence=[f"时间戳: {created_at}"],
                    recommendations=["修正时间戳格式"],
                    detected_at=datetime.now(timezone.utc),
                ))
        
        return results
    
    def _check_logic_validity(self, content_id: str, content: str) -> List[DetectionResult]:
        """检查逻辑有效性"""
        results = []
        
        # 检查明显的逻辑错误
        logic_errors = [
            # 循环引用
            (r"自己.*自己", "存在自我引用"),
            # 矛盾陈述
            (r"永远.*从不", "存在矛盾副词"),
            # 过度绝对
            (r"所有.*都|全部.*都", "过度绝对化表述"),
        ]
        
        for pattern, description in logic_errors:
            if re.search(pattern, content):
                results.append(DetectionResult(
                    detection_id=f"log-{content_id}",
                    detection_type=DetectionType.LOGIC_ERROR,
                    severity=DetectionSeverity.MEDIUM,
                    content_id=content_id,
                    description=description,
                    evidence=[f"匹配模式: {pattern}"],
                    recommendations=["检查表述的准确性", "避免过度绝对化"],
                    detected_at=datetime.now(timezone.utc),
                ))
        
        return results
    
    def _check_confidence_level(self, content_id: str, metadata: Dict[str, Any]) -> List[DetectionResult]:
        """检查置信度水平"""
        results = []
        
        confidence = metadata.get("confidence", 1.0)
        
        if isinstance(confidence, (int, float)):
            if confidence < self.LOW_CONFIDENCE_THRESHOLD:
                results.append(DetectionResult(
                    detection_id=f"conf-{content_id}",
                    detection_type=DetectionType.LOW_CONFIDENCE,
                    severity=DetectionSeverity.HIGH,
                    content_id=content_id,
                    description=f"置信度过低: {confidence:.2f}",
                    evidence=[f"置信度: {confidence:.2f}"],
                    recommendations=["需要更多来源验证", "降低该记忆的使用优先级"],
                    detected_at=datetime.now(timezone.utc),
                ))
        
        return results
    
    def _check_memory_age(self, content_id: str, metadata: Dict[str, Any]) -> List[DetectionResult]:
        """检查记忆年龄"""
        results = []
        
        created_at = metadata.get("created_at")
        if created_at:
            try:
                if isinstance(created_at, str):
                    created = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
                else:
                    created = created_at
                
                now = datetime.now(timezone.utc)
                if created.tzinfo is None:
                    created = created.replace(tzinfo=timezone.utc)
                
                age_days = (now - created).total_seconds() / 86400
                
                if age_days > self.STALE_MEMORY_DAYS:
                    results.append(DetectionResult(
                        detection_id=f"age-{content_id}",
                        detection_type=DetectionType.STALE_MEMORY,
                        severity=DetectionSeverity.LOW,
                        content_id=content_id,
                        description=f"记忆已过时 {age_days:.0f} 天",
                        evidence=[f"创建时间: {created_at}", f"年龄: {age_days:.0f} 天"],
                        recommendations=["考虑更新或重新验证记忆", "评估记忆是否仍然有效"],
                        detected_at=datetime.now(timezone.utc),
                    ))
            except (ValueError, TypeError):
                pass
        
        return results
    
    def _check_duplicate_content(self, content_id: str, content: str) -> List[DetectionResult]:
        """检查重复内容"""
        results = []
        
        # 检查内容是否过短（可能是重复或模板）
        if len(content.strip()) < 10:
            results.append(DetectionResult(
                detection_id=f"dup-{content_id}",
                detection_type=DetectionType.DUPLICATE_CONTENT,
                severity=DetectionSeverity.LOW,
                content_id=content_id,
                description="内容过短，可能是模板或重复",
                evidence=[f"内容长度: {len(content.strip())} 字符"],
                recommendations=["补充详细内容", "确认是否为有效记忆"],
                detected_at=datetime.now(timezone.utc),
            ))
        
        return results
    
    def get_detection_history(self) -> List[DetectionResult]:
        """获取检测历史"""
        return self._detection_history.copy()
    
    def get_detection_summary(self) -> Dict[str, Any]:
        """获取检测摘要"""
        by_type = {}
        by_severity = {}
        
        for result in self._detection_history:
            type_key = result.detection_type.value
            severity_key = result.severity.value
            
            by_type[type_key] = by_type.get(type_key, 0) + 1
            by_severity[severity_key] = by_severity.get(severity_key, 0) + 1
        
        high_critical = by_severity.get("high", 0) + by_severity.get("critical", 0)
        
        return {
            "total_detections": len(self._detection_history),
            "by_type": by_type,
            "by_severity": by_severity,
            "high_critical_count": high_critical,
            "requires_attention": high_critical > 0,
        }
    
    def clear_cache(self):
        """清除内容缓存"""
        self._content_cache.clear()


# ============================================================
# 便捷函数
# ============================================================

def create_detector() -> HallucinationDetector:
    """创建幻觉检测器实例"""
    return HallucinationDetector()
