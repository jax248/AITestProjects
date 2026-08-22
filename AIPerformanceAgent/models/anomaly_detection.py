from typing import List, Optional

from pydantic import BaseModel


class TransactionVerdict(BaseModel):
    transaction_name: str
    passed: bool
    p90_response_time_ms: Optional[float] = None
    sla_target_ms: Optional[float] = None
    error_rate_pct: Optional[float] = None


class Anomaly(BaseModel):
    transaction_name: str
    metric: str  # e.g. "p90 response time", "error rate", "throughput"
    timestamp: str  # e.g. "run minute 24" or an actual timestamp from the data
    breach_magnitude: str  # human-readable, e.g. "1.8x SLA target"
    description: str


class AnomalyDetectionResult(BaseModel):
    summary: str
    verdicts: List[TransactionVerdict]
    anomalies: List[Anomaly] = []
