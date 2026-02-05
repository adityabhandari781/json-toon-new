import pytest
import json
import tempfile
from pathlib import Path
from main import TOONSystem


class TestE2EIntegration:
    """End-to-end integration tests."""

    @pytest.fixture
    def sample_json_file(self):
        """Create a temporary JSON file for testing."""
        data = {
            "users": [
                {"id": 1, "name": "Alice", "email": "alice@example.com", "age": 30},
                {"id": 2, "name": "Bob", "email": "bob@example.com", "age": 25},
                {"id": 3, "name": "Charlie", "email": "charlie@example.com", "age": 35}
            ]
        }

        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            json.dump(data, f)
            return f.name

    def test_full_pipeline(self, sample_json_file):
        """Test full pipeline: JSON → TOON → SQL."""
        system = TOONSystem()

        try:
            # Don't initialize database for unit tests
            result = system.infer_from_json_file(
                sample_json_file,
                generate_sql=True,
                save_to_db=False
            )

            # Check TOON schema generated
            assert result["toon_schema"] is not None
            assert "type" in result["toon_schema"]

            # Check SQL generated
            assert result["sql_ddl"] is not None
            assert "CREATE TABLE" in result["sql_ddl"]

            # Check metadata
            assert result["document_count"] > 0
            assert result["type_count"] > 0
            assert result["inference_time_ms"] > 0

        finally:
            # Clean up
            Path(sample_json_file).unlink()

    def test_evolution_tracking(self):
        """Test schema evolution tracking."""
        system = TOONSystem()

        old_schema = """type User {
  id: Int
  name: String
}"""

        new_schema = """type User {
  id: Int
  name: String
  email: String?
  age: Int
}"""

        result = system.track_evolution(
            old_schema,
            new_schema,
            generate_migration=True
        )

        # Check changes detected
        assert result["total_changes"] > 0
        assert "migration_script" in result

        # Check migration script format
        assert "ALTER TABLE" in result["migration_script"]

    def test_query_response_time(self):
        """Test <100ms query response time target."""
        import time

        system = TOONSystem()

        # Simple operation
        start = time.time()

        old_schema = "type User { id: Int }"
        new_schema = "type User { id: Int name: String }"

        system.track_evolution(old_schema, new_schema, generate_migration=False)

        elapsed_ms = (time.time() - start) * 1000

        # Schema diff should be fast
        assert elapsed_ms < 100, f"Query took {elapsed_ms}ms, expected <100ms"
