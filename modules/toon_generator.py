from typing import Dict, List, Any, Set, Optional
from dataclasses import dataclass, field
from loguru import logger


@dataclass
class TOONField:
    """Represents a field in TOON schema."""
    name: str
    type_name: str
    optional: bool = False
    is_list: bool = False
    is_enum: bool = False
    enum_values: Optional[List[str]] = None


@dataclass
class TOONType:
    """Represents a TOON type definition."""
    name: str
    fields: List[TOONField] = field(default_factory=list)
    is_nested: bool = False
    parent_type: Optional[str] = None


class TOONGenerator:
    """Generates TOON schema from inferred type information."""

    def __init__(self):
        self.types: Dict[str, TOONType] = {}
        self.type_counter = 0

    def generate_toon(self, schemas: Dict[str, Any]) -> str:
        """Generate TOON schema from inferred schemas."""
        logger.info(f"Generating TOON schema from {len(schemas)} inferred schemas")

        self.types = {}
        self.type_counter = 0

        # Process each schema cluster
        for type_name, schema_info in schemas.items():
            self._process_schema(type_name, schema_info)

        # Validate no circular references
        self._validate_no_cycles()

        # Generate TOON output
        toon_output = self._generate_toon_syntax()

        logger.success(f"Generated TOON schema with {len(self.types)} types")
        return toon_output

    def _process_schema(self, type_name: str, schema_info: Dict[str, Any]) -> TOONType:
        """Process a schema and create TOON type."""
        if type_name in self.types:
            return self.types[type_name]

        toon_type = TOONType(name=type_name)
        self.types[type_name] = toon_type

        fields_info = schema_info.get("fields", {})

        for field_path, field_info in fields_info.items():
            # Handle nested fields (dot notation)
            if '.' in field_path:
                self._handle_nested_field(field_path, field_info, toon_type)
            else:
                # Simple field
                toon_field = self._create_toon_field(field_path, field_info)
                toon_type.fields.append(toon_field)

        return toon_type

    def _handle_nested_field(self, field_path: str, field_info: Dict[str, Any], parent_type: TOONType):
        """Handle nested object fields."""
        parts = field_path.split('.')
        root_field = parts[0]
        remaining_path = '.'.join(parts[1:])

        # Check if nested type already exists
        nested_type_name = f"{parent_type.name}_{root_field.capitalize()}"

        if nested_type_name not in self.types:
            # Create new nested type
            nested_type = TOONType(
                name=nested_type_name,
                is_nested=True,
                parent_type=parent_type.name
            )
            self.types[nested_type_name] = nested_type

            # Add field to parent pointing to nested type
            nested_field = TOONField(
                name=root_field,
                type_name=nested_type_name,
                optional=field_info.get("optional", False)
            )
            if nested_field not in parent_type.fields:
                parent_type.fields.append(nested_field)

        # Add the nested field to the nested type
        nested_type = self.types[nested_type_name]
        nested_field = self._create_toon_field(parts[-1], field_info)
        if nested_field not in nested_type.fields:
            nested_type.fields.append(nested_field)

    def _create_toon_field(self, field_name: str, field_info: Dict[str, Any]) -> TOONField:
        """Create a TOON field from field info."""
        base_type = field_info.get("type", "String")
        is_optional = field_info.get("optional", False)
        is_enum = field_info.get("is_enum", False)
        enum_values = field_info.get("enum_values")

        # Map Python types to TOON types
        type_mapping = {
            "Int": "Int",
            "Float": "Float",
            "String": "String",
            "Bool": "Bool",
            "DateTime": "String",  # Represent as String in TOON
            "Email": "String",
            "URL": "String",
            "Object": "Object",
        }

        toon_type = type_mapping.get(base_type, "String")

        # Handle List types
        is_list = base_type == "List"

        return TOONField(
            name=field_name,
            type_name=toon_type,
            optional=is_optional,
            is_list=is_list,
            is_enum=is_enum,
            enum_values=enum_values
        )

    def _validate_no_cycles(self):
        """Validate that there are no circular type references."""
        def has_cycle(type_name: str, visited: Set[str], rec_stack: Set[str]) -> bool:
            visited.add(type_name)
            rec_stack.add(type_name)

            toon_type = self.types.get(type_name)
            if not toon_type:
                return False

            for field in toon_type.fields:
                if field.type_name in self.types:
                    if field.type_name not in visited:
                        if has_cycle(field.type_name, visited, rec_stack):
                            return True
                    elif field.type_name in rec_stack:
                        return True

            rec_stack.remove(type_name)
            return False

        visited = set()
        for type_name in self.types:
            if type_name not in visited:
                rec_stack = set()
                if has_cycle(type_name, visited, rec_stack):
                    logger.error(f"Circular reference detected involving type: {type_name}")
                    raise ValueError(f"Circular reference detected involving type: {type_name}")

        logger.debug("No circular references detected")

    def _generate_toon_syntax(self) -> str:
        """Generate TOON syntax from types."""
        lines = []

        # Sort types: non-nested first, then nested
        sorted_types = sorted(
            self.types.values(),
            key=lambda t: (t.is_nested, t.name)
        )

        for toon_type in sorted_types:
            lines.append(f"type {toon_type.name} {{")

            for field in toon_type.fields:
                field_line = self._format_field(field)
                lines.append(f"  {field_line}")

            lines.append("}")
            lines.append("")  # Empty line between types

        return '\n'.join(lines)

    def _format_field(self, field: TOONField) -> str:
        """Format a TOON field."""
        type_str = field.type_name

        # Handle List<T>
        if field.is_list:
            type_str = f"List<{field.type_name}>"

        # Handle optional (?)
        if field.optional:
            type_str += "?"

        # Add enum comment if applicable
        enum_comment = ""
        if field.is_enum and field.enum_values:
            enum_vals = ', '.join(str(v) for v in field.enum_values[:5])
            if len(field.enum_values) > 5:
                enum_vals += ", ..."
            enum_comment = f"  // enum: [{enum_vals}]"

        return f"{field.name}: {type_str}{enum_comment}"

    def merge_schemas(self, schema1: Dict[str, Any], schema2: Dict[str, Any]) -> Dict[str, Any]:
        """Merge two schemas by combining their field sets."""
        logger.info("Merging two schemas")

        merged_fields = {}

        # Merge fields from both schemas
        fields1 = schema1.get("fields", {})
        fields2 = schema2.get("fields", {})

        all_fields = set(fields1.keys()) | set(fields2.keys())

        for field in all_fields:
            if field in fields1 and field in fields2:
                # Field exists in both - merge type info
                merged_fields[field] = self._merge_field_info(fields1[field], fields2[field])
            elif field in fields1:
                # Field only in schema1 - mark as optional
                merged_fields[field] = fields1[field].copy()
                merged_fields[field]["optional"] = True
            else:
                # Field only in schema2 - mark as optional
                merged_fields[field] = fields2[field].copy()
                merged_fields[field]["optional"] = True

        return {
            "fields": merged_fields,
            "document_count": schema1.get("document_count", 0) + schema2.get("document_count", 0),
        }

    def _merge_field_info(self, info1: Dict[str, Any], info2: Dict[str, Any]) -> Dict[str, Any]:
        """Merge type information for a field appearing in multiple schemas."""
        # If types match, keep the type
        if info1["type"] == info2["type"]:
            return {
                "type": info1["type"],
                "optional": info1.get("optional", False) or info2.get("optional", False),
                "confidence": min(info1.get("confidence", 1.0), info2.get("confidence", 1.0)),
                "is_enum": info1.get("is_enum", False) and info2.get("is_enum", False),
                "enum_values": info1.get("enum_values") if info1.get("is_enum") else None,
            }
        else:
            # Types differ - create union type
            return {
                "type": info1["type"],  # Use first type as primary
                "optional": True,
                "is_union": True,
                "union_types": [info1["type"], info2["type"]],
                "confidence": min(info1.get("confidence", 1.0), info2.get("confidence", 1.0)),
            }
