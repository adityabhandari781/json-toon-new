"""
Comparison tool to visualize JSON → TOON transformation
"""

import json
from typing import Dict, Any
from pathlib import Path
from loguru import logger


class DataComparator:
    """Compare original JSON with generated TOON schema."""

    @staticmethod
    def compare_and_display(
        json_data: Any,
        toon_schema: str,
        show_diff: bool = True
    ) -> Dict[str, Any]:
        """
        Compare JSON data with TOON schema and show the transformation.

        Args:
            json_data: Original JSON data (dict or list)
            toon_schema: Generated TOON schema string
            show_diff: Whether to print the comparison

        Returns:
            Comparison statistics
        """
        # Convert to JSON string for size comparison
        json_str = json.dumps(json_data, indent=2)

        # Calculate statistics
        stats = {
            "original_json": {
                "size_bytes": len(json_str),
                "size_kb": round(len(json_str) / 1024, 2),
                "lines": len(json_str.split('\n')),
                "structure": DataComparator._analyze_structure(json_data)
            },
            "toon_schema": {
                "size_bytes": len(toon_schema),
                "size_kb": round(len(toon_schema) / 1024, 2),
                "lines": len(toon_schema.split('\n')),
                "types_defined": toon_schema.count('type ')
            },
            "compression": {
                "size_reduction_bytes": len(json_str) - len(toon_schema),
                "size_reduction_percent": round((1 - len(toon_schema) / len(json_str)) * 100, 2),
                "line_reduction_percent": round((1 - len(toon_schema.split('\n')) / len(json_str.split('\n'))) * 100, 2)
            }
        }

        if show_diff:
            DataComparator._print_comparison(json_data, toon_schema, stats)

        return stats

    @staticmethod
    def _analyze_structure(data: Any, depth: int = 0, max_depth: int = 10) -> Dict[str, Any]:
        """Analyze JSON structure recursively."""
        if depth > max_depth:
            return {"type": "max_depth_exceeded"}

        if isinstance(data, dict):
            return {
                "type": "object",
                "field_count": len(data),
                "fields": {
                    key: DataComparator._analyze_structure(value, depth + 1, max_depth)
                    for key, value in list(data.items())[:5]  # Show first 5 fields
                }
            }
        elif isinstance(data, list):
            return {
                "type": "array",
                "length": len(data),
                "element_type": DataComparator._analyze_structure(data[0], depth + 1, max_depth) if data else "empty"
            }
        else:
            return {
                "type": type(data).__name__,
                "sample": str(data)[:50]
            }

    @staticmethod
    def _print_comparison(json_data: Any, toon_schema: str, stats: Dict[str, Any]):
        """Print side-by-side comparison."""
        print("\n" + "="*80)
        print("📊 JSON → TOON TRANSFORMATION COMPARISON")
        print("="*80)

        # Size comparison
        print("\n📏 SIZE COMPARISON:")
        print(f"{'Metric':<30} {'Original JSON':<20} {'TOON Schema':<20}")
        print("-" * 70)
        print(f"{'Size (bytes)':<30} {stats['original_json']['size_bytes']:<20} {stats['toon_schema']['size_bytes']:<20}")
        print(f"{'Size (KB)':<30} {stats['original_json']['size_kb']:<20} {stats['toon_schema']['size_kb']:<20}")
        print(f"{'Lines':<30} {stats['original_json']['lines']:<20} {stats['toon_schema']['lines']:<20}")

        # Compression stats
        print(f"\n💾 COMPRESSION STATS:")
        print(f"  • Size Reduction: {stats['compression']['size_reduction_bytes']} bytes ({stats['compression']['size_reduction_percent']}%)")
        print(f"  • Line Reduction: {stats['compression']['line_reduction_percent']}%")
        print(f"  • Token Efficiency: ~{stats['compression']['size_reduction_percent']}% fewer tokens")

        # Structure comparison
        print(f"\n🏗️  STRUCTURE:")
        print(f"  JSON Structure:")
        DataComparator._print_structure(stats['original_json']['structure'], indent=4)

        print(f"\n  TOON Types: {stats['toon_schema']['types_defined']} type definitions")

        # Show samples side-by-side
        print(f"\n📄 SAMPLE DATA:")
        print("─" * 80)

        json_sample = json.dumps(json_data, indent=2)[:500]
        toon_sample = toon_schema[:500]

        print("ORIGINAL JSON (first 500 chars):")
        print("-" * 40)
        print(json_sample)
        if len(json.dumps(json_data, indent=2)) > 500:
            print("... (truncated)")

        print("\nTOON SCHEMA (first 500 chars):")
        print("-" * 40)
        print(toon_sample)
        if len(toon_schema) > 500:
            print("... (truncated)")

        print("\n" + "="*80)

    @staticmethod
    def _print_structure(structure: Dict[str, Any], indent: int = 0):
        """Pretty print structure analysis."""
        prefix = " " * indent

        if structure["type"] == "object":
            print(f"{prefix}Object ({structure['field_count']} fields)")
            for field, field_structure in structure.get("fields", {}).items():
                print(f"{prefix}  • {field}:", end=" ")
                DataComparator._print_structure_inline(field_structure)
        elif structure["type"] == "array":
            print(f"{prefix}Array (length: {structure['length']})")
            if structure.get("element_type"):
                print(f"{prefix}  Elements:", end=" ")
                DataComparator._print_structure_inline(structure["element_type"])
        else:
            print(f"{prefix}{structure['type']}")

    @staticmethod
    def _print_structure_inline(structure: Dict[str, Any]):
        """Print structure inline."""
        if structure["type"] == "object":
            print(f"Object ({structure['field_count']} fields)")
        elif structure["type"] == "array":
            print(f"Array[{structure['length']}]")
        else:
            print(f"{structure['type']}")

    @staticmethod
    def save_comparison_report(
        json_file: str,
        toon_file: str,
        output_file: str = "comparison_report.txt"
    ):
        """Save comparison report to file."""
        # Load files
        with open(json_file, 'r', encoding='utf-8') as f:
            json_data = json.load(f)

        with open(toon_file, 'r', encoding='utf-8') as f:
            toon_schema = f.read()

        # Generate comparison
        stats = DataComparator.compare_and_display(json_data, toon_schema, show_diff=False)

        # Save report
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write("="*80 + "\n")
            f.write("JSON → TOON TRANSFORMATION REPORT\n")
            f.write("="*80 + "\n\n")

            f.write(f"Input JSON: {json_file}\n")
            f.write(f"Output TOON: {toon_file}\n\n")

            f.write("STATISTICS:\n")
            f.write(json.dumps(stats, indent=2))
            f.write("\n\n")

            f.write("="*80 + "\n")
            f.write("ORIGINAL JSON:\n")
            f.write("="*80 + "\n")
            f.write(json.dumps(json_data, indent=2))
            f.write("\n\n")

            f.write("="*80 + "\n")
            f.write("TOON SCHEMA:\n")
            f.write("="*80 + "\n")
            f.write(toon_schema)
            f.write("\n")

        logger.success(f"Comparison report saved to: {output_file}")
