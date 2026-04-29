import os

from models.intermediate_model import PipelineGraph
from parsers.json_parser import parse_iics_json
from parsers.xml_parser import parse_powercenter_xml


def detect_and_parse(filename: str, file_content: bytes) -> PipelineGraph:
    """
    Detects whether the input is PowerCenter XML or IICS JSON and routes accordingly.

    Detection logic:
      1. filename ends with .json (case-insensitive) → IICS JSON path
      2. filename ends with .xml (case-insensitive) → PowerCenter XML path
      3. No recognised extension: sniff content bytes
         - Starts with b'<?xml' or b'<POWERMART' → XML path
         - Starts with b'{' → JSON path
         - Otherwise raise ValueError
    """
    ext = os.path.splitext(filename)[1].lower()

    if ext == ".json":
        return parse_iics_json(file_content.decode("utf-8", errors="replace"))

    if ext == ".xml":
        return parse_powercenter_xml(file_content)

    # No recognised extension — sniff content
    stripped = file_content.lstrip()
    if stripped.startswith(b"<?xml") or stripped.startswith(b"<POWERMART"):
        return parse_powercenter_xml(file_content)

    if stripped.startswith(b"{"):
        return parse_iics_json(file_content.decode("utf-8", errors="replace"))

    raise ValueError(
        f"Cannot determine file type for '{filename}'. "
        "Expected a PowerCenter XML export (.xml) or an IICS pipeline JSON (.json)."
    )
