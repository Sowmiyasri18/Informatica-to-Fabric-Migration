import html as _html
import json
import sys
from pathlib import Path

import networkx as nx
import streamlit as st

ROOT = Path(__file__).parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.assessment_engine import assess
from models.intermediate_model import AssessmentReport, PipelineGraph
from parsers.parser_factory import detect_and_parse

SAMPLES_DIR = ROOT / "samples"

PC_SAMPLES = {
    "Simple · PowerCenter XML": "sample_simple.xml",
    "Medium · PowerCenter XML": "sample_complex.xml",
    "Complex · PowerCenter XML": "sample_medium.xml",
}
IICS_SAMPLES = {
    "Simple · IICS (Salesforce\u2192Fabric)": "iics_simple.json",
    "Medium · IICS (Snowflake\u2192Fabric)":  "iics_medium.json",
    "Complex · IICS (Financial+PII)":         "iics_complex.json",
}

NODE_STYLES: dict[str, dict] = {
    "Source":           {"bg": "#f0fdf4", "border": "#86efac", "text": "#166534", "icon": "SRC"},
    "Source Qualifier": {"bg": "#f0fdf4", "border": "#86efac", "text": "#166534", "icon": "SQ"},
    "Expression":       {"bg": "#fefce8", "border": "#fde047", "text": "#854d0e", "icon": "EXP"},
    "Filter":           {"bg": "#fdf4ff", "border": "#d8b4fe", "text": "#6b21a8", "icon": "FLT"},
    "Aggregator":       {"bg": "#fff1f2", "border": "#fda4af", "text": "#9f1239", "icon": "AGG"},
    "Joiner":           {"bg": "#eef2ff", "border": "#a5b4fc", "text": "#3730a3", "icon": "JNR"},
    "Router":           {"bg": "#f0fdfa", "border": "#99f6e4", "text": "#134e4a", "icon": "RTR"},
    "Lookup":           {"bg": "#fff7ed", "border": "#fed7aa", "text": "#9a3412", "icon": "LKP"},
    "Lookup Procedure": {"bg": "#fff7ed", "border": "#fed7aa", "text": "#9a3412", "icon": "LKP"},
    "Data Masking":     {"bg": "#f8fafc", "border": "#94a3b8", "text": "#334155", "icon": "MSK"},
    "Update Strategy":  {"bg": "#f8fafc", "border": "#94a3b8", "text": "#334155", "icon": "UPD"},
    "Target":           {"bg": "#eff6ff", "border": "#93c5fd", "text": "#1e40af", "icon": "TGT"},
}
DEFAULT_STYLE = {"bg": "#f8fafc", "border": "#e2e8f0", "text": "#475569", "icon": "XFRM"}

FABRIC_TARGET_CFG = {
    "Dataflow Gen2": {
        "bg": "#f0fdf4", "border": "#86efac", "title_color": "#166534",
        "title": "Dataflow Gen2",
        "desc": "Low complexity pipeline. Visual drag-and-drop transformation in Fabric.",
        "tag": "No-code migration", "tag_bg": "#166534",
    },
    "Pipeline + Dataflow": {
        "bg": "#eff6ff", "border": "#93c5fd", "title_color": "#1e40af",
        "title": "Pipeline + Dataflow Gen2",
        "desc": "Medium complexity. Orchestrate with Data Pipeline, transform with Dataflow.",
        "tag": "Low-code migration", "tag_bg": "#1e40af",
    },
    "PySpark Notebook": {
        "bg": "#fdf4ff", "border": "#d8b4fe", "title_color": "#6b21a8",
        "title": "Fabric Notebook (PySpark)",
        "desc": "High complexity or unsupported transforms. Full programmatic control with Spark.",
        "tag": "Code migration", "tag_bg": "#6b21a8",
    },
}

FABRIC_EQUIV = {
    "Source":           "Copy Activity / Lakehouse shortcut",
    "Source Qualifier": "Copy Activity with query",
    "Expression":       "Dataflow Gen2 / PySpark",
    "Filter":           "Dataflow Gen2 filter",
    "Aggregator":       "Dataflow Gen2 aggregate",
    "Joiner":           "Dataflow Gen2 join / Spark join",
    "Router":           "Pipeline If/Switch activity",
    "Lookup":           "Dataflow Gen2 lookup",
    "Lookup Procedure": "Dataflow Gen2 lookup",
    "Data Masking":     "Manual \u2014 Azure Purview",
    "Update Strategy":  "Dataflow Gen2 / Copy Activity",
}

FABRIC_EXPLANATIONS = {
    "Dataflow Gen2":    "Low complexity. Use Dataflow Gen2 for visual, no-code transformation.",
    "Pipeline + Dataflow": "Medium complexity. Orchestrate with Pipeline, transform with Dataflow.",
    "PySpark Notebook": "High complexity. Use Spark notebook for full programmatic control.",
}

AUTOMATION_RATES: dict[str, int] = {
    "Source": 95, "Source Qualifier": 80, "Expression": 90,
    "Filter": 90, "Aggregator": 82,  "Joiner": 70,
    "Router": 75, "Lookup": 70,      "Lookup Procedure": 65,
    "Data Masking": 30, "Update Strategy": 75,
    "Stored Procedure": 20, "Java Transformation": 5,
    "Normalizer": 40, "Target": 95,
}

COMPAT_DATA: dict[str, tuple] = {
    "Source":              ("Copy Activity / Shortcut",       "Supported",      "Direct mapping"),
    "Source Qualifier":    ("Copy Activity + Query",           "Partial",        "Validate SQL syntax"),
    "Expression":          ("Dataflow Gen2 Expression",        "Supported",      "Low-code compatible"),
    "Filter":              ("Dataflow Gen2 Filter",            "Supported",      "Direct mapping"),
    "Aggregator":          ("Dataflow Gen2 Aggregate",         "Supported",      "Review window functions"),
    "Joiner":              ("Dataflow Gen2 Join",              "Partial",        "Validate join cardinality"),
    "Router":              ("Pipeline If/Switch Activity",     "Supported",      "Map routing logic"),
    "Lookup":              ("Dataflow Gen2 Lookup",            "Partial",        "Validate key matching"),
    "Lookup Procedure":    ("Dataflow Gen2 Lookup",            "Partial",        "May require SQL endpoint"),
    "Data Masking":        ("Azure Purview / PySpark",         "Manual Rewrite", "No direct equivalent"),
    "Update Strategy":     ("Dataflow Gen2 Sink (DML mode)",   "Partial",        "Configure DML settings"),
    "Stored Procedure":    ("Notebook / SQL Endpoint",         "Manual Rewrite", "Full rewrite required"),
    "Java Transformation": ("PySpark Notebook",                "Unsupported",    "Complete reimplementation"),
    "Normalizer":          ("PySpark pivot/unpivot",           "Manual Rewrite", "Complex mapping needed"),
    "Target":              ("Lakehouse / Warehouse",           "Supported",      "Direct mapping"),
}

TRANSFORM_GUIDANCE: dict[str, dict] = {
    "Source Qualifier": {
        "rec": "Map to Copy Activity with custom SQL query.",
        "warn": "Validate SQL syntax for Fabric SQL endpoint compatibility.",
    },
    "Expression":       {"rec": "Direct mapping to Dataflow Gen2 Derived Column.", "warn": None},
    "Filter":           {"rec": "Direct mapping to Dataflow Gen2 Filter.", "warn": None},
    "Aggregator":       {"rec": "Map to Dataflow Gen2 Aggregate.",
                         "warn": "Review GROUP BY and window function logic."},
    "Joiner":           {"rec": "Map to Dataflow Gen2 Join.",
                         "warn": "Validate join cardinality and key column types."},
    "Router":           {"rec": "Replace with Pipeline If Condition or Switch activity.", "warn": None},
    "Lookup":           {"rec": "Map to Dataflow Gen2 Lookup.",
                         "warn": "Validate lookup key and return columns."},
    "Lookup Procedure": {"rec": "Map to Dataflow Gen2 Lookup or SQL endpoint call.",
                         "warn": "May require stored procedure rewrite."},
    "Data Masking":     {"rec": "Use Azure Purview or implement custom PySpark masking.",
                         "warn": "No native Fabric equivalent \u2014 manual effort required."},
    "Update Strategy":  {"rec": "Configure DML mode in Dataflow Gen2 sink.",
                         "warn": "Validate upsert/delete logic carefully."},
    "Stored Procedure": {"rec": "Rewrite in SQL endpoint or Fabric Notebook.",
                         "warn": "Manual intervention required."},
    "Java Transformation": {"rec": "Full reimplementation in PySpark Notebook.",
                             "warn": "Highest migration complexity \u2014 allocate extra sprint capacity."},
    "Normalizer":       {"rec": "Implement pivot/unpivot in PySpark.",
                         "warn": "Complex transformation \u2014 review schema carefully."},
}

# ── Page config ───────────────────────────────────────────────────────────────

