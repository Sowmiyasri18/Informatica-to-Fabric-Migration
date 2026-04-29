import json

from models.intermediate_model import PipelineGraph, SourceType


def parse_iics_json(file_content: str) -> PipelineGraph:
    """
    Phase 2 stub. IICS JSON parsing is not yet implemented.
    Returns a minimal PipelineGraph that will trigger the Phase 2 notice in the dashboard.

    IICS JSON structure (for Phase 2 reference):
    {
      "name": "mapping_name",
      "type": "Mapping",
      "tasks": [...],
      "transformations": [
        {"name": "...", "type": "...", "fields": [...]}
      ],
      "connectors": [
        {"from": "...", "to": "..."}
      ]
    }
    """
    try:
        data = json.loads(file_content)
        pipeline_name = data.get("name", "Unknown IICS Pipeline")
    except Exception:
        pipeline_name = "Unknown IICS Pipeline"

    return PipelineGraph(
        pipeline_name=pipeline_name,
        source_type=SourceType.IICS,
        source_system="IICS Cloud",
        nodes=[],
        edges=[],
        raw_metadata={"phase2_stub": True},
    )
