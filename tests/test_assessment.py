from pathlib import Path

import pytest

from analysis.assessment_engine import assess
from models.intermediate_model import (
    Edge,
    PipelineGraph,
    SourceType,
    TransformationNode,
)
from parsers.json_parser import parse_iics_json
from parsers.parser_factory import detect_and_parse
from parsers.xml_parser import parse_powercenter_xml

SAMPLES = Path(__file__).parent.parent / "samples"


# ── Parser tests ──────────────────────────────────────────────────────────────

def test_parse_simple_xml():
    content = (SAMPLES / "sample_simple.xml").read_bytes()
    graph = parse_powercenter_xml(content)
    assert graph.source_type == SourceType.POWERCENTER
    assert len(graph.nodes) > 0


def test_parse_medium_xml():
    content = (SAMPLES / "sample_medium.xml").read_bytes()
    graph = parse_powercenter_xml(content)
    report = assess(graph)
    types = set(report.transformation_breakdown.keys())
    assert "Filter" in types or "Aggregator" in types, (
        f"Expected Filter or Aggregator in breakdown, got: {types}"
    )


# ── Complexity tests ──────────────────────────────────────────────────────────

def _make_graph(nodes: list[TransformationNode], edges: list[Edge] | None = None) -> PipelineGraph:
    return PipelineGraph(
        pipeline_name="test",
        source_type=SourceType.POWERCENTER,
        source_system="Oracle",
        nodes=nodes,
        edges=edges or [],
    )


def test_complexity_low():
    nodes = [
        TransformationNode(id="src", name="src", type="Source"),
        TransformationNode(id="exp", name="exp", type="Expression"),
        TransformationNode(id="tgt", name="tgt", type="Target"),
    ]
    edges = [
        Edge(from_node="src", to_node="exp", from_field="f1", to_field="f1"),
        Edge(from_node="exp", to_node="tgt", from_field="f1", to_field="f1"),
    ]
    report = assess(_make_graph(nodes, edges))
    assert report.complexity_score == "Low"


def test_complexity_medium():
    nodes = [
        TransformationNode(id="src", name="src", type="Source"),
        TransformationNode(id="sq", name="sq", type="Source Qualifier"),
        TransformationNode(id="exp1", name="exp1", type="Expression"),
        TransformationNode(id="exp2", name="exp2", type="Expression"),
        TransformationNode(id="agg", name="agg", type="Aggregator"),
        TransformationNode(id="flt", name="flt", type="Filter"),
        TransformationNode(id="tgt", name="tgt", type="Target"),
    ]
    report = assess(_make_graph(nodes))
    assert report.complexity_score == "Medium"


def test_complexity_high():
    nodes = [
        TransformationNode(id="src", name="src", type="Source"),
        TransformationNode(id="java", name="java_step", type="Java Transformation"),
        TransformationNode(id="tgt", name="tgt", type="Target"),
    ]
    report = assess(_make_graph(nodes))
    assert report.complexity_score == "High"


# ── Risk flag tests ───────────────────────────────────────────────────────────

def test_risk_sql():
    nodes = [
        TransformationNode(
            id="sq",
            name="SQ_Employees",
            type="Source Qualifier",
            expressions=["SELECT * FROM employees WHERE dept = 'HR'"],
        ),
    ]
    report = assess(_make_graph(nodes))
    flag_types = [f.flag_type for f in report.risk_flags]
    assert "SQL Override" in flag_types


def test_risk_hardcoded_path():
    nodes = [
        TransformationNode(
            id="exp",
            name="exp_file",
            type="Expression",
            expressions=["C:\\data\\file.csv"],
        ),
    ]
    report = assess(_make_graph(nodes))
    flag_types = [f.flag_type for f in report.risk_flags]
    assert "Hardcoded File Path" in flag_types


# ── Phase 2 stub test ─────────────────────────────────────────────────────────

def test_phase2_stub():
    graph = parse_iics_json('{"name": "my_iics_pipeline"}')
    report = assess(graph)
    assert report.is_phase2_stub is True
    assert "Phase 2" in report.phase2_message


# ── Factory detection tests ───────────────────────────────────────────────────

def test_factory_xml_detection():
    xml_bytes = b"<?xml version='1.0'?><POWERMART><REPOSITORY><FOLDER></FOLDER></REPOSITORY></POWERMART>"
    graph = detect_and_parse("noextension", xml_bytes)
    assert graph.source_type == SourceType.POWERCENTER


def test_factory_json_detection():
    json_bytes = b'{"name": "pipeline_x"}'
    graph = detect_and_parse("noextension", json_bytes)
    assert graph.source_type == SourceType.IICS
