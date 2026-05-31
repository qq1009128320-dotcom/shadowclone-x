"""
影分身Agent记忆协同系统 - 置信度管理器

置信度管理：动态计算和调整记忆的置信度得分。

置信度计算因素：
1. 来源可信度：多源验证结果
2. 时间衰减：记忆随时间可信度降低
3. 一致性：与其他记忆的一致性
4. 更新频率：频繁更新的记忆需要更高验证
"""

import math
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field


@dataclass
class ConfidenceScore:
    """置信度得分"""
    base_score: float  # 基础得分 0-1
    verification_bonus: float  # 验证奖励
    recency_bonus: float  # 新鲜度奖励
    consistency_bonus: float  # 一致性奖励
    final_score: float  # 最终得分
    
    def to_dict(self) -> Dict:
        return {
            "base_score": round(self.base_score, 4),
            "verification_bonus": round(self.verification_bonus, 4),
            "recency_bonus": round(self.recency_bonus, 4),
            "consistency_bonus": round(self.consistency_bonus, 4),
            "final_score": round(self.final_score, 4),
        }


class ConfidenceManager:
    """置信度管理器"""
    
    # 置信度参数
    MAX_CONFIDENCE = 1.0
    MIN_CONFIDENCE = 0.0
    
    # 时间衰减参数（天）
    HALF_LIFE_DAYS = 30  # 置信度半衰期
    MAX_AGE_DAYS = 365  # 超过此年龄的记忆置信度归零
    
    # 验证奖励上限
    MAX_VERIFICATION_BONUS = 0.3
    
    # 一致性奖励上限
    MAX_CONSISTENCY_BONUS = 0.2
    
    def __init__(self, half_life_days: int = 30, max_age_days: int = 365):
        """
        初始化置信度管理器
        
        Args:
            half_life_days: 置信度半衰期（天）
            max_age_days: 最大记忆年龄（天），超过后置信度归零
        """
        self.half_life_days = half_life_days
        self.max_age_days = max_age_days
        self._confidence_history: Dict[str, List[Dict[str, Any]]] = {}
    
    def calculate(self, 
                  base_score: float,
                  created_at: datetime,
                  verification_bonus: float = 0.0,
                  consistency_score: float = 1.0) -> ConfidenceScore:
        """
        计算置信度得分
        
        Args:
            base_score: 基础置信度（来自初始评估）
            created_at: 记忆创建时间
            verification_bonus: 多源验证奖励
            consistency_score: 与其他记忆的一致性得分
            
        Returns:
            ConfidenceScore
        """
        # 计算时间衰减
        recency_bonus = self._calculate_recency_bonus(created_at)
        
        # 计算一致性奖励
        consistency_bonus = self._calculate_consistency_bonus(consistency_score)
        
        # 限制验证奖励上限
        verification_bonus = min(verification_bonus, self.MAX_VERIFICATION_BONUS)
        
        # 计算最终得分
        final_score = (
            base_score * recency_bonus +
            verification_bonus +
            consistency_bonus
        )
        
        # 限制在 0-1 范围内
        final_score = max(self.MIN_CONFIDENCE, min(self.MAX_CONFIDENCE, final_score))
        
        score = ConfidenceScore(
            base_score=base_score,
            verification_bonus=verification_bonus,
            recency_bonus=recency_bonus,
            consistency_bonus=consistency_bonus,
            final_score=final_score,
        )
        
        # 记录历史
        self._record_history("calculate", score)
        
        return score
    
    def update(self,
               content_id: str,
               new_verification_bonus: Optional[float] = None,
               new_consistency_score: Optional[float] = None,
               event: str = "update") -> ConfidenceScore:
        """
        更新记忆置信度
        
        Args:
            content_id: 记忆内容ID
            new_verification_bonus: 新的验证奖励
            new_consistency_score: 新的一致性得分
            event: 更新事件类型
            
        Returns:
            更新后的置信度得分
        """
        # 获取历史中的最新置信度
        history = self._confidence_history.get(content_id, [])
        if history:
            last_score = history[-1]["final_score"]
            created_at = datetime.fromisoformat(history[-1]["created_at"])
        else:
            last_score = 0.5  # 默认基础分
            created_at = datetime.now(timezone.utc)
        
        # 计算新的置信度
        score = self.calculate(
            base_score=last_score,
            created_at=created_at,
            verification_bonus=new_verification_bonus or 0.0,
            consistency_score=new_consistency_score or 1.0,
        )
        
        self._record_history(event, score, content_id)
        return score
    
    def degrade(self, content_id: str, reason: str = "age") -> ConfidenceScore:
        """
        降低记忆置信度
        
        Args:
            content_id: 记忆内容ID
            reason: 降级原因
            
        Returns:
            降级后的置信度得分
        """
        history = self._confidence_history.get(content_id, [])
        if history:
            last_score = history[-1]["final_score"]
            created_at = datetime.fromisoformat(history[-1]["created_at"])
        else:
            last_score = 0.5
            created_at = datetime.now(timezone.utc)
        
        # 根据原因计算降级
        if reason == "age":
            # 时间衰减
            recency_bonus = self._calculate_recency_bonus(created_at)
            new_score = last_score * recency_bonus
        elif reason == "contradiction":
            # 矛盾降级
            new_score = last_score * 0.5
        elif reason == "outdated":
            # 过时降级
            new_score = last_score * 0.3
        else:
            new_score = last_score * 0.7
        
        new_score = max(self.MIN_CONFIDENCE, new_score)
        
        score = ConfidenceScore(
            base_score=new_score,
            verification_bonus=0.0,
            recency_bonus=recency_bonus if reason == "age" else 1.0,
            consistency_bonus=0.0,
            final_score=new_score,
        )
        
        self._record_history(f"degrade:{reason}", score, content_id)
        return score
    
    def _calculate_recency_bonus(self, created_at: datetime) -> float:
        """计算新鲜度奖励（时间衰减）"""
        now = datetime.now(timezone.utc)
        
        # 确保 created_at 是 timezone-aware
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        
        age_days = (now - created_at).total_seconds() / 86400
        
        if age_days <= 0:
            return 1.0  # 新记忆，无衰减
        
        if age_days >= self.max_age_days:
            return 0.0  # 记忆过期
        
        # 指数衰减：半衰期模型
        # score = 0.5^(age / half_life)
        decay_factor = 0.5 ** (age_days / self.half_life_days)
        
        return decay_factor
    
    def _calculate_consistency_bonus(self, consistency_score: float) -> float:
        """计算一致性奖励"""
        # 一致性越高，奖励越高
        # 公式：bonus = consistency * MAX_CONSISTENCY_BONUS
        return consistency_score * self.MAX_CONSISTENCY_BONUS
    
    def _record_history(self, event: str, score: ConfidenceScore, content_id: str = "global"):
        """记录置信度变化历史"""
        if content_id not in self._confidence_history:
            self._confidence_history[content_id] = []
        
        self._confidence_history[content_id].append({
            "event": event,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "base_score": score.base_score,
            "verification_bonus": score.verification_bonus,
            "recency_bonus": score.recency_bonus,
            "consistency_bonus": score.consistency_bonus,
            "final_score": score.final_score,
            "created_at": self._confidence_history[content_id][-1].get("created_at", 
                datetime.now(timezone.utc).isoformat()) if self._confidence_history[content_id] 
                else datetime.now(timezone.utc).isoformat(),
        })
    
    def get_confidence_history(self, content_id: str = "global") -> List[Dict[str, Any]]:
        """获取置信度变化历史"""
        return self._confidence_history.get(content_id, []).copy()
    
    def get_low_confidence_items(self, threshold: float = 0.3) -> List[str]:
        """获取低置信度记忆列表"""
        low_confidence = []
        for content_id, history in self._confidence_history.items():
            if history and history[-1]["final_score"] < threshold:
                low_confidence.append(content_id)
        return low_confidence


# ============================================================
# 便捷函数
# ============================================================

def create_confidence_manager(half_life_days: int = 30, max_age_days: int = 365) -> ConfidenceManager:
    """创建置信度管理器实例"""
    return ConfidenceManager(half_life_days=half_life_days, max_age_days=max_age_days)
