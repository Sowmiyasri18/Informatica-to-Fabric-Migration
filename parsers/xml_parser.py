from lxml import etree

from models.intermediate_model import Edge, PipelineGraph, SourceType, TransformationNode

SQL_KEYWORDS = {"SELECT", "FROM", "WHERE", "JOIN"}


def parse_powercenter_xml(file_content: bytes) -> PipelineGraph:
    parser = etree.XMLParser(recover=True, resolve_entities=False)
    root = etree.fromstring(file_content, parser=parser)

    # Locate first FOLDER (traverse through REPOSITORY if present)
    folder = root.find(".//FOLDER")
    if folder is None:
        return PipelineGraph(
            pipeline_name="Unknown",
            source_type=SourceType.POWERCENTER,
            source_system="Unknown",
        )

    # Build lookup dicts
    sources_by_name = {s.get("NAME", ""): s for s in folder.findall("SOURCE")}
    transformations_by_name = {t.get("NAME", ""): t for t in folder.findall("TRANSFORMATION")}

    # Find all MAPPINGs
    mappings = folder.findall("MAPPING")
    total_mappings_in_file = len(mappings) if mappings else 1
    mapping = mappings[0] if mappings else None

    if mapping is None:
        return PipelineGraph(
            pipeline_name="Unknown",
            source_type=SourceType.POWERCENTER,
            source_system="Unknown",
            total_mappings_in_file=total_mappings_in_file,
        )

    pipeline_name = mapping.get("NAME", "Unknown")
    nodes: list[TransformationNode] = []
    source_system = "Unknown"

    for instance in mapping.findall("INSTANCE"):
        inst_name = instance.get("NAME", "")
        inst_type = instance.get("TYPE", "")
        transformation_name = instance.get("TRANSFORMATION_NAME", inst_name)
        transformation_type = instance.get("TRANSFORMATION_TYPE", "")

        fields: list[str] = []
        expressions: list[str] = []
        is_reusable = False

        if inst_type == "SOURCE":
            node_type = "Source"
            src_elem = sources_by_name.get(transformation_name)
            if src_elem is not None:
                db_type = src_elem.get("DATABASETYPE", "Unknown")
                if source_system == "Unknown" and db_type:
                    source_system = db_type
                fields = [f.get("NAME", "") for f in src_elem.findall("SOURCEFIELD") if f.get("NAME")]

        elif inst_type == "TARGET":
            node_type = "Target"
            # Collect target fields for field count
            tgt_elem = folder.find(f"TARGET[@NAME='{transformation_name}']")
            if tgt_elem is not None:
                fields = [f.get("NAME", "") for f in tgt_elem.findall("TARGETFIELD") if f.get("NAME")]

        else:
            node_type = transformation_type or "Transformation"
            xform = transformations_by_name.get(transformation_name)
            if xform is not None:
                is_reusable = xform.get("REUSABLE", "NO") == "YES"
                for tf in xform.findall("TRANSFORMFIELD"):
                    fname = tf.get("NAME", "")
                    if fname:
                        fields.append(fname)
                    expr = tf.get("EXPRESSION", "")
                    if expr:
                        expressions.append(expr)
                # Also pull TABLEATTRIBUTE values (e.g. Sql Query) into expressions
                for ta in xform.findall("TABLEATTRIBUTE"):
                    val = ta.get("VALUE", "")
                    if val and any(kw in val.upper() for kw in SQL_KEYWORDS):
                        expressions.append(val)

        nodes.append(
            TransformationNode(
                id=inst_name,
                name=inst_name,
                type=node_type,
                fields=fields,
                expressions=expressions,
                is_reusable=is_reusable,
            )
        )

    edges: list[Edge] = []
    for conn in mapping.findall("CONNECTOR"):
        edges.append(
            Edge(
                from_node=conn.get("FROMINSTANCE", ""),
                to_node=conn.get("TOINSTANCE", ""),
                from_field=conn.get("FROMFIELD", ""),
                to_field=conn.get("TOFIELD", ""),
            )
        )

    return PipelineGraph(
        pipeline_name=pipeline_name,
        source_type=SourceType.POWERCENTER,
        source_system=source_system,
        nodes=nodes,
        edges=edges,
        total_mappings_in_file=total_mappings_in_file,
    )
