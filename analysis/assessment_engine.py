import networkx as nx

from models.intermediate_model import (
    AssessmentReport,
    PipelineGraph,
    RiskFlag,
    SourceType,
)

SQL_KEYWORDS = {"SELECT", "FROM", "WHERE", "JOIN"}
PATH_PATTERNS = {"C:\\", "\\\\"}

UNSUPPORTED_TYPES = {"Joiner", "Java Transformation", "Stored Procedure", "Normalizer"}
MEDIUM_TYPES = {"Aggregator", "Router"}

PHASE2_MESSAGE = (
    "IICS Cloud (JSON) parsing is coming in Phase 2. "
    "The full assessment pipeline — complexity scoring, risk flagging, and Fabric target "
    "recommendation — will work identically to PowerCenter once Phase 2 is implemented."
)


def _contains_sql(text: str) -> bool:
    upper = text.upper()
    return any(kw in upper for kw in SQL_KEYWORDS)


def _contains_path(text: str) -> bool:
    return any(p in text for p in PATH_PATTERNS)


def _compute_graph_depth(graph: PipelineGraph) -> tuple[int, RiskFlag | None]:
    G = nx.DiGraph()
    for node in graph.nodes:
        G.add_node(node.id)
    for edge in graph.edges:
        G.add_edge(edge.from_node, edge.to_node)
    try:
        depth = nx.dag_longest_path_length(G)
        return depth, None
    except Exception:
        flag = RiskFlag(
            flag_type="Cycle Detected",
            severity="High",
            description="The pipeline graph contains a cycle, which is unsupported in Microsoft Fabric.",
            transformation_name="(graph)",
        )
        return -1, flag


