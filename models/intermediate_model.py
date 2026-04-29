from enum import Enum
from pydantic import BaseModel, ConfigDict


class SourceType(str, Enum):
    POWERCENTER = "PowerCenter (On-Premise)"
    IICS = "IICS (Cloud)"
    UNKNOWN = "Unknown"


class TransformationNode(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    id: str
    name: str
    type: str
    fields: list[str] = []
    expressions: list[str] = []
    condition: str | None = None
    is_reusable: bool = False


class Edge(BaseModel):
    from_node: str
    to_node: str
    from_field: str
    to_field: str


class PipelineGraph(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    pipeline_name: str
    source_type: SourceType
    source_system: str
    nodes: list[TransformationNode] = []
    edges: list[Edge] = []
    total_mappings_in_file: int = 1
    raw_metadata: dict = {}


class RiskFlag(BaseModel):
    flag_type: str
    severity: str
    description: str
    transformation_name: str


class AssessmentReport(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    pipeline_name: str
    source_type: SourceType
    source_system: str
    total_transformations: int
    transformation_breakdown: dict[str, int]
    complexity_score: str
    complexity_rationale: str
    risk_flags: list[RiskFlag] = []
    recommended_fabric_target: str
    migration_readiness: str
    graph_depth: int
    field_count: int
    is_phase2_stub: bool = False
    phase2_message: str = ""