st.set_page_config(
    layout="wide",
    page_title="Informatica to Fabric Migration",
    page_icon=None,
    initial_sidebar_state="expanded",
)

# ── CSS ───────────────────────────────────────────────────────────────────────

st.markdown("""
<style>
  .stApp { background-color: #f4f6fa; }
  .block-container { padding-top: 0.5rem !important; }

  section[data-testid="stSidebar"] { background: #111c2d !important; }
  section[data-testid="stSidebar"] > div { background: #111c2d !important; }
  section[data-testid="stSidebar"] label,
  section[data-testid="stSidebar"] p,
  section[data-testid="stSidebar"] span,
  section[data-testid="stSidebar"] div { color: #c8d8f0 !important; }
  section[data-testid="stSidebar"] hr { border-color: #1e3a5f !important; }
  section[data-testid="stSidebar"] .stRadio > label { color: #c8d8f0 !important; }
  section[data-testid="stSidebar"] .stSelectbox label { color: #c8d8f0 !important; }
  section[data-testid="stSidebar"] .stFileUploader label { color: #c8d8f0 !important; }
  section[data-testid="stSidebar"] .stRadio [data-testid="stMarkdownContainer"] p {
    font-size: 12px; line-height: 2.0;
  }

  div[data-testid="stMetric"] {
    background: white;
    border: 1px solid #e2e8f0;
    border-radius: 10px;
    padding: 12px 14px;
  }
  .stDataFrame { border-radius: 8px; overflow: hidden; }
  div[data-testid="stExpander"] {
    border: 1px solid #e2e8f0 !important;
    border-radius: 10px !important;
    background: white !important;
    margin-bottom: 10px !important;
  }
  div[data-testid="stExpander"] summary { background: white !important; font-size: 13px !important; }
  .stDownloadButton > button {
    background: #1d4ed8 !important; color: white !important;
    border: none !important; border-radius: 8px !important;
    font-weight: 600 !important; letter-spacing: 0.01em !important;
  }
  .stDownloadButton > button:hover { background: #1e40af !important; }

  .mcard {
    background: white; border: 1px solid #e2e8f0; border-radius: 10px;
    padding: 14px 16px; text-align: center; cursor: default;
    transition: border-color 0.15s ease, transform 0.15s ease;
    min-height: 96px;
  }
  .mcard:hover { border-color: #93c5fd; transform: translateY(-1px); }

  .mcard-wide {
    background: white; border: 1px solid #e2e8f0; border-radius: 10px;
    padding: 16px 18px; transition: border-color 0.15s ease;
    min-height: 108px;
  }
  .mcard-wide:hover { border-color: #93c5fd; }

  .node-card { transition: border-color 0.15s ease; }
  .node-card:hover { border-color: #64748b !important; }

  .insight-card {
    background: white; border: 1px solid #e2e8f0; border-radius: 8px;
    padding: 10px 12px; margin-bottom: 6px;
    border-left-width: 3px !important;
  }
</style>
""", unsafe_allow_html=True)

# ── Derived metric functions ──────────────────────────────────────────────────

def compute_migration_confidence(report: AssessmentReport) -> tuple[int, str]:
    score = 100
    high_c = sum(1 for f in report.risk_flags if f.severity == "High")
    med_c  = sum(1 for f in report.risk_flags if f.severity == "Medium")
    score -= high_c * 15
    score -= med_c * 7
    if report.complexity_score == "High":
        score -= 18
    elif report.complexity_score == "Medium":
        score -= 9
    if report.graph_depth > 8:
        score -= 12
    elif report.graph_depth > 5:
        score -= 6
    bd = report.transformation_breakdown
    if bd.get("Java Transformation"):
        score -= 20
    if bd.get("Stored Procedure"):
        score -= 10
    if bd.get("Normalizer"):
        score -= 8
    score = max(0, min(100, score))
    label = "High confidence" if score >= 80 else ("Medium confidence" if score >= 50 else "Low confidence")
    return score, label


def compute_automation_coverage(report: AssessmentReport) -> tuple[int, dict[str, int]]:
    bd = report.transformation_breakdown
    if not bd:
        return 60, {}
    total_weighted = total_count = 0
    per_type: dict[str, int] = {}
    for t_type, count in bd.items():
        rate = AUTOMATION_RATES.get(t_type, 60)
        total_weighted += rate * count
        total_count += count
        per_type[t_type] = rate
    overall = int(total_weighted / total_count) if total_count else 60
    return overall, per_type


def compute_effort_estimate(report: AssessmentReport) -> tuple[str, str, int]:
    base_hours = max(2, report.total_transformations) * 1.5
    if report.complexity_score == "High":
        base_hours *= 2.2
    elif report.complexity_score == "Medium":
        base_hours *= 1.5
    base_hours += sum(1 for f in report.risk_flags if f.severity == "High") * 8
    if report.graph_depth > 6:
        base_hours += 12
    base_hours = max(2, round(base_hours))
    coverage, _ = compute_automation_coverage(report)
    reduction = int(coverage * 0.85)
    if base_hours <= 6:
        label, sub = f"{base_hours} hrs", "~half day"
    elif base_hours <= 16:
        label, sub = "1\u20132 days", f"~{base_hours} hrs estimated"
    elif base_hours <= 40:
        d = round(base_hours / 8)
        label, sub = f"{d} days", f"~{d * 8} hrs estimated"
    elif base_hours <= 80:
        label, sub = "1\u20132 weeks", "~40\u201380 hrs estimated"
    else:
        label, sub = "2\u20134 weeks", "Complex migration"
    return label, sub, reduction


def generate_executive_summary(report: AssessmentReport, confidence: int,
                                coverage: int, effort_label: str) -> list[str]:
    lines = [
        f"{report.complexity_score}-complexity pipeline \u2014 "
        f"{report.total_transformations} transformations, depth {report.graph_depth}",
        f"Recommended Fabric target: {report.recommended_fabric_target}",
        f"Estimated automation coverage: {coverage}%",
    ]
    high_c = sum(1 for f in report.risk_flags if f.severity == "High")
    med_c  = sum(1 for f in report.risk_flags if f.severity == "Medium")
    if high_c:
        lines.append(f"{high_c} high-severity blocker{'s' if high_c > 1 else ''} require manual resolution")
    elif med_c:
        lines.append(f"{med_c} medium-severity item{'s' if med_c > 1 else ''} need review before migration")
    else:
        lines.append("No critical migration blockers detected")
    lines.append(f"Estimated migration effort: {effort_label}")
    return lines


def generate_recommendation_reasons(report: AssessmentReport) -> list[str]:
    reasons: list[str] = []
    bd = report.transformation_breakdown
    lkp = bd.get("Lookup", 0) + bd.get("Lookup Procedure", 0)
    if lkp:
        reasons.append(f"{lkp} lookup transformation{'s' if lkp > 1 else ''} \u2014 "
                        "mappable to Dataflow Gen2 Lookup")
    if report.graph_depth <= 3:
        reasons.append(f"Shallow pipeline depth ({report.graph_depth} hops) \u2014 "
                        "low-code tooling sufficient")
    elif report.graph_depth <= 6:
        reasons.append(f"Moderate pipeline depth ({report.graph_depth} hops) \u2014 "
                        "Pipeline orchestration recommended")
    else:
        reasons.append(f"Deep pipeline ({report.graph_depth} hops) \u2014 "
                        "Notebook approach preferred for control")
    if bd.get("Java Transformation"):
        reasons.append("Java Transformation present \u2014 PySpark notebook rewrite required")
    elif bd.get("Stored Procedure"):
        reasons.append("Stored Procedure present \u2014 SQL endpoint or Notebook rewrite needed")
    else:
        reasons.append("No procedural scripting detected \u2014 low-code migration viable")
    if bd.get("Aggregator"):
        reasons.append(f"Aggregator ({bd['Aggregator']}x) \u2014 "
                        "natively supported in Dataflow Gen2")
    if bd.get("Filter"):
        reasons.append("Filter logic \u2014 direct Dataflow Gen2 mapping available")
    high_c = sum(1 for f in report.risk_flags if f.severity == "High")
    if high_c == 0:
        reasons.append("No high-severity blockers \u2014 migration can proceed to planning")
    else:
        reasons.append(f"{high_c} high-severity flag{'s' if high_c > 1 else ''} "
                        "require resolution before migration")
    return reasons[:6]


