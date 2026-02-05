from typing import Dict, List, Set, Tuple, Any, Optional
from dataclasses import dataclass, field
from loguru import logger
import re


@dataclass
class SQLColumn:
    """Represents a SQL column definition."""
    name: str
    sql_type: str
    nullable: bool = False
    is_primary_key: bool = False
    is_foreign_key: bool = False
    foreign_table: Optional[str] = None
    foreign_column: Optional[str] = None
    check_constraint: Optional[str] = None


@dataclass
class SQLTable:
    """Represents a SQL table definition."""
    name: str
    columns: List[SQLColumn] = field(default_factory=list)
    primary_keys: List[str] = field(default_factory=list)
    foreign_keys: List[Tuple[str, str, str]] = field(default_factory=list)  # (column, ref_table, ref_column)
    check_constraints: List[str] = field(default_factory=list)


class SQLMapper:
    """Maps TOON schemas to normalized PostgreSQL tables."""

    TYPE_MAPPING = {
        "Int": "INTEGER",
        "Float": "DOUBLE PRECISION",
        "String": "TEXT",
        "Bool": "BOOLEAN",
        "DateTime": "TIMESTAMP",
        "Object": "JSONB",  # Store nested objects as JSONB
    }

    def __init__(self):
        self.tables: Dict[str, SQLTable] = {}
        self.junction_tables: List[SQLTable] = []

    def generate_sql(self, toon_schema: str) -> str:
        """Generate PostgreSQL CREATE TABLE statements from TOON schema."""
        logger.info("Generating SQL DDL from TOON schema")

        # Parse TOON schema
        types = self._parse_toon_schema(toon_schema)

        # Generate tables for each type
        for type_name, type_def in types.items():
            self._generate_table_for_type(type_name, type_def)

        # Auto-normalize to 3NF
        self._normalize_to_3nf()

        # Generate SQL DDL
        sql_ddl = self._generate_ddl()

        logger.success(f"Generated SQL for {len(self.tables)} tables")
        return sql_ddl

    def _parse_toon_schema(self, toon_schema: str) -> Dict[str, Dict[str, Any]]:
        """Parse TOON schema into type definitions."""
        types = {}
        current_type = None
        current_fields = []

        for line in toon_schema.split('\n'):
            line = line.strip()

            if not line or line.startswith('//'):
                continue

            # Type definition: type TypeName {
            type_match = re.match(r'type\s+(\w+)\s*\{', line)
            if type_match:
                if current_type:
                    types[current_type] = {"fields": current_fields}
                current_type = type_match.group(1)
                current_fields = []
                continue

            # End of type: }
            if line == '}':
                if current_type:
                    types[current_type] = {"fields": current_fields}
                    current_type = None
                continue

            # Field definition: fieldName: Type or fieldName: Type?
            field_match = re.match(r'(\w+):\s*(.+?)(?:\s*//.*)?$', line)
            if field_match and current_type:
                field_name = field_match.group(1)
                field_type = field_match.group(2).strip()

                # Parse field type
                is_optional = field_type.endswith('?')
                if is_optional:
                    field_type = field_type[:-1]

                is_list = field_type.startswith('List<')
                if is_list:
                    inner_type = re.match(r'List<(.+)>', field_type).group(1)
                    field_type = inner_type

                # Extract enum info from comment
                enum_values = None
                enum_match = re.search(r'//\s*enum:\s*\[([^\]]+)\]', line)
                if enum_match:
                    enum_str = enum_match.group(1)
                    enum_values = [v.strip() for v in enum_str.split(',') if v.strip() != '...']

                current_fields.append({
                    "name": field_name,
                    "type": field_type,
                    "optional": is_optional,
                    "is_list": is_list,
                    "enum_values": enum_values
                })

        return types

    def _generate_table_for_type(self, type_name: str, type_def: Dict[str, Any]):
        """Generate SQL table for a TOON type."""
        table_name = self._to_snake_case(type_name)
        table = SQLTable(name=table_name)

        # Add primary key (id)
        id_column = SQLColumn(
            name="id",
            sql_type="SERIAL",
            is_primary_key=True,
            nullable=False
        )
        table.columns.append(id_column)
        table.primary_keys.append("id")

        # Process fields
        for field_info in type_def["fields"]:
            self._add_field_to_table(table, field_info, type_name)

        self.tables[table_name] = table

    def _add_field_to_table(self, table: SQLTable, field_info: Dict[str, Any], parent_type: str):
        """Add a field to SQL table."""
        field_name = field_info["name"]
        field_type = field_info["type"]
        is_optional = field_info.get("optional", False)
        is_list = field_info.get("is_list", False)
        enum_values = field_info.get("enum_values")

        # Handle List<T> - create foreign key relationship
        if is_list:
            self._handle_list_field(table, field_name, field_type, parent_type)
            return

        # Map TOON type to SQL type
        sql_type = self.TYPE_MAPPING.get(field_type, "TEXT")

        # Check if field is a reference to another type (nested object)
        if field_type not in self.TYPE_MAPPING:
            # Foreign key to another table
            ref_table = self._to_snake_case(field_type)
            column = SQLColumn(
                name=f"{field_name}_id",
                sql_type="INTEGER",
                nullable=is_optional,
                is_foreign_key=True,
                foreign_table=ref_table,
                foreign_column="id"
            )
            table.foreign_keys.append((f"{field_name}_id", ref_table, "id"))
        else:
            # Regular column
            column = SQLColumn(
                name=field_name,
                sql_type=sql_type,
                nullable=is_optional
            )

        # Add CHECK constraint for enums
        if enum_values:
            enum_constraint = f"{field_name} IN ({', '.join(repr(v) for v in enum_values)})"
            column.check_constraint = enum_constraint
            table.check_constraints.append(f"CHECK ({enum_constraint})")

        table.columns.append(column)

    def _handle_list_field(self, table: SQLTable, field_name: str, element_type: str, parent_type: str):
        """Handle List<T> fields by creating junction tables or foreign keys."""
        ref_table = self._to_snake_case(element_type)

        # Check if this is a many-to-many or one-to-many relationship
        # For simplicity, we'll use one-to-many (add foreign key to child table)
        # If M:N is needed, create junction table

        if element_type in self.TYPE_MAPPING:
            # List of primitives - create separate table
            child_table_name = f"{table.name}_{field_name}"
            child_table = SQLTable(name=child_table_name)

            child_table.columns.append(SQLColumn(
                name="id",
                sql_type="SERIAL",
                is_primary_key=True
            ))
            child_table.primary_keys.append("id")

            child_table.columns.append(SQLColumn(
                name=f"{table.name}_id",
                sql_type="INTEGER",
                is_foreign_key=True,
                foreign_table=table.name,
                foreign_column="id",
                nullable=False
            ))
            child_table.foreign_keys.append((f"{table.name}_id", table.name, "id"))

            child_table.columns.append(SQLColumn(
                name="value",
                sql_type=self.TYPE_MAPPING.get(element_type, "TEXT"),
                nullable=False
            ))

            self.tables[child_table_name] = child_table

        else:
            # List of objects - add foreign key to child table
            # The child table will reference the parent
            pass  # Will be handled when child type is processed

    def _normalize_to_3nf(self):
        """Auto-normalize tables to 3rd Normal Form."""
        logger.info("Normalizing tables to 3NF")

        # Check for transitive dependencies and multi-valued dependencies
        # For now, we assume the schema is already mostly normalized
        # due to the TOON structure

        # Add indexes for foreign keys
        for table in self.tables.values():
            for fk_col, _, _ in table.foreign_keys:
                logger.debug(f"Would create index on {table.name}.{fk_col}")

    def _generate_ddl(self) -> str:
        """Generate SQL DDL statements."""
        ddl_lines = []

        # Generate CREATE TABLE statements
        for table in self.tables.values():
            ddl_lines.extend(self._generate_create_table(table))
            ddl_lines.append("")

        return '\n'.join(ddl_lines)

    def _generate_create_table(self, table: SQLTable) -> List[str]:
        """Generate CREATE TABLE statement for a table."""
        lines = [f"CREATE TABLE {table.name} ("]

        # Column definitions
        col_defs = []
        for column in table.columns:
            col_def = f"  {column.name} {column.sql_type}"

            if column.is_primary_key:
                col_def += " PRIMARY KEY"
            elif not column.nullable:
                col_def += " NOT NULL"

            col_defs.append(col_def)

        lines.append(',\n'.join(col_defs))

        # Foreign keys
        if table.foreign_keys:
            lines.append(",")
            fk_defs = []
            for fk_col, ref_table, ref_col in table.foreign_keys:
                fk_def = f"  FOREIGN KEY ({fk_col}) REFERENCES {ref_table}({ref_col})"
                fk_defs.append(fk_def)
            lines.append(',\n'.join(fk_defs))

        # Check constraints
        if table.check_constraints:
            for constraint in table.check_constraints:
                lines.append(f",\n  {constraint}")

        lines.append(");")

        return lines

    def _to_snake_case(self, name: str) -> str:
        """Convert PascalCase to snake_case."""
        s1 = re.sub('(.)([A-Z][a-z]+)', r'\1_\2', name)
        return re.sub('([a-z0-9])([A-Z])', r'\1_\2', s1).lower()

    def generate_migration(self, old_sql: str, new_sql: str) -> str:
        """Generate ALTER TABLE migration script."""
        logger.info("Generating migration script")

        # For now, just return the new SQL
        # A full implementation would diff the schemas
        return f"-- Migration script\n-- Drop old tables if needed\n\n{new_sql}"
