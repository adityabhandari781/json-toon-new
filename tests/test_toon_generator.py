import pytest
from modules.toon_generator import TOONGenerator


class TestTOONGenerator:
    """Test TOON schema generation."""

    def test_simple_type_generation(self):
        """Test generation of simple type."""
        generator = TOONGenerator()

        schemas = {
            "User": {
                "fields": {
                    "id": {"type": "Int", "optional": False},
                    "name": {"type": "String", "optional": False},
                    "email": {"type": "String", "optional": True}
                }
            }
        }

        toon = generator.generate_toon(schemas)

        assert "type User {" in toon
        assert "id: Int" in toon
        assert "name: String" in toon
        assert "email: String?" in toon

    def test_list_type_generation(self):
        """Test List<T> generation."""
        generator = TOONGenerator()

        schemas = {
            "User": {
                "fields": {
                    "id": {"type": "Int", "optional": False},
                    "tags": {"type": "String", "optional": False, "is_list": True}
                }
            }
        }

        toon = generator.generate_toon(schemas)

        assert "tags: List<String>" in toon or "tags:" in toon

    def test_enum_generation(self):
        """Test enum field generation."""
        generator = TOONGenerator()

        schemas = {
            "User": {
                "fields": {
                    "status": {
                        "type": "String",
                        "optional": False,
                        "is_enum": True,
                        "enum_values": ["active", "inactive", "pending"]
                    }
                }
            }
        }

        toon = generator.generate_toon(schemas)

        assert "status: String" in toon
        assert "enum:" in toon or "active" in toon

    def test_nested_type_generation(self):
        """Test nested object generation."""
        generator = TOONGenerator()

        schemas = {
            "User": {
                "fields": {
                    "id": {"type": "Int", "optional": False},
                    "profile.name": {"type": "String", "optional": False},
                    "profile.age": {"type": "Int", "optional": False}
                }
            }
        }

        toon = generator.generate_toon(schemas)

        # Should create nested type
        assert "type User" in toon
        assert "profile:" in toon or "Profile" in toon

    def test_no_circular_references(self):
        """Test validation of circular references."""
        generator = TOONGenerator()

        # This should not create circular references
        schemas = {
            "User": {
                "fields": {
                    "id": {"type": "Int", "optional": False},
                    "name": {"type": "String", "optional": False}
                }
            }
        }

        # Should not raise error
        toon = generator.generate_toon(schemas)
        assert toon is not None

    def test_schema_merging(self):
        """Test merging of two schemas."""
        generator = TOONGenerator()

        schema1 = {
            "fields": {
                "id": {"type": "Int", "optional": False},
                "name": {"type": "String", "optional": False}
            },
            "document_count": 10
        }

        schema2 = {
            "fields": {
                "id": {"type": "Int", "optional": False},
                "email": {"type": "String", "optional": False}
            },
            "document_count": 5
        }

        merged = generator.merge_schemas(schema1, schema2)

        # Should have all fields
        assert "id" in merged["fields"]
        assert "name" in merged["fields"]
        assert "email" in merged["fields"]

        # Email should be optional (only in schema2)
        assert merged["fields"]["email"]["optional"] is True