def compute_readiness_heatmap(report: AssessmentReport) -> list[tuple[str, str, str]]:
    flags_set = {f.flag_type for f in report.risk_flags}
    bd = report.transformation_breakdown
    items: list[tuple[str, str, str]] = []
    t = report.total_transformations
    if t <= 5:
        items.append(("Transformations", "green", f"{t} nodes"))
    elif t <= 12:
        items.append(("Transformations", "amber", f"{t} nodes \u2014 moderate"))
    else:
        items.append(("Transformations", "red",   f"{t} nodes \u2014 complex"))
    if "SQL Override" in flags_set:
        items.append(("SQL Compatibility", "red",   "SQL overrides present"))
    elif bd.get("Source Qualifier"):
        items.append(("SQL Compatibility", "amber", "SQ queries \u2014 validate"))
    else:
        items.append(("SQL Compatibility", "green", "No overrides"))
    lkp = bd.get("Lookup", 0) + bd.get("Lookup Procedure", 0)
    if lkp == 0:
        items.append(("Lookup Logic", "green", "None"))
    elif lkp <= 2:
        items.append(("Lookup Logic", "amber", f"{lkp} lookup(s)"))
    else:
        items.append(("Lookup Logic", "red",   f"{lkp} lookups"))
    if bd.get("Java Transformation"):
        items.append(("Procedural Logic", "red",   "Java custom logic"))
    elif bd.get("Stored Procedure"):
        items.append(("Procedural Logic", "amber", "Stored procedure(s)"))
    else:
        items.append(("Procedural Logic", "green", "None detected"))
    if "Hardcoded File Path" in flags_set:
        items.append(("Parameterization", "red",   "Hardcoded paths"))
    elif report.complexity_score == "High":
        items.append(("Parameterization", "amber", "Review parameters"))
    else:
        items.append(("Parameterization", "green", "Clean"))
    if bd.get("Lookup") or bd.get("Expression"):
        items.append(("Reusability", "amber", "Validate reusables"))
    else:
        items.append(("Reusability", "green", "Standard"))
    if report.graph_depth > 8 or t > 15:
        items.append(("Performance Risk", "red",   f"Depth {report.graph_depth} / {t} nodes"))
    elif report.graph_depth > 5:
        items.append(("Performance Risk", "amber", f"Depth {report.graph_depth} \u2014 monitor"))
    else:
        items.append(("Performance Risk", "green", "Low risk"))
    return items


def generate_optimization_insights(report: AssessmentReport) -> list[dict]:
    insights: list[dict] = []
    bd = report.transformation_breakdown
    if report.recommended_fabric_target == "PySpark Notebook" and report.total_transformations <= 8:
        insights.append({"level": "info",
            "text": "Consider Dataflow Gen2 for pipeline subsets before committing to full Spark workload"})
    if bd.get("Joiner"):
        insights.append({"level": "warn",
            "text": "Join operations benefit from pre-staging source data in Fabric Lakehouse to reduce query costs"})
    if report.graph_depth > 6:
        insights.append({"level": "info",
            "text": "Deep pipeline topology \u2014 consider decomposing into modular Dataflow or Pipeline activities"})
    if bd.get("Aggregator"):
        insights.append({"level": "ok",
            "text": "Aggregation logic natively supported in Dataflow Gen2 \u2014 no extra Spark compute overhead"})
    if any(f.flag_type == "SQL Override" for f in report.risk_flags):
        insights.append({"level": "warn",
            "text": "SQL overrides detected \u2014 validate T-SQL compatibility with Fabric SQL endpoint"})
    if report.migration_readiness == "Ready":
        insights.append({"level": "ok",
            "text": "No blockers found \u2014 pipeline is a strong candidate for automated migration tooling"})
    if bd.get("Data Masking"):
        insights.append({"level": "warn",
            "text": "Data Masking requires Azure Purview integration or custom PySpark \u2014 allocate extra sprint time"})
    return insights[:4]


# ── Render helpers ────────────────────────────────────────────────────────────

def _lbl(text: str, mb: str = "10px") -> str:
    return (f'<div style="font-size:10px;font-weight:700;color:#64748b;text-transform:uppercase;'
            f'letter-spacing:0.08em;margin-bottom:{mb}">{text}</div>')


def _card(content: str, mb: str = "10px") -> str:
    return (f'<div style="background:white;border:1px solid #e2e8f0;border-radius:10px;'
            f'padding:14px 16px;margin-bottom:{mb}">{content}</div>')


def _pbar(pct: int, color: str, h: str = "6px") -> str:
    return (f'<div style="background:#f1f5f9;border-radius:4px;height:{h};margin-top:8px;'
            f'overflow:hidden">'
            f'<div style="width:{pct}%;background:{color};height:{h};border-radius:4px">'
            f'</div></div>')


def _pill(text: str, bg: str, color: str, border: str) -> str:
    return (f'<span style="background:{bg};color:{color};border:1px solid {border};'
            f'font-size:9px;font-weight:700;padding:2px 8px;border-radius:3px;'
            f'letter-spacing:0.05em;text-transform:uppercase">{text}</span>')


def _status_pill(status: str) -> str:
    cfg = {
        "Supported":      ("#f0fdf4", "#166534", "#86efac"),
        "Partial":        ("#fefce8", "#854d0e", "#fde047"),
        "Manual Rewrite": ("#fff5f5", "#9a3412", "#fda4af"),
        "Unsupported":    ("#fff5f5", "#9f1239", "#fda4af"),
    }
    bg, c, b = cfg.get(status, ("#f8fafc", "#475569", "#e2e8f0"))
    return _pill(status, bg, c, b)


def render_pipeline_flow(graph: PipelineGraph) -> str:
    node_by_id = {n.id: n for n in graph.nodes}
    if not graph.nodes:
        return "<p style='color:#94a3b8;font-size:12px;font-style:italic'>No nodes to display.</p>"

    G = nx.DiGraph()
    for node in graph.nodes:
        G.add_node(node.id)
    for edge in graph.edges:
        if edge.from_node in node_by_id and edge.to_node in node_by_id:
            G.add_edge(edge.from_node, edge.to_node)

    try:
        topo_order = list(nx.topological_sort(G))
    except Exception:
        topo_order = [n.id for n in graph.nodes]

    def _node_card(nid: str) -> str:
        node = node_by_id.get(nid)
        if not node:
            return ""
        s = NODE_STYLES.get(node.type, DEFAULT_STYLE)
        name_safe = _html.escape(node.name[:18])
        type_safe = _html.escape(node.type)
        return (
            f'<div class="node-card" style="background:{s["bg"]};border:1px solid {s["border"]};'
            f'border-radius:8px;padding:10px 10px;min-width:88px;max-width:114px;'
            f'text-align:center;flex-shrink:0">'
            f'<div style="font-size:9px;font-weight:700;letter-spacing:0.05em;'
            f'background:{s["border"]};color:{s["text"]};padding:1px 6px;'
            f'border-radius:2px;display:inline-block;margin-bottom:5px">{s["icon"]}</div>'
            f'<div style="font-size:11px;font-weight:700;color:{s["text"]};'
            f'word-break:break-word;line-height:1.3">{name_safe}</div>'
            f'<div style="font-size:9px;color:#64748b;margin-top:2px;font-weight:500">{type_safe}</div>'
            f'<div style="font-size:9px;color:#94a3b8;margin-top:1px">{len(node.fields)} fields</div>'
            f'</div>'
        )

    arrow = ('<div style="color:#cbd5e1;font-size:16px;flex-shrink:0;'
             'font-weight:300;line-height:1;padding:0 2px">\u2192</div>')

    fork_nodes = {nid for nid in topo_order if G.out_degree(nid) > 1}
    visited: set[str] = set()
    segments: list = []
    current_linear: list[str] = []

    def _follow_chain(start: str) -> list[str]:
        chain: list[str] = []
        c = start
        while c and c not in visited:
            visited.add(c)
            chain.append(c)
            succs = [s for s in G.successors(c) if s not in visited]
            if len(succs) == 1 and succs[0] not in fork_nodes:
                c = succs[0]
            else:
                break
        return chain

    for nid in topo_order:
        if nid in visited:
            continue
        if nid in fork_nodes:
            if current_linear:
                segments.append(("linear", list(current_linear)))
                current_linear = []
            visited.add(nid)
            branches = []
            for succ in G.successors(nid):
                if succ not in visited:
                    chain = _follow_chain(succ)
                    if chain:
                        branches.append(chain)
            segments.append(("fork", nid, branches))
        else:
            visited.add(nid)
            current_linear.append(nid)

    if current_linear:
        segments.append(("linear", list(current_linear)))

    parts = [
        '<div style="overflow-x:auto;padding:6px 2px">'
        '<div style="display:flex;align-items:center;flex-wrap:wrap;gap:6px;min-width:380px">'
    ]
    for seg_idx, seg in enumerate(segments):
        is_last = seg_idx == len(segments) - 1
        if seg[0] == "linear":
            ids = seg[1]
            for i, nid in enumerate(ids):
                parts.append(_node_card(nid))
                if i < len(ids) - 1 or not is_last:
                    parts.append(arrow)
        elif seg[0] == "fork":
            fork_id, branches = seg[1], seg[2]
            parts.append(_node_card(fork_id))
            parts.append(arrow)
            parts.append('<div style="display:flex;flex-direction:column;gap:5px">')
            for branch in branches:
                parts.append('<div style="display:flex;align-items:center;gap:6px">')
                for i, nid in enumerate(branch):
                    parts.append(_node_card(nid))
                    if i < len(branch) - 1:
                        parts.append(arrow)
                parts.append("</div>")
            parts.append("</div>")
    parts.append("</div></div>")
    return "".join(parts)


