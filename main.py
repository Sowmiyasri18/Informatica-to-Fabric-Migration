import argparse
import json
import sys
from pathlib import Path

# Ensure stdout handles Unicode on Windows terminals
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from analysis.assessment_engine import assess
from parsers.parser_factory import detect_and_parse


def main() -> None:
    parser = argparse.ArgumentParser(description="Informatica → Fabric Migration Assessor")
    parser.add_argument("--input", required=True, help="Path to PowerCenter XML or IICS JSON file")
    args = parser.parse_args()

    input_path = Path(args.input)
    if not input_path.exists():
        print(f"Error: file not found: {input_path}", file=sys.stderr)
        sys.exit(1)

    content = input_path.read_bytes()
    graph = detect_and_parse(input_path.name, content)
    report = assess(graph)

    high = sum(1 for f in report.risk_flags if f.severity == "High")
    med = sum(1 for f in report.risk_flags if f.severity == "Medium")
    low = sum(1 for f in report.risk_flags if f.severity == "Low")

    print("=" * 44)
    print("  Informatica -> Fabric Migration Assessor")
    print("=" * 44)
    print(f"  Pipeline     : {report.pipeline_name}")
    print(f"  Source Type  : {report.source_type.value}")
    print(f"  Complexity   : {report.complexity_score}")
    print(f"  Transforms   : {report.total_transformations}")
    print(f"  Risk Flags   : {len(report.risk_flags)} ({high} High, {med} Medium, {low} Low)")
    print(f"  Readiness    : {report.migration_readiness}")
    print(f"  Fabric Target: {report.recommended_fabric_target}")
    print("=" * 44)

    safe_name = report.pipeline_name.replace(" ", "_")
    out_file = Path(f"assessment_{safe_name}.json")
    out_file.write_text(json.dumps(report.model_dump(), indent=2), encoding="utf-8")
    print(f"\n  Report saved: {out_file}")


if __name__ == "__main__":
    main()
