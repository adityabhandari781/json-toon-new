"""
TOON Schema Inference & SQL Integration System
Main entry point for programmatic usage
"""

from typing import Dict, List, Any, Optional
import time
from loguru import logger
from modules.json_collector import JSONCollector
from modules.schema_inference import SchemaInferenceEngine
from modules.toon_generator import TOONGenerator
from modules.sql_mapper import SQLMapper
from modules.evolution_tracker import EvolutionTracker
from modules.storage import DualStorage


class TOONSystem:
    """Main TOON system orchestrator."""

    def __init__(self):
        self.collector = JSONCollector()
        self.inference_engine = SchemaInferenceEngine()
        self.toon_generator = TOONGenerator()
        self.sql_mapper = SQLMapper()
        self.evolution_tracker = EvolutionTracker()
        self.storage = DualStorage()

    def initialize(self):
        """Initialize system components."""
        self.storage.initialize()
        logger.info("TOON System initialized")

    def close(self):
        """Close system components."""
        self.storage.close()
        logger.info("TOON System closed")

    def infer_from_json_file(
        self,
        file_path: str,
        generate_sql: bool = False,
        save_to_db: bool = False
    ) -> Dict[str, Any]:
        """
        Infer TOON schema from JSON file.

        Args:
            file_path: Path to JSON file
            generate_sql: Generate SQL DDL
            save_to_db: Save to database

        Returns:
            Dict with toon_schema, sql_ddl (if requested), and metadata
        """
        start_time = time.time()

        # Collect documents
        documents = self.collector.load_from_file(file_path)

        # Infer schemas
        schemas = self.inference_engine.infer_schemas(documents)

        # Generate TOON
        toon_schema = self.toon_generator.generate_toon(schemas)

        result = {
            "toon_schema": toon_schema,
            "document_count": len(documents),
            "type_count": len(schemas),
            "inference_time_ms": (time.time() - start_time) * 1000
        }

        # Generate SQL if requested
        if generate_sql:
            sql_ddl = self.sql_mapper.generate_sql(toon_schema)
            result["sql_ddl"] = sql_ddl

        # Save to database if requested
        if save_to_db:
            import hashlib
            version_id = f"v{int(time.time())}"
            schema_hash = hashlib.sha256(toon_schema.encode()).hexdigest()

            schema_id = self.storage.save_schema_metadata(
                version_id=version_id,
                schema_hash=schema_hash,
                toon_schema=toon_schema
            )
            result["version_id"] = version_id
            result["schema_id"] = schema_id

        return result

    def infer_from_api(
        self,
        url: str,
        headers: Optional[Dict[str, str]] = None,
        generate_sql: bool = False
    ) -> Dict[str, Any]:
        """Infer TOON schema from API endpoint."""
        start_time = time.time()

        # Fetch from API
        documents = self.collector.fetch_from_api(url, headers=headers)

        # Infer schemas
        schemas = self.inference_engine.infer_schemas(documents)

        # Generate TOON
        toon_schema = self.toon_generator.generate_toon(schemas)

        result = {
            "toon_schema": toon_schema,
            "document_count": len(documents),
            "type_count": len(schemas),
            "inference_time_ms": (time.time() - start_time) * 1000
        }

        if generate_sql:
            sql_ddl = self.sql_mapper.generate_sql(toon_schema)
            result["sql_ddl"] = sql_ddl

        return result

    def track_evolution(
        self,
        old_schema: str,
        new_schema: str,
        generate_migration: bool = True
    ) -> Dict[str, Any]:
        """Track evolution between two schemas."""
        # Create versions
        old_version = self.evolution_tracker.create_version(old_schema)
        new_version = self.evolution_tracker.create_version(
            new_schema,
            old_version.version_id
        )

        # Calculate changes
        changes = self.evolution_tracker.calculate_diff(old_schema, new_schema)

        result = {
            "old_version_id": old_version.version_id,
            "new_version_id": new_version.version_id,
            "total_changes": len(changes),
            "breaking_changes": sum(c.is_breaking for c in changes),
            "changes": [
                {
                    "type": c.change_type.value,
                    "path": c.path,
                    "is_breaking": c.is_breaking,
                    "old_value": str(c.old_value) if c.old_value else None,
                    "new_value": str(c.new_value) if c.new_value else None,
                }
                for c in changes
            ]
        }

        if generate_migration:
            migration_script = self.evolution_tracker.generate_migration_script(
                old_version.version_id,
                new_version.version_id
            )
            result["migration_script"] = migration_script

        return result


# Example usage
def example_usage():
    """Example usage of the TOON system."""
    system = TOONSystem()

    try:
        system.initialize()

        # Example 1: Infer from JSON file
        result = system.infer_from_json_file(
            "data/sample.json",
            generate_sql=True,
            save_to_db=False
        )

        print("TOON Schema:")
        print(result["toon_schema"])
        print("\nSQL DDL:")
        print(result["sql_ddl"])

        # Example 2: Track evolution
        old_schema = "type User { id: Int name: String }"
        new_schema = "type User { id: Int name: String email: String? }"

        evolution = system.track_evolution(old_schema, new_schema)
        print(f"\nChanges: {evolution['total_changes']}")
        print(f"Breaking: {evolution['breaking_changes']}")

    finally:
        system.close()


if __name__ == "__main__":
    example_usage()