def render_breakdown_chart(breakdown: dict[str, int]) -> str:
    if not breakdown:
        return "<p style='color:#94a3b8;font-size:12px;font-style:italic'>No intermediate transformations.</p>"
    max_count = max(breakdown.values(), default=1)
    rows = []
    for t_type, count in sorted(breakdown.items(), key=lambda x: -x[1]):
        s = NODE_STYLES.get(t_type, DEFAULT_STYLE)
        width_pct = max(8, int(count / max_count * 100))
        rows.append(
            f'<div style="display:flex;align-items:center;gap:8px;margin-bottom:9px">'
            f'<div style="width:96px;font-size:11px;color:#475569;text-align:right;'
            f'flex-shrink:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;'
            f'font-weight:500">{_html.escape(t_type)}</div>'
            f'<div style="flex:1;background:#f1f5f9;border-radius:5px;height:12px">'
            f'<div style="width:{width_pct}%;background:{s["border"]};'
            f'border-radius:5px;height:12px;opacity:0.9"></div>'
            f'</div>'
            f'<div style="font-size:11px;color:#94a3b8;width:16px;'
            f'text-align:right;flex-shrink:0;font-weight:600">{count}</div>'
            f'</div>'
        )
    return "".join(rows)


def render_transformation_guidance(report: AssessmentReport) -> str:
    bd = report.transformation_breakdown
    if not bd:
        return ""
    html_parts: list[str] = []
    for t_type in sorted(bd.keys()):
        if t_type in ("Source", "Target"):
            continue
        guidance = TRANSFORM_GUIDANCE.get(t_type)
        if not guidance:
            continue
        s = NODE_STYLES.get(t_type, DEFAULT_STYLE)
        count = bd[t_type]
        rate = AUTOMATION_RATES.get(t_type, 60)
        warn = guidance.get("warn")
        html_parts.append(
            f'<div style="background:white;border:1px solid #e2e8f0;border-radius:8px;'
            f'padding:11px 13px;margin-bottom:7px">'
            f'<div style="display:flex;align-items:center;justify-content:space-between;'
            f'margin-bottom:5px">'
            f'<div style="display:flex;align-items:center;gap:7px">'
            f'<span style="background:{s["border"]};color:{s["text"]};font-size:9px;'
            f'font-weight:700;padding:1px 6px;border-radius:2px;letter-spacing:0.04em">'
            f'{s["icon"]}</span>'
            f'<span style="font-size:12px;font-weight:700;color:#0f172a">'
            f'{_html.escape(t_type)}</span>'
            f'<span style="font-size:10px;color:#94a3b8">x{count}</span>'
            f'</div>'
            f'<span style="font-size:10px;color:#64748b;font-weight:500">'
            f'{rate}% auto-convertible</span>'
            f'</div>'
            f'<div style="font-size:11px;color:#475569'
            f'{";margin-bottom:5px" if warn else ""}">'
            f'\u2192 {_html.escape(guidance["rec"])}</div>'
        )
        if warn:
            html_parts.append(
                f'<div style="font-size:10px;color:#9a3412;background:#fffaf0;'
                f'padding:4px 8px;border-radius:4px;border-left:2px solid #f97316">'
                f'{_html.escape(warn)}</div>'
            )
        html_parts.append("</div>")
    return "".join(html_parts)


def render_compatibility_matrix(report: AssessmentReport) -> str:
    bd = report.transformation_breakdown
    if not bd:
        return ""
    status_level = {
        "Supported": "green", "Partial": "amber",
        "Manual Rewrite": "red", "Unsupported": "red",
    }
    rows = ""
    for i, t_type in enumerate(sorted(bd.keys())):
        compat = COMPAT_DATA.get(t_type)
        if not compat:
            continue
        fabric_eq, status, strategy = compat
        s = NODE_STYLES.get(t_type, DEFAULT_STYLE)
        count = bd[t_type]
        row_bg = "white" if i % 2 == 0 else "#f9fafb"
        rows += (
            f'<tr style="background:{row_bg}">'
            f'<td style="padding:7px 10px;border-bottom:1px solid #f1f5f9">'
            f'<div style="display:flex;align-items:center;gap:6px">'
            f'<span style="background:{s["border"]};color:{s["text"]};font-size:9px;'
            f'font-weight:700;padding:1px 5px;border-radius:2px;letter-spacing:0.04em">'
            f'{s["icon"]}</span>'
            f'<span style="font-size:11px;font-weight:600;color:#0f172a">'
            f'{_html.escape(t_type)}</span>'
            f'<span style="font-size:10px;color:#94a3b8">({count})</span>'
            f'</div></td>'
            f'<td style="padding:7px 10px;border-bottom:1px solid #f1f5f9;'
            f'font-size:11px;color:#475569">{_html.escape(fabric_eq)}</td>'
            f'<td style="padding:7px 10px;border-bottom:1px solid #f1f5f9">'
            f'{_status_pill(status)}</td>'
            f'<td style="padding:7px 10px;border-bottom:1px solid #f1f5f9;'
            f'font-size:10px;color:#64748b">{_html.escape(strategy)}</td>'
            f'</tr>'
        )
    th = ('font-size:10px;font-weight:700;color:#64748b;text-transform:uppercase;'
          'letter-spacing:0.06em;border-bottom:2px solid #e2e8f0;padding:8px 10px;text-align:left')
    return (
        f'<div style="overflow-x:auto">'
        f'<table style="width:100%;border-collapse:collapse">'
        f'<thead><tr style="background:#f8fafc">'
        f'<th style="{th}">Informatica Type</th>'
        f'<th style="{th}">Fabric Equivalent</th>'
        f'<th style="{th}">Compatibility</th>'
        f'<th style="{th}">Migration Strategy</th>'
        f'</tr></thead><tbody>{rows}</tbody></table></div>'
    )


def render_readiness_heatmap(items: list[tuple[str, str, str]]) -> str:
    cell_cfg = {
        "green": ("#f0fdf4", "#166534", "#86efac", "Ready"),
        "amber": ("#fefce8", "#854d0e", "#fde047", "Review"),
        "red":   ("#fff5f5", "#9f1239", "#fda4af", "Action"),
    }
    cells = ""
    for label, status, note in items:
        bg, tc, border, badge = cell_cfg.get(status, cell_cfg["amber"])
        cells += (
            f'<div style="background:{bg};border:1px solid {border};border-radius:7px;'
            f'padding:9px 11px">'
            f'<div style="display:flex;align-items:center;justify-content:space-between;'
            f'margin-bottom:3px">'
            f'<span style="font-size:11px;font-weight:700;color:#0f172a">'
            f'{_html.escape(label)}</span>'
            f'<span style="background:{bg};color:{tc};border:1px solid {border};'
            f'font-size:8px;font-weight:700;padding:1px 6px;border-radius:2px;'
            f'letter-spacing:0.05em;text-transform:uppercase">{badge}</span>'
            f'</div>'
            f'<div style="font-size:10px;color:#64748b">{_html.escape(note)}</div>'
            f'</div>'
        )
    return (
        f'<div style="display:grid;grid-template-columns:1fr 1fr;gap:6px">{cells}</div>'
    )


# ── Sidebar ───────────────────────────────────────────────────────────────────

st.sidebar.markdown(
    '<p style="color:white;font-size:14px;font-weight:700;margin-bottom:2px;'
    'letter-spacing:0.01em">Migration Assessor</p>'
    '<p style="color:#8ba3c7;font-size:11px;margin-bottom:0">'
    'Informatica \u2192 Microsoft Fabric</p>',
    unsafe_allow_html=True,
)
st.sidebar.divider()

source_type_choice = st.sidebar.radio(
    "Source Type",
    ["PowerCenter (XML)", "IICS Cloud (JSON)"],
)

st.sidebar.markdown(
    '<p style="color:#8ba3c7;font-size:10px;font-weight:700;'
    'text-transform:uppercase;letter-spacing:0.06em;margin-bottom:6px">'
    'Sample Files</p>',
    unsafe_allow_html=True,
)

if source_type_choice == "PowerCenter (XML)":
    current_samples = PC_SAMPLES
    sample_label    = "PowerCenter samples"
    upload_types    = ["xml"]
    upload_label    = "Upload PowerCenter XML Export"
else:
    current_samples = IICS_SAMPLES
    sample_label    = "IICS samples"
    upload_types    = ["json"]
    upload_label    = "Upload IICS Pipeline JSON"

sample_choice = st.sidebar.selectbox(
    sample_label,
    ["— select —"] + list(current_samples.keys()),
    label_visibility="collapsed",
)