def assess(graph: PipelineGraph) -> AssessmentReport:
    # Phase 2 stub path
    if graph.raw_metadata.get("phase2_stub"):
        return AssessmentReport(
            pipeline_name=graph.pipeline_name,
            source_type=graph.source_type,
            source_system=graph.source_system,
            total_transformations=0,
            transformation_breakdown={},
            complexity_score="Unknown",
            complexity_rationale="Assessment not available — IICS JSON support coming in Phase 2.",
            risk_flags=[],
            recommended_fabric_target="To be determined in Phase 2",
            migration_readiness="Pending Phase 2",
            graph_depth=0,
            field_count=0,
            is_phase2_stub=True,
            phase2_message=PHASE2_MESSAGE,
        )

    # --- Full PowerCenter assessment ---

    # Exclude Source/Target from breakdown but count all nodes as transformations
    breakdown: dict[str, int] = {}
    for node in graph.nodes:
        if node.type not in ("Source", "Target"):
            breakdown[node.type] = breakdown.get(node.type, 0) + 1

    total_transformations = len(graph.nodes)
    node_types = {n.type for n in graph.nodes}
    intermediate_types = node_types - {"Source", "Target"}

    graph_depth, cycle_flag = _compute_graph_depth(graph)

    # Collect all expression text across all nodes
    all_expressions: list[tuple[str, str]] = []  # (node_name, expression)
    all_fields: list[tuple[str, str]] = []       # (node_name, field)
    for node in graph.nodes:
        for expr in node.expressions:
            all_expressions.append((node.name, expr))
        for field in node.fields:
            all_fields.append((node.name, field))

    field_count = len({f for _, f in all_fields})

    # --- Risk flags ---
    risk_flags: list[RiskFlag] = []

    if cycle_flag:
        risk_flags.append(cycle_flag)

    for node_name, expr in all_expressions:
        if _contains_sql(expr):
            risk_flags.append(RiskFlag(
                flag_type="SQL Override",
                severity="High",
                description=f"Expression contains SQL keywords — may require manual rewrite in Fabric.",
                transformation_name=node_name,
            ))
            break  # one flag per node group is enough for SQL; we'll iterate per-node below

    # Reset and do per-node checks
    risk_flags_set: set[str] = set()

    def add_flag(flag: RiskFlag) -> None:
        key = f"{flag.transformation_name}:{flag.flag_type}"
        if key not in risk_flags_set:
            risk_flags_set.add(key)
            risk_flags.append(flag)

    if cycle_flag:
        add_flag(cycle_flag)

    for node in graph.nodes:
        for expr in node.expressions:
            if _contains_sql(expr):
                add_flag(RiskFlag(
                    flag_type="SQL Override",
                    severity="High",
                    description="Expression contains SQL keywords — may require manual rewrite in Fabric.",
                    transformation_name=node.name,
                ))
            if _contains_path(expr):
                add_flag(RiskFlag(
                    flag_type="Hardcoded File Path",
                    severity="High",
                    description="Expression contains a hardcoded Windows file path.",
                    transformation_name=node.name,
                ))
        for field in node.fields:
            if _contains_path(field):
                add_flag(RiskFlag(
                    flag_type="Hardcoded File Path",
                    severity="High",
                    description="Field value contains a hardcoded Windows file path.",
                    transformation_name=node.name,
                ))

        t = node.type
        if t == "Java Transformation":
            add_flag(RiskFlag(
                flag_type="Java Transformation",
                severity="High",
                description="Java Transformations have no direct Fabric equivalent and require full rewrite.",
                transformation_name=node.name,
            ))
        elif t == "Stored Procedure":
            add_flag(RiskFlag(
                flag_type="Stored Procedure",
                severity="Medium",
                description="Stored Procedure calls must be reviewed and adapted for Fabric.",
                transformation_name=node.name,
            ))
        elif t == "Joiner":
            add_flag(RiskFlag(
                flag_type="Joiner Detected",
                severity="Medium",
                description="Joiner transformations require careful mapping to Fabric merge/join patterns.",
                transformation_name=node.name,
            ))
        elif t == "Normalizer":
            add_flag(RiskFlag(
                flag_type="Normalizer",
                severity="Medium",
                description="Normalizer transformations require pivot/unpivot logic in Fabric.",
                transformation_name=node.name,
            ))
        elif t in ("Lookup Procedure", "Lookup"):
            add_flag(RiskFlag(
                flag_type="Lookup Transformation",
                severity="Low",
                description="Lookup transformations should be validated against Fabric lookup patterns.",
                transformation_name=node.name,
            ))

    if total_transformations > 15:
        add_flag(RiskFlag(
            flag_type="Large Mapping",
            severity="Medium",
            description=f"Mapping has {total_transformations} transformations — consider splitting for maintainability.",
            transformation_name="(mapping)",
        ))

    # --- Complexity scoring ---
    has_high_flag = any(f.severity == "High" for f in risk_flags)
    has_unsupported = bool(intermediate_types & UNSUPPORTED_TYPES)
    has_sql_in_expressions = any(_contains_sql(e) for _, e in all_expressions)
    has_path = any(_contains_path(e) for _, e in all_expressions) or any(
        _contains_path(f) for _, f in all_fields
    )

    reasons: list[str] = []

    if (
        total_transformations > 10
        or has_unsupported
        or has_sql_in_expressions
        or (graph_depth > 6)
        or has_path
    ):
        complexity_score = "High"
        if total_transformations > 10:
            reasons.append(f"{total_transformations} transformations")
        if has_unsupported:
            reasons.append(f"unsupported types: {', '.join(intermediate_types & UNSUPPORTED_TYPES)}")
        if has_sql_in_expressions:
            reasons.append("SQL overrides in expressions")
        if graph_depth > 6:
            reasons.append(f"pipeline depth {graph_depth}")
        if has_path:
            reasons.append("hardcoded file paths")
        complexity_rationale = "High complexity due to: " + "; ".join(reasons) + "."

    elif (
        6 <= total_transformations <= 10
        or bool(intermediate_types & MEDIUM_TYPES)
    ):
        complexity_score = "Medium"
        if 6 <= total_transformations <= 10:
            reasons.append(f"{total_transformations} transformations")
        medium_found = intermediate_types & MEDIUM_TYPES
        if medium_found:
            reasons.append(f"medium-complexity types: {', '.join(medium_found)}")
        complexity_rationale = "Medium complexity due to: " + "; ".join(reasons) + "."

    else:
        complexity_score = "Low"
        complexity_rationale = (
            f"Low complexity: {total_transformations} transformations, "
            f"standard types only, pipeline depth {graph_depth}."
        )

    # --- Fabric target recommendation ---
    if complexity_score == "High" or has_high_flag:
        recommended_fabric_target = "PySpark Notebook"
    elif complexity_score == "Medium":
        recommended_fabric_target = "Pipeline + Dataflow"
    else:
        recommended_fabric_target = "Dataflow Gen2"

    # --- Migration readiness ---
    severities = {f.severity for f in risk_flags}
    if not risk_flags:
        migration_readiness = "Ready"
    elif "High" in severities:
        migration_readiness = "Manual Intervention Required"
    else:
        migration_readiness = "Needs Review"

    return AssessmentReport(
        pipeline_name=graph.pipeline_name,
        source_type=graph.source_type,
        source_system=graph.source_system,
        total_transformations=total_transformations,
        transformation_breakdown=breakdown,
        complexity_score=complexity_score,
        complexity_rationale=complexity_rationale,
        risk_flags=risk_flags,
        recommended_fabric_target=recommended_fabric_target,
        migration_readiness=migration_readiness,
        graph_depth=graph_depth,
        field_count=field_count,
    )
