"""
影分身Agent记忆协同系统 - 防幻觉模块

核心子模块：
- verifier: 多源验证器
- confidence: 置信度管理器
- trace: 溯源追踪器
- detector: 幻觉检测器
"""

from .verifier import (
    MultiSourceVerifier, VerificationResult, VerificationStatus, Source, SourceType,
    create_verifier,
)
from .confidence import ConfidenceManager, ConfidenceScore, create_confidence_manager
from .trace import TraceManager, TraceRecord, TraceEventType, create_trace_manager
from .detector import (
    HallucinationDetector, DetectionResult, DetectionSeverity, DetectionType,
    create_detector,
)

__all__ = [
    "MultiSourceVerifier",
    "VerificationResult",
    "VerificationStatus",
    "Source",
    "SourceType",
    "create_verifier",
    "ConfidenceManager",
    "ConfidenceScore",
    "create_confidence_manager",
    "TraceManager",
    "TraceRecord",
    "TraceEventType",
    "create_trace_manager",
    "HallucinationDetector",
    "DetectionResult",
    "DetectionSeverity",
    "DetectionType",
    "create_detector",
]

__version__ = "0.1.0"