st.sidebar.markdown(
    '<p style="color:#8ba3c7;font-size:10px;font-weight:700;'
    'text-transform:uppercase;letter-spacing:0.06em;margin:12px 0 8px 0">'
    'Node Types</p>'
    '<div style="display:flex;flex-wrap:wrap;gap:4px">'
    '<span style="background:#166534;color:#f0fdf4;font-size:9px;font-weight:700;'
    'padding:2px 7px;border-radius:3px;letter-spacing:0.04em">SRC</span>'
    '<span style="background:#1e40af;color:#eff6ff;font-size:9px;font-weight:700;'
    'padding:2px 7px;border-radius:3px;letter-spacing:0.04em">TGT</span>'
    '<span style="background:#854d0e;color:#fefce8;font-size:9px;font-weight:700;'
    'padding:2px 7px;border-radius:3px;letter-spacing:0.04em">EXP</span>'
    '<span style="background:#6b21a8;color:#fdf4ff;font-size:9px;font-weight:700;'
    'padding:2px 7px;border-radius:3px;letter-spacing:0.04em">FLT</span>'
    '<span style="background:#9f1239;color:#fff1f2;font-size:9px;font-weight:700;'
    'padding:2px 7px;border-radius:3px;letter-spacing:0.04em">AGG</span>'
    '<span style="background:#3730a3;color:#eef2ff;font-size:9px;font-weight:700;'
    'padding:2px 7px;border-radius:3px;letter-spacing:0.04em">JNR</span>'
    '</div>',
    unsafe_allow_html=True,
)
st.sidebar.divider()
st.sidebar.markdown(
    '<div style="font-size:11px;line-height:2.2;color:#8ba3c7">'
    '<span style="color:#4ade80;font-weight:600">&#10003; Phase 1:</span>'
    ' PowerCenter XML<br>'
    '<span style="color:#4ade80;font-weight:600">&#10003; Phase 2:</span>'
    ' IICS Cloud JSON<br>'
    '<span style="color:#4a5568;font-weight:600">&#10097; Phase 3:</span>'
    ' Conversion Engine'
    '</div>',
    unsafe_allow_html=True,
)

# ── Main area ─────────────────────────────────────────────────────────────────

# Page header
st.markdown(
    '<div style="padding:4px 0 12px 0;border-bottom:1px solid #e2e8f0;margin-bottom:14px">'
    '<h1 style="font-size:22px;font-weight:700;color:#0f172a;margin:0;'
    'letter-spacing:-0.02em;line-height:1.2">Informatica to Fabric Migration</h1>'
    '<div style="font-size:12px;color:#94a3b8;margin-top:4px">'
    'Informatica PowerCenter / IICS Cloud'
    ' &#8594; Microsoft Fabric Assessment Engine'
    '</div></div>',
    unsafe_allow_html=True,
)

# Top bar
st.markdown(
    '<div style="background:linear-gradient(90deg,#0f172a 0%,#132238 100%);'
    'padding:9px 18px;border-radius:10px;'
    'display:flex;align-items:center;justify-content:space-between;'
    'margin-bottom:14px">'
    '<div>'
    '<div style="color:white;font-size:13px;font-weight:600;letter-spacing:0.01em">'
    'Informatica &#8594; Microsoft Fabric</div>'
    '<div style="color:#7d9dbf;font-size:11px;margin-top:1px">'
    'Pipeline Migration Assessment Engine</div>'
    '</div>'
    '<div style="background:#1e3a5f;color:#bfdbfe;font-size:10px;font-weight:600;'
    'padding:3px 12px;border-radius:20px;border:1px solid #2d4d73;'
    'letter-spacing:0.06em;text-transform:uppercase">'
    'Migration Intelligence Active</div>'
    '</div>',
    unsafe_allow_html=True,
)

# File uploader
uploaded_file = st.file_uploader(
    upload_label, type=upload_types, key=f"uploader_{source_type_choice}",
)

with st.expander("What files are supported?"):
    st.markdown(
        "**PowerCenter:** Export from PowerCenter Designer \u2192 "
        "Repository \u2192 Export Objects \u2192 XML format\n\n"
        "**IICS:** Export from IICS \u2192 Design \u2192 Mappings \u2192 Export as JSON"
    )

# ── Determine what to assess ──────────────────────────────────────────────────

report: AssessmentReport | None = None

if sample_choice != "— select —":
    sample_filename = current_samples[sample_choice]
    sample_path = SAMPLES_DIR / sample_filename
    if not sample_path.exists():
        st.error(f"Sample file not found: {sample_path}")
        st.stop()
    content = sample_path.read_bytes()
    try:
        graph = detect_and_parse(sample_filename, content)
        st.session_state["_last_graph"] = graph
        st.session_state["_total_mappings"] = graph.total_mappings_in_file
        report = assess(graph)
    except Exception as exc:
        st.error(f"Error assessing sample: {exc}")

elif uploaded_file is not None:
    content = uploaded_file.read()
    try:
        graph = detect_and_parse(uploaded_file.name, content)
        st.session_state["_last_graph"] = graph
        st.session_state["_total_mappings"] = graph.total_mappings_in_file
        report = assess(graph)
    except ValueError as exc:
        st.error(str(exc))
    except Exception as exc:
        st.error(f"Assessment error: {exc}")

# ── Render ────────────────────────────────────────────────────────────────────

