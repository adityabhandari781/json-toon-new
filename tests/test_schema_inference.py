import pytest
from modules.schema_inference import SchemaInferenceEngine, TypeInference


class TestTypeInference:
    """Test type inference accuracy."""

    def test_int_inference(self):
        """Test integer type inference."""
        inferrer = TypeInference()
        result = inferrer.infer_type([1, 2, 3, 4, 5])

        assert result["type"] == "Int"
        assert result["confidence"] >= 0.9
        assert result["nullable"] is False

    def test_float_inference(self):
        """Test float type inference."""
        inferrer = TypeInference()
        result = inferrer.infer_type([1.5, 2.7, 3.9, 4.2])

        assert result["type"] == "Float"
        assert result["confidence"] >= 0.9

    def test_string_inference(self):
        """Test string type inference."""
        inferrer = TypeInference()
        result = inferrer.infer_type(["hello", "world", "test"])

        assert result["type"] == "String"
        assert result["confidence"] >= 0.9

    def test_bool_inference(self):
        """Test boolean type inference."""
        inferrer = TypeInference()
        result = inferrer.infer_type([True, False, True, True])

        assert result["type"] == "Bool"
        assert result["confidence"] >= 0.9

    def test_datetime_inference(self):
        """Test datetime type inference."""
        inferrer = TypeInference()
        result = inferrer.infer_type([
            "2024-01-01T10:00:00",
            "2024-01-02T10:00:00",
            "2024-01-03T10:00:00"
        ])

        assert result["type"] == "DateTime"
        assert result["confidence"] >= 0.9

    def test_nullable_field(self):
        """Test nullable field detection."""
        inferrer = TypeInference()
        result = inferrer.infer_type([1, 2, None, 4, 5])

        assert result["type"] == "Int"
        assert result["nullable"] is True

    def test_enum_detection(self):
        """Test enum detection."""
        inferrer = TypeInference()
        result = inferrer.infer_type(["red", "green", "blue", "red", "green"])

        assert result["type"] == "String"
        assert result["is_enum"] is True
        assert set(result["enum_values"]) == {"red", "green", "blue"}

    def test_union_type_detection(self):
        """Test union type detection."""
        inferrer = TypeInference()
        result = inferrer.infer_type([1, "hello", 2, "world", 3])

        assert result["is_union"] is True
        assert "Int" in result["union_types"]
        assert "String" in result["union_types"]

    def test_confidence_threshold(self):
        """Test 90% confidence threshold."""
        inferrer = TypeInference()

        # 90% integers, 10% strings
        values = [1, 2, 3, 4, 5, 6, 7, 8, 9, "x"]
        result = inferrer.infer_type(values)

        assert result["confidence"] == 0.9
        assert result["type"] == "Int"


class TestSchemaInference:
    """Test schema inference engine."""

    def test_single_type_inference(self):
        """Test inference for single document type."""
        engine = SchemaInferenceEngine()
        documents = [
            {"id": 1, "name": "Alice", "age": 30},
            {"id": 2, "name": "Bob", "age": 25},
            {"id": 3, "name": "Charlie", "age": 35}
        ]

        schemas = engine.infer_schemas(documents)

        assert len(schemas) > 0
        assert "id" in str(schemas)
        assert "name" in str(schemas)
        assert "age" in str(schemas)

    def test_optional_field_detection(self):
        """Test optional field detection (<80% presence)."""
        engine = SchemaInferenceEngine()
        documents = [
            {"id": 1, "name": "Alice", "email": "alice@example.com"},
            {"id": 2, "name": "Bob"},
            {"id": 3, "name": "Charlie"},
            {"id": 4, "name": "Dave"},
            {"id": 5, "name": "Eve"}
        ]

        schemas = engine.infer_schemas(documents)

        # Email appears in 20% of documents, should be optional
        for schema in schemas.values():
            if "email" in schema["fields"]:
                assert schema["fields"]["email"]["optional"] is True

    def test_nested_object_inference(self):
        """Test nested object field inference."""
        engine = SchemaInferenceEngine()
        documents = [
            {
                "id": 1,
                "user": {
                    "name": "Alice",
                    "age": 30
                }
            },
            {
                "id": 2,
                "user": {
                    "name": "Bob",
                    "age": 25
                }
            }
        ]

        schemas = engine.infer_schemas(documents)

        # Should detect nested fields
        field_paths = []
        for schema in schemas.values():
            field_paths.extend(schema["fields"].keys())

        assert any("user" in path for path in field_paths)

    def test_performance_target(self):
        """Test <5s inference for 10,000 documents."""
        import time

        engine = SchemaInferenceEngine()

        # Generate 10,000 documents
        documents = [
            {
                "id": i,
                "name": f"User{i}",
                "email": f"user{i}@example.com",
                "age": 20 + (i % 50)
            }
            for i in range(10000)
        ]

        start = time.time()
        schemas = engine.infer_schemas(documents)
        elapsed = time.time() - start

        assert elapsed < 5.0, f"Inference took {elapsed}s, expected <5s"
        assert len(schemas) > 0

    def test_accuracy_target(self):
        """Test >90% type inference accuracy."""
        engine = SchemaInferenceEngine()

        # Create documents with known types
        documents = [
            {
                "int_field": i,
                "float_field": i * 1.5,
                "string_field": f"value{i}",
                "bool_field": i % 2 == 0
            }
            for i in range(100)
        ]

        schemas = engine.infer_schemas(documents)

        # Check accuracy
        correct_types = 0
        total_fields = 0

        for schema in schemas.values():
            fields = schema["fields"]
            total_fields += len(fields)

            if "int_field" in fields and fields["int_field"]["type"] == "Int":
                correct_types += 1
            if "float_field" in fields and fields["float_field"]["type"] == "Float":
                correct_types += 1
            if "string_field" in fields and fields["string_field"]["type"] == "String":
                correct_types += 1
            if "bool_field" in fields and fields["bool_field"]["type"] == "Bool":
                correct_types += 1

        accuracy = correct_types / total_fields if total_fields > 0 else 0
        assert accuracy >= 0.9, f"Accuracy {accuracy:.2%}, expected >90%"