if report is None:
    # ── Landing screen ────────────────────────────────────────────────────────
    st.markdown(
        '<div style="background:white;border:1px solid #e2e8f0;border-radius:10px;'
        'padding:18px 22px;margin-bottom:12px">'
        '<div style="font-size:15px;font-weight:700;color:#0f172a;margin-bottom:3px">'
        'Informatica &#8594; Microsoft Fabric</div>'
        '<div style="font-size:13px;color:#64748b">'
        'Migration Assessment Engine \u2014 Phase 1 + 2 Active</div>'
        '</div>',
        unsafe_allow_html=True,
    )
    col_left, col_right = st.columns(2)
    with col_left:
        st.markdown(
            _card(
                _lbl("What this tool does") +
                '<ul style="font-size:13px;color:#475569;line-height:2.2;'
                'padding-left:18px;margin:0">'
                '<li>Analyzes Informatica pipeline complexity automatically</li>'
                '<li>Detects migration blockers and risk flags</li>'
                '<li>Recommends the right Microsoft Fabric target</li>'
                '<li>Estimates migration confidence and effort</li>'
                '</ul>'
            ),
            unsafe_allow_html=True,
        )
    with col_right:
        st.markdown(
            _card(
                _lbl("How it works") +
                '<div style="font-size:12px;color:#475569;line-height:2.4">'
                '<span style="background:#eff6ff;color:#1e40af;padding:2px 9px;'
                'border-radius:4px;font-weight:700;font-size:11px">1</span>'
                '&nbsp; Upload an XML or JSON pipeline export<br>'
                '<span style="background:#eff6ff;color:#1e40af;padding:2px 9px;'
                'border-radius:4px;font-weight:700;font-size:11px">2</span>'
                '&nbsp; Automatic complexity, risk &amp; confidence analysis<br>'
                '<span style="background:#eff6ff;color:#1e40af;padding:2px 9px;'
                'border-radius:4px;font-weight:700;font-size:11px">3</span>'
                '&nbsp; Get Fabric migration target &amp; effort estimate'
                '</div>'
            ),
            unsafe_allow_html=True,
        )
    c1, c2 = st.columns(2)
    with c1:
        st.markdown(
            _card(
                _lbl("PowerCenter (On-Premise)") +
                '<div style="font-size:13px;color:#475569">'
                'Accepts <strong>.xml</strong> POWERMART exports<br>'
                '<span style="font-size:11px;color:#94a3b8">Full assessment \u2014 Phase 1 active</span>'
                '</div>'
            ),
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown(
            _card(
                _lbl("IICS Cloud") +
                '<div style="font-size:13px;color:#475569">'
                'Accepts <strong>.json</strong> DTEMPLATE exports<br>'
                '<span style="font-size:11px;color:#94a3b8">Full assessment \u2014 Phase 2 active</span>'
                '</div>'
            ),
            unsafe_allow_html=True,
        )
    st.markdown(
        '<div style="text-align:center;color:#94a3b8;font-size:12px;margin-top:6px">'
        'Select a sample from the sidebar or upload a file above to begin'
        '</div>',
        unsafe_allow_html=True,
    )

elif report.is_phase2_stub:
    # ── Phase 2 stub ──────────────────────────────────────────────────────────
    st.markdown(
        '<div style="background:#fdf4ff;border:1px solid #d8b4fe;border-radius:10px;'
        'padding:13px 16px;margin-bottom:12px">'
        '<div style="font-size:13px;font-weight:700;color:#6b21a8;margin-bottom:4px">'
        'Phase 2 Preview</div>'
        f'<div style="font-size:12px;color:#7e22ce">{_html.escape(report.phase2_message)}</div>'
        '</div>',
        unsafe_allow_html=True,
    )

    st.markdown(
        f'<div style="background:white;border:1px solid #e2e8f0;border-radius:10px;'
        f'padding:13px 16px;margin-bottom:12px">'
        f'<div style="font-size:12px;font-weight:700;color:#0f172a;margin-bottom:3px">'
        f'Pipeline: {_html.escape(report.pipeline_name)}</div>'
        f'<div style="font-size:11px;color:#64748b">Source system: IICS Cloud \u2014 '
        f'full assessment available once Phase 2 parser is active</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    c1, c2, c3, c4 = st.columns(4)
    for col, label in zip([c1, c2, c3, c4],
                           ["Transformations", "Complexity", "Risk Flags", "Graph Depth"]):
        col.markdown(
            f'<div class="mcard" style="opacity:0.4">'
            f'<div style="font-size:10px;font-weight:700;color:#64748b;'
            f'text-transform:uppercase;letter-spacing:0.08em;margin-bottom:10px">'
            f'{label}</div>'
            f'<div style="font-size:28px;font-weight:700;color:#cbd5e1;'
            f'letter-spacing:-0.02em">\u2014</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

    st.markdown(
        '<p style="color:#94a3b8;font-style:italic;font-size:12px;margin-top:8px">'
        'Full assessment dashboard will appear here once Phase 2 parser is activated.</p>',
        unsafe_allow_html=True,
    )
    st.divider()
    col_p1, col_p2 = st.columns(2)
    with col_p1:
        st.markdown(
            '<div style="background:#f0fdf4;border:1px solid #86efac;border-radius:10px;'
            'padding:13px 15px">'
            '<div style="font-size:12px;font-weight:700;color:#166534;margin-bottom:5px">'
            'Phase 1 \u2014 PowerCenter XML</div>'
            '<div style="font-size:11px;color:#15803d;line-height:1.8">'
            '\u2022 XML parsing &nbsp; \u2022 Complexity scoring<br>'
            '\u2022 Risk flagging &nbsp; \u2022 Fabric target recommendation'
            '</div></div>',
            unsafe_allow_html=True,
        )
    with col_p2:
        st.markdown(
            '<div style="background:#fdf4ff;border:1px solid #d8b4fe;border-radius:10px;'
            'padding:13px 15px">'
            '<div style="font-size:12px;font-weight:700;color:#6b21a8;margin-bottom:5px">'
            'Phase 2 \u2014 IICS Cloud JSON</div>'
            '<div style="font-size:11px;color:#7e22ce;line-height:1.8">'
            '\u2022 JSON parsing &nbsp; \u2022 Same assessment pipeline<br>'
            '\u2022 Identical dashboard experience'
            '</div></div>',
            unsafe_allow_html=True,
        )

else:
    # ── Full report ───────────────────────────────────────────────────────────

    # Derived metrics
    confidence_score, confidence_label = compute_migration_confidence(report)
    coverage_pct, coverage_per_type    = compute_automation_coverage(report)
    effort_label, effort_sub, effort_reduction = compute_effort_estimate(report)
    exec_lines  = generate_executive_summary(report, confidence_score, coverage_pct, effort_label)
    rec_reasons = generate_recommendation_reasons(report)
    heatmap_items = compute_readiness_heatmap(report)
    opt_insights  = generate_optimization_insights(report)

    high_c = sum(1 for f in report.risk_flags if f.severity == "High")
    med_c  = sum(1 for f in report.risk_flags if f.severity == "Medium")
    low_c  = sum(1 for f in report.risk_flags if f.severity == "Low")

    total_mappings = st.session_state.get("_total_mappings", 1)
    graph_obj = st.session_state.get("_last_graph")

    # ── Pipeline header strip ─────────────────────────────────────────────────
    if report.source_type.value == "IICS (Cloud)":
        src_badge = _pill("IICS Cloud", "#f3e8ff", "#6b21a8", "#d8b4fe")
    else:
        src_badge = _pill("PowerCenter", "#e6f1fb", "#185fa5", "#85b7eb")
    sys_pill = (
        f'<span style="background:#f1f5f9;color:#475569;font-size:11px;font-weight:600;'
        f'padding:3px 10px;border-radius:3px;border:1px solid #e2e8f0">'
        f'{_html.escape(report.source_system)}</span>'
    )
    st.markdown(
        f'<div style="background:white;border:1px solid #e2e8f0;border-radius:10px;'
        f'padding:12px 16px;margin-bottom:10px;'
        f'display:flex;align-items:center;justify-content:space-between">'
        f'<div>'
        f'<div style="font-size:16px;font-weight:700;color:#0f172a;letter-spacing:-0.01em">'
        f'{_html.escape(report.pipeline_name)}</div>'
        f'<div style="font-size:11px;color:#64748b;margin-top:3px">'
        f'Source: {_html.escape(report.source_system)}'
        f' &nbsp;\u00b7&nbsp; {report.total_transformations} transformations'
        f' &nbsp;\u00b7&nbsp; Depth: {report.graph_depth}'
        f'</div>'
        f'</div>'
        f'<div style="display:flex;gap:6px;align-items:center">{src_badge}{sys_pill}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    # ── Portfolio summary strip ───────────────────────────────────────────────
    if total_mappings > 1:
        st.info(
            f"{total_mappings} mappings found in this file \u2014 "
            f"showing assessment for: **{report.pipeline_name}**"
        )

    # ── Executive summary ─────────────────────────────────────────────────────
    bullet_html = "".join(
        f'<div style="font-size:12px;color:#334155;line-height:1.6;padding:2px 0">'
        f'\u2022 {_html.escape(line)}</div>'
        for line in exec_lines
    )
    st.markdown(
        _card(
            _lbl("Assessment Summary") +
            f'<div style="background:#f8fafc;border-radius:6px;padding:10px 12px">'
            f'{bullet_html}'
            f'</div>'
        ),
        unsafe_allow_html=True,
    )

    # ── Row A: Intelligence metrics (3 wide cards) ────────────────────────────
    conf_color = "#166534" if confidence_score >= 80 else ("#d97706" if confidence_score >= 50 else "#dc2626")
    cov_color  = "#166534" if coverage_pct >= 75 else ("#d97706" if coverage_pct >= 50 else "#dc2626")

    ca1, ca2, ca3 = st.columns(3)
    with ca1:
        st.markdown(
            f'<div class="mcard-wide">'
            f'{_lbl("Migration Confidence", "8px")}'
            f'<div style="font-size:30px;font-weight:700;color:{conf_color};'
            f'letter-spacing:-0.02em;line-height:1">{confidence_score}%</div>'
            f'{_pbar(confidence_score, conf_color)}'
            f'<div style="font-size:11px;color:#64748b;margin-top:7px">'
            f'{confidence_label}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
    with ca2:
        st.markdown(
            f'<div class="mcard-wide">'
            f'{_lbl("Automation Coverage", "8px")}'
            f'<div style="font-size:30px;font-weight:700;color:{cov_color};'
            f'letter-spacing:-0.02em;line-height:1">{coverage_pct}%</div>'
            f'{_pbar(coverage_pct, cov_color)}'
            f'<div style="font-size:11px;color:#64748b;margin-top:7px">'
            f'auto-convertible transformations</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
    with ca3:
        st.markdown(
            f'<div class="mcard-wide">'
            f'{_lbl("Estimated Migration Effort", "8px")}'
            f'<div style="font-size:30px;font-weight:700;color:#0f172a;'
            f'letter-spacing:-0.02em;line-height:1">{effort_label}</div>'
            f'<div style="font-size:11px;color:#94a3b8;margin-top:7px">'
            f'{effort_sub}</div>'
            f'<div style="font-size:10px;color:#64748b;margin-top:4px">'
            f'Automation reduces effort by ~{effort_reduction}%</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height:6px'></div>", unsafe_allow_html=True)

    # ── Row B: Core technical metrics (4 compact cards) ───────────────────────
    flag_color = "#dc2626" if high_c > 0 else ("#d97706" if med_c > 0 else "#16a34a")

    cmplx_cfg = {
        "Low":    ("background:#f0fdf4", "#166534", "#86efac"),
        "Medium": ("background:#fefce8", "#854d0e", "#fde047"),
        "High":   ("background:#fff1f2", "#9f1239", "#fda4af"),
    }
    cx_bg, cx_text, cx_border = cmplx_cfg.get(
        report.complexity_score, ("background:#f8fafc", "#475569", "#e2e8f0")
    )
    cx_short = report.complexity_rationale[:52] + ("\u2026" if len(report.complexity_rationale) > 52 else "")

    cb1, cb2, cb3, cb4 = st.columns(4)
    with cb1:
        st.markdown(
            f'<div class="mcard">'
            f'<div style="font-size:10px;font-weight:700;color:#64748b;'
            f'text-transform:uppercase;letter-spacing:0.08em;margin-bottom:10px">'
            f'Transformations</div>'
            f'<div style="font-size:28px;font-weight:700;color:#0f172a;'
            f'line-height:1;letter-spacing:-0.02em">{report.total_transformations}</div>'
            f'<div style="font-size:10px;color:#94a3b8;margin-top:6px">'
            f'across 1 mapping</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
    with cb2:
        st.markdown(
            f'<div class="mcard">'
            f'<div style="font-size:10px;font-weight:700;color:#64748b;'
            f'text-transform:uppercase;letter-spacing:0.08em;margin-bottom:10px">'
            f'Complexity</div>'
            f'<div><span style="{cx_bg};color:{cx_text};border:1px solid {cx_border};'
            f'padding:4px 16px;border-radius:20px;font-size:13px;font-weight:700;'
            f'letter-spacing:0.02em">{report.complexity_score}</span></div>'
            f'<div style="font-size:10px;color:#94a3b8;margin-top:8px;line-height:1.4">'
            f'{_html.escape(cx_short)}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
    with cb3:
        st.markdown(
            f'<div class="mcard">'
            f'<div style="font-size:10px;font-weight:700;color:#64748b;'
            f'text-transform:uppercase;letter-spacing:0.08em;margin-bottom:10px">'
            f'Risk Flags</div>'
            f'<div style="font-size:28px;font-weight:700;color:{flag_color};'
            f'line-height:1;letter-spacing:-0.02em">{len(report.risk_flags)}</div>'
            f'<div style="font-size:10px;color:#94a3b8;margin-top:6px">'
            f'{high_c} High &middot; {med_c} Med &middot; {low_c} Low</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
    with cb4:
        st.markdown(
            f'<div class="mcard">'
            f'<div style="font-size:10px;font-weight:700;color:#64748b;'
            f'text-transform:uppercase;letter-spacing:0.08em;margin-bottom:10px">'
            f'Graph Depth</div>'
            f'<div style="font-size:28px;font-weight:700;color:#0f172a;'
            f'line-height:1;letter-spacing:-0.02em">{report.graph_depth}</div>'
            f'<div style="font-size:10px;color:#94a3b8;margin-top:6px">'
            f'transformation hops</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height:4px'></div>", unsafe_allow_html=True)

    # ── Pipeline flow ─────────────────────────────────────────────────────────
    if graph_obj is not None:
        flow_html = render_pipeline_flow(graph_obj)
        st.markdown(
            _card(
                _lbl("Pipeline Flow") +
                f'<div style="overflow-x:auto">{flow_html}</div>'
            ),
            unsafe_allow_html=True,
        )
        st.caption(
            f"Pipeline flow: {len(graph_obj.nodes)} nodes "
            f"\u00b7 {len(graph_obj.edges)} connections "
            f"\u00b7 depth {report.graph_depth}"
        )

    # ── Transformation breakdown + Fabric mapping ─────────────────────────────
    import pandas as pd

    col_chart, col_table = st.columns([2, 1])
    with col_chart:
        chart_html = render_breakdown_chart(report.transformation_breakdown)
        st.markdown(
            _card(_lbl("Transformation Breakdown") + chart_html),
            unsafe_allow_html=True,
        )
        st.caption(f"Source system: **{report.source_system}**")
    with col_table:
        if report.transformation_breakdown:
            rows_df = [
                {
                    "Type": t,
                    "Count": c,
                    "Auto%": AUTOMATION_RATES.get(t, 60),
                    "Fabric Equivalent": FABRIC_EQUIV.get(t, "Review required"),
                }
                for t, c in sorted(report.transformation_breakdown.items(), key=lambda x: -x[1])
            ]
            df = pd.DataFrame(rows_df)
            st.markdown(_lbl("Fabric Mapping"), unsafe_allow_html=True)
            st.dataframe(df, hide_index=True, use_container_width=True)

    # ── Readiness heatmap (full width) ────────────────────────────────────────
    heatmap_html = render_readiness_heatmap(heatmap_items)
    st.markdown(
        _card(_lbl("Readiness Assessment Matrix") + heatmap_html),
        unsafe_allow_html=True,
    )

    # ── Risk flags ────────────────────────────────────────────────────────────
    flag_sev_cfg = {
        "High":   {"bg": "#fff5f5", "border": "#ef4444", "title": "#9f1239",
                   "bbg": "#ef4444", "btxt": "white"},
        "Medium": {"bg": "#fffaf0", "border": "#f97316", "title": "#9a3412",
                   "bbg": "#f97316", "btxt": "white"},
        "Low":    {"bg": "#f8fbff", "border": "#3b82f6", "title": "#1e40af",
                   "bbg": "#3b82f6", "btxt": "white"},
    }
    flags_html = _lbl("Risk Flags")
    if not report.risk_flags:
        flags_html += (
            '<div style="background:#f0fdf4;border:1px solid #86efac;border-radius:7px;'
            'padding:11px 14px;display:flex;align-items:center;gap:10px">'
            '<span style="background:#166534;color:white;font-size:9px;font-weight:700;'
            'padding:2px 7px;border-radius:2px;letter-spacing:0.05em;flex-shrink:0">'
            'CLEAR</span>'
            '<span style="font-size:12px;font-weight:600;color:#166534">'
            'No risk flags \u2014 strong candidate for automated migration'
            '</span></div>'
        )
    else:
        for sev in ("High", "Medium", "Low"):
            sev_flags = [f for f in report.risk_flags if f.severity == sev]
            if not sev_flags:
                continue
            s = flag_sev_cfg[sev]
            for flag in sev_flags:
                flags_html += (
                    f'<div style="background:{s["bg"]};border-left:3px solid {s["border"]};'
                    f'border-radius:0 7px 7px 0;padding:9px 13px;margin-bottom:7px;'
                    f'display:flex;align-items:flex-start;gap:9px">'
                    f'<span style="background:{s["bbg"]};color:{s["btxt"]};'
                    f'font-size:9px;font-weight:700;padding:2px 7px;border-radius:2px;'
                    f'letter-spacing:0.05em;text-transform:uppercase;flex-shrink:0;'
                    f'margin-top:1px">{sev}</span>'
                    f'<div style="min-width:0">'
                    f'<div style="font-size:12px;font-weight:700;color:{s["title"]}">'
                    f'{_html.escape(flag.flag_type)}</div>'
                    f'<div style="font-size:11px;color:#64748b;margin-top:2px;line-height:1.4">'
                    f'{_html.escape(flag.description)}</div>'
                    f'<div style="font-size:10px;color:#94a3b8;margin-top:2px">'
                    f'{_html.escape(flag.transformation_name)}</div>'
                    f'</div></div>'
                )
        flags_html += (
            f'<div style="font-size:11px;color:#94a3b8;margin-top:6px;'
            f'padding-top:7px;border-top:1px solid #f1f5f9">'
            f'{high_c} High &nbsp;&nbsp; {med_c} Medium &nbsp;&nbsp; {low_c} Low'
            f'</div>'
        )
    st.markdown(_card(flags_html), unsafe_allow_html=True)

    # ── Migration readiness + Fabric target ───────────────────────────────────
    col_ready, col_target = st.columns(2)

    with col_ready:
        if report.migration_readiness == "Ready":
            banner = (
                '<div style="background:#f0fdf4;border:1px solid #86efac;'
                'border-radius:7px;padding:11px 13px">'
                '<div style="display:flex;align-items:center;gap:8px">'
                '<span style="background:#166534;color:white;font-size:9px;font-weight:700;'
                'padding:2px 7px;border-radius:2px;letter-spacing:0.05em">READY</span>'
                '<span style="font-size:12px;font-weight:700;color:#166534">'
                'Ready for Automated Migration</span>'
                '</div>'
                '<div style="font-size:11px;color:#15803d;margin-top:5px">'
                'All transformations map directly to Fabric</div>'
                '</div>'
            )
        elif report.migration_readiness == "Needs Review":
            banner = (
                '<div style="background:#fefce8;border:1px solid #fde047;'
                'border-radius:7px;padding:11px 13px">'
                '<div style="display:flex;align-items:center;gap:8px">'
                '<span style="background:#854d0e;color:white;font-size:9px;font-weight:700;'
                'padding:2px 7px;border-radius:2px;letter-spacing:0.05em">REVIEW</span>'
                '<span style="font-size:12px;font-weight:700;color:#854d0e">'
                'Needs Review Before Migration</span>'
                '</div>'
                '<div style="font-size:11px;color:#713f12;margin-top:5px">'
                'Resolve flagged items before proceeding</div>'
                '</div>'
            )
        else:
            banner = (
                '<div style="background:#fff5f5;border:1px solid #fda4af;'
                'border-radius:7px;padding:11px 13px">'
                '<div style="display:flex;align-items:center;gap:8px">'
                '<span style="background:#9f1239;color:white;font-size:9px;font-weight:700;'
                'padding:2px 7px;border-radius:2px;letter-spacing:0.05em">BLOCKED</span>'
                '<span style="font-size:12px;font-weight:700;color:#9f1239">'
                'Manual Intervention Required</span>'
                '</div>'
                '<div style="font-size:11px;color:#be123c;margin-top:5px">'
                'High-severity blockers detected</div>'
                '</div>'
            )
        rationale = (
            f'<div style="background:#f8fafc;border-radius:6px;padding:9px 11px;'
            f'font-size:11px;color:#475569;line-height:1.6;margin-top:8px">'
            f'{_html.escape(report.complexity_rationale)}</div>'
        )
        st.markdown(
            _card(_lbl("Migration Readiness") + banner + rationale),
            unsafe_allow_html=True,
        )

    with col_target:
        tgt_key = report.recommended_fabric_target
        cfg = FABRIC_TARGET_CFG.get(tgt_key, FABRIC_TARGET_CFG["PySpark Notebook"])
        target_box = (
            f'<div style="background:{cfg["bg"]};border:1px solid {cfg["border"]};'
            f'border-radius:9px;padding:20px 16px;text-align:center;'
            f'display:flex;flex-direction:column;align-items:center;justify-content:center">'
            f'<div style="font-size:14px;font-weight:700;color:{cfg["title_color"]};'
            f'margin-bottom:8px;letter-spacing:0.01em">{cfg["title"]}</div>'
            f'<div style="font-size:11px;color:{cfg["title_color"]};opacity:0.75;'
            f'margin-bottom:13px;line-height:1.5;max-width:200px">{cfg["desc"]}</div>'
            f'<span style="background:{cfg["tag_bg"]};color:white;padding:4px 16px;'
            f'border-radius:20px;font-size:10px;font-weight:700;letter-spacing:0.06em;'
            f'text-transform:uppercase">{cfg["tag"]}</span>'
            f'</div>'
        )
        # Why this recommendation panel
        rec_bullets = "".join(
            f'<div style="font-size:11px;color:#334155;line-height:1.6;padding:2px 0">'
            f'\u2022 {_html.escape(r)}</div>'
            for r in rec_reasons
        )
        why_panel = (
            f'<div style="background:#f8fafc;border-radius:6px;padding:10px 12px;'
            f'margin-top:10px">'
            f'<div style="font-size:10px;font-weight:700;color:#64748b;'
            f'text-transform:uppercase;letter-spacing:0.08em;margin-bottom:7px">'
            f'Why this recommendation?</div>'
            f'{rec_bullets}</div>'
        )
        st.markdown(
            _card(_lbl("Recommended Fabric Target") + target_box + why_panel),
            unsafe_allow_html=True,
        )

    # ── Transformation guidance (expander) ────────────────────────────────────
    guidance_html = render_transformation_guidance(report)
    if guidance_html:
        with st.expander("Transformation Guidance — per-type migration recommendations"):
            st.markdown(guidance_html, unsafe_allow_html=True)

    # ── Fabric compatibility matrix (expander) ────────────────────────────────
    compat_html = render_compatibility_matrix(report)
    if compat_html:
        with st.expander("Fabric Compatibility Matrix — full type mapping"):
            st.markdown(compat_html, unsafe_allow_html=True)

    # ── Optimization insights ─────────────────────────────────────────────────
    if opt_insights:
        insight_level_cfg = {
            "ok":   ("#f0fdf4", "#166534", "#86efac"),
            "info": ("#eff6ff", "#1e40af", "#93c5fd"),
            "warn": ("#fffaf0", "#9a3412", "#fde68a"),
        }
        insights_html = _lbl("Architecture & Cost Insights")
        for ins in opt_insights:
            bg, tc, bc = insight_level_cfg.get(ins["level"], insight_level_cfg["info"])
            badge_text = {"ok": "OK", "info": "INFO", "warn": "REVIEW"}.get(ins["level"], "INFO")
            insights_html += (
                f'<div style="background:{bg};border:1px solid {bc};border-left:3px solid {bc};'
                f'border-radius:0 7px 7px 0;padding:9px 12px;margin-bottom:6px;'
                f'display:flex;align-items:flex-start;gap:8px">'
                f'<span style="background:{tc};color:white;font-size:9px;font-weight:700;'
                f'padding:2px 6px;border-radius:2px;letter-spacing:0.04em;'
                f'flex-shrink:0;margin-top:1px">{badge_text}</span>'
                f'<span style="font-size:11px;color:{tc};line-height:1.5">'
                f'{_html.escape(ins["text"])}</span>'
                f'</div>'
            )
        st.markdown(_card(insights_html), unsafe_allow_html=True)

    # ── Migration path ────────────────────────────────────────────────────────
    approach_desc = FABRIC_EXPLANATIONS.get(report.recommended_fabric_target, "")
    step1_html = (
        f'<div style="background:white;border:1px solid #e2e8f0;border-radius:9px;'
        f'padding:18px 12px;text-align:center;min-height:100px;'
        f'display:flex;flex-direction:column;align-items:center;justify-content:center">'
        f'<div style="font-size:10px;font-weight:700;color:#94a3b8;'
        f'text-transform:uppercase;letter-spacing:0.07em;margin-bottom:7px">Source System</div>'
        f'<div style="font-size:13px;font-weight:700;color:#0f172a;letter-spacing:0.01em">'
        f'{_html.escape(report.source_system)}</div>'
        f'<div style="font-size:10px;color:#94a3b8;margin-top:4px">'
        f'{_html.escape(report.source_type.value)}</div>'
        f'</div>'
    )
    step2_html = (
        f'<div style="background:#f8fbff;border:1px solid #bfdbfe;border-radius:9px;'
        f'padding:18px 12px;text-align:center;min-height:100px;'
        f'display:flex;flex-direction:column;align-items:center;justify-content:center">'
        f'<div style="font-size:10px;font-weight:700;color:#94a3b8;'
        f'text-transform:uppercase;letter-spacing:0.07em;margin-bottom:7px">Migration Approach</div>'
        f'<div style="font-size:13px;font-weight:700;color:#1e40af;letter-spacing:0.01em">'
        f'{_html.escape(report.recommended_fabric_target)}</div>'
        f'<div style="font-size:10px;color:#60a5fa;margin-top:4px;line-height:1.5">'
        f'{_html.escape(approach_desc)}</div>'
        f'</div>'
    )
    step3_html = (
        '<div style="background:#f6fdf8;border:1px solid #bbf7d0;border-radius:9px;'
        'padding:18px 12px;text-align:center;min-height:100px;'
        'display:flex;flex-direction:column;align-items:center;justify-content:center">'
        '<div style="font-size:10px;font-weight:700;color:#94a3b8;'
        'text-transform:uppercase;letter-spacing:0.07em;margin-bottom:7px">Fabric Target</div>'
        '<div style="font-size:13px;font-weight:700;color:#166534;letter-spacing:0.01em">'
        'Microsoft Fabric</div>'
        '<div style="font-size:10px;color:#15803d;margin-top:4px">'
        'Lakehouse \u00b7 Warehouse \u00b7 Notebook</div>'
        '</div>'
    )
    st.markdown(_lbl("Recommended Migration Path"), unsafe_allow_html=True)
    col1, arr1, col2, arr2, col3 = st.columns([5, 1, 5, 1, 5])
    col1.markdown(step1_html, unsafe_allow_html=True)
    arr1.markdown(
        '<div style="text-align:center;color:#cbd5e1;font-size:18px;font-weight:300;'
        'padding-top:40px;line-height:1">\u2192</div>',
        unsafe_allow_html=True,
    )
    col2.markdown(step2_html, unsafe_allow_html=True)
    arr2.markdown(
        '<div style="text-align:center;color:#cbd5e1;font-size:18px;font-weight:300;'
        'padding-top:40px;line-height:1">\u2192</div>',
        unsafe_allow_html=True,
    )
    col3.markdown(step3_html, unsafe_allow_html=True)

    # ── JSON preview + download ───────────────────────────────────────────────
    st.divider()
    safe_name   = report.pipeline_name.replace(" ", "_")
    report_json = json.dumps(report.model_dump(), indent=2)
    preview_snippet = (
        f'{{ "pipeline": "{_html.escape(report.pipeline_name)}", '
        f'"complexity": "{report.complexity_score}", '
        f'"confidence": {confidence_score}, '
        f'"coverage": {coverage_pct}, '
        f'"risk_flags": {len(report.risk_flags)}, '
        f'"target": "{_html.escape(report.recommended_fabric_target)}" }}'
    )
    st.markdown(
        f'<div style="background:#0f172a;border-radius:8px;padding:9px 15px;'
        f'font-family:monospace;font-size:11px;color:#93c5fd;line-height:1.7;'
        f'overflow:hidden;white-space:nowrap;text-overflow:ellipsis;'
        f'margin-bottom:8px;border:1px solid #1e3a5f">{preview_snippet}</div>',
        unsafe_allow_html=True,
    )
    col_dl, col_exp = st.columns([1, 2])
    with col_dl:
        st.download_button(
            label="Download Full Report",
            data=report_json,
            file_name=f"assessment_{safe_name}.json",
            mime="application/json",
            use_container_width=True,
        )
    with col_exp:
        with st.expander("View Full Assessment Report (JSON)"):
            st.json(report.model_dump())
