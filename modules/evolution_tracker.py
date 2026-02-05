from typing import Dict, List, Any, Tuple, Optional
from dataclasses import dataclass
from enum import Enum
from datetime import datetime
from loguru import logger
import hashlib
import json


class ChangeType(Enum):
    """Types of schema changes."""
    ADD_TYPE = "add_type"
    REMOVE_TYPE = "remove_type"
    ADD_FIELD = "add_field"
    REMOVE_FIELD = "remove_field"
    MODIFY_FIELD_TYPE = "modify_field_type"
    MODIFY_FIELD_OPTIONAL = "modify_field_optional"


@dataclass
class SchemaChange:
    """Represents a single schema change."""
    change_type: ChangeType
    path: str
    old_value: Any = None
    new_value: Any = None
    is_breaking: bool = False

    def __str__(self):
        if self.change_type == ChangeType.ADD_TYPE:
            return f"+ type {self.new_value}"
        elif self.change_type == ChangeType.REMOVE_TYPE:
            return f"- type {self.old_value}"
        elif self.change_type == ChangeType.ADD_FIELD:
            return f"+ {self.path}: {self.new_value}"
        elif self.change_type == ChangeType.REMOVE_FIELD:
            return f"- {self.path}: {self.old_value}"
        elif self.change_type == ChangeType.MODIFY_FIELD_TYPE:
            return f"~ {self.path}: {self.old_value} → {self.new_value}"
        elif self.change_type == ChangeType.MODIFY_FIELD_OPTIONAL:
            return f"~ {self.path}: optional changed"
        return f"{self.change_type}: {self.path}"


@dataclass
class SchemaVersion:
    """Represents a schema version."""
    version_id: str
    schema_hash: str
    toon_schema: str
    timestamp: datetime
    changes: List[SchemaChange]
    parent_version: Optional[str] = None


class EvolutionTracker:
    """Tracks schema evolution and generates migration scripts."""

    def __init__(self):
        self.versions: Dict[str, SchemaVersion] = {}

    def create_version(
        self,
        toon_schema: str,
        parent_version: Optional[str] = None
    ) -> SchemaVersion:
        """Create a new schema version."""
        logger.info("Creating new schema version")

        # Generate version ID and hash
        schema_hash = self._compute_hash(toon_schema)
        version_id = f"v{len(self.versions) + 1}_{schema_hash[:8]}"

        # Calculate changes from parent version
        changes = []
        if parent_version and parent_version in self.versions:
            parent = self.versions[parent_version]
            changes = self.calculate_diff(parent.toon_schema, toon_schema)

        version = SchemaVersion(
            version_id=version_id,
            schema_hash=schema_hash,
            toon_schema=toon_schema,
            timestamp=datetime.now(),
            changes=changes,
            parent_version=parent_version
        )

        self.versions[version_id] = version
        logger.success(f"Created schema version: {version_id}")

        return version

    def calculate_diff(self, old_schema: str, new_schema: str) -> List[SchemaChange]:
        """Calculate tree-based diff between two TOON schemas."""
        logger.info("Calculating schema diff")

        old_types = self._parse_toon_to_tree(old_schema)
        new_types = self._parse_toon_to_tree(new_schema)

        changes = []

        # Find added and removed types
        old_type_names = set(old_types.keys())
        new_type_names = set(new_types.keys())

        for type_name in new_type_names - old_type_names:
            changes.append(SchemaChange(
                change_type=ChangeType.ADD_TYPE,
                path=type_name,
                new_value=type_name,
                is_breaking=False
            ))

        for type_name in old_type_names - new_type_names:
            changes.append(SchemaChange(
                change_type=ChangeType.REMOVE_TYPE,
                path=type_name,
                old_value=type_name,
                is_breaking=True
            ))

        # Find field changes in common types
        for type_name in old_type_names & new_type_names:
            field_changes = self._diff_type_fields(
                type_name,
                old_types[type_name],
                new_types[type_name]
            )
            changes.extend(field_changes)

        # Classify breaking vs non-breaking
        for change in changes:
            if not change.is_breaking:
                change.is_breaking = self._is_breaking_change(change)

        logger.success(f"Found {len(changes)} changes ({sum(c.is_breaking for c in changes)} breaking)")
        return changes

    def _diff_type_fields(
        self,
        type_name: str,
        old_fields: Dict[str, Any],
        new_fields: Dict[str, Any]
    ) -> List[SchemaChange]:
        """Diff fields within a type."""
        changes = []

        old_field_names = set(old_fields.keys())
        new_field_names = set(new_fields.keys())

        # Added fields
        for field_name in new_field_names - old_field_names:
            changes.append(SchemaChange(
                change_type=ChangeType.ADD_FIELD,
                path=f"{type_name}.{field_name}",
                new_value=new_fields[field_name]["type"],
                is_breaking=not new_fields[field_name].get("optional", False)
            ))

        # Removed fields
        for field_name in old_field_names - new_field_names:
            changes.append(SchemaChange(
                change_type=ChangeType.REMOVE_FIELD,
                path=f"{type_name}.{field_name}",
                old_value=old_fields[field_name]["type"],
                is_breaking=True
            ))

        # Modified fields
        for field_name in old_field_names & new_field_names:
            old_field = old_fields[field_name]
            new_field = new_fields[field_name]

            # Type change
            if old_field["type"] != new_field["type"]:
                changes.append(SchemaChange(
                    change_type=ChangeType.MODIFY_FIELD_TYPE,
                    path=f"{type_name}.{field_name}",
                    old_value=old_field["type"],
                    new_value=new_field["type"],
                    is_breaking=True
                ))

            # Optional change
            if old_field.get("optional", False) != new_field.get("optional", False):
                # Required → Optional is non-breaking
                # Optional → Required is breaking
                is_breaking = not new_field.get("optional", False)
                changes.append(SchemaChange(
                    change_type=ChangeType.MODIFY_FIELD_OPTIONAL,
                    path=f"{type_name}.{field_name}",
                    old_value=old_field.get("optional", False),
                    new_value=new_field.get("optional", False),
                    is_breaking=is_breaking
                ))

        return changes

    def _is_breaking_change(self, change: SchemaChange) -> bool:
        """Determine if a change is breaking."""
        breaking_types = {
            ChangeType.REMOVE_TYPE,
            ChangeType.REMOVE_FIELD,
            ChangeType.MODIFY_FIELD_TYPE,
        }

        if change.change_type in breaking_types:
            return True

        if change.change_type == ChangeType.ADD_FIELD:
            # Adding required field is breaking
            return not change.new_value.get("optional", False)

        if change.change_type == ChangeType.MODIFY_FIELD_OPTIONAL:
            # Optional → Required is breaking
            return change.new_value is False

        return False

    def generate_migration_script(
        self,
        from_version: str,
        to_version: str
    ) -> str:
        """Generate ALTER TABLE migration script between versions."""
        logger.info(f"Generating migration from {from_version} to {to_version}")

        if from_version not in self.versions or to_version not in self.versions:
            raise ValueError("Invalid version IDs")

        from_ver = self.versions[from_version]
        to_ver = self.versions[to_version]

        changes = self.calculate_diff(from_ver.toon_schema, to_ver.toon_schema)

        migration_lines = [
            f"-- Migration: {from_version} → {to_version}",
            f"-- Generated: {datetime.now().isoformat()}",
            f"-- Changes: {len(changes)} ({sum(c.is_breaking for c in changes)} breaking)",
            "",
        ]

        for change in changes:
            sql = self._change_to_sql(change)
            if sql:
                migration_lines.append(sql)
                migration_lines.append("")

        migration_script = '\n'.join(migration_lines)
        logger.success(f"Generated migration script with {len(changes)} changes")

        return migration_script

    def _change_to_sql(self, change: SchemaChange) -> str:
        """Convert schema change to SQL ALTER TABLE statement."""
        # Extract table and field names
        if '.' in change.path:
            parts = change.path.split('.')
            table_name = self._to_snake_case(parts[0])
            field_name = parts[1] if len(parts) > 1 else None
        else:
            table_name = self._to_snake_case(change.path)
            field_name = None

        if change.change_type == ChangeType.ADD_TYPE:
            return f"-- CREATE TABLE {table_name} (see schema)"

        elif change.change_type == ChangeType.REMOVE_TYPE:
            return f"DROP TABLE IF EXISTS {table_name} CASCADE;"

        elif change.change_type == ChangeType.ADD_FIELD and field_name:
            sql_type = self._toon_type_to_sql(change.new_value)
            return f"ALTER TABLE {table_name} ADD COLUMN {field_name} {sql_type};"

        elif change.change_type == ChangeType.REMOVE_FIELD and field_name:
            return f"ALTER TABLE {table_name} DROP COLUMN {field_name};"

        elif change.change_type == ChangeType.MODIFY_FIELD_TYPE and field_name:
            sql_type = self._toon_type_to_sql(change.new_value)
            return f"ALTER TABLE {table_name} ALTER COLUMN {field_name} TYPE {sql_type};"

        elif change.change_type == ChangeType.MODIFY_FIELD_OPTIONAL and field_name:
            if change.new_value:  # Becoming optional
                return f"ALTER TABLE {table_name} ALTER COLUMN {field_name} DROP NOT NULL;"
            else:  # Becoming required
                return f"ALTER TABLE {table_name} ALTER COLUMN {field_name} SET NOT NULL;"

        return f"-- {change}"

    def _parse_toon_to_tree(self, toon_schema: str) -> Dict[str, Dict[str, Any]]:
        """Parse TOON schema into tree structure for diffing."""
        import re

        types = {}
        current_type = None
        current_fields = {}

        for line in toon_schema.split('\n'):
            line = line.strip()

            if not line or line.startswith('//'):
                continue

            type_match = re.match(r'type\s+(\w+)\s*\{', line)
            if type_match:
                if current_type:
                    types[current_type] = current_fields
                current_type = type_match.group(1)
                current_fields = {}
                continue

            if line == '}':
                if current_type:
                    types[current_type] = current_fields
                    current_type = None
                continue

            field_match = re.match(r'(\w+):\s*(.+?)(?:\s*//.*)?$', line)
            if field_match and current_type:
                field_name = field_match.group(1)
                field_type_str = field_match.group(2).strip()

                is_optional = field_type_str.endswith('?')
                if is_optional:
                    field_type_str = field_type_str[:-1]

                current_fields[field_name] = {
                    "type": field_type_str,
                    "optional": is_optional
                }

        return types

    def _compute_hash(self, content: str) -> str:
        """Compute SHA256 hash of content."""
        return hashlib.sha256(content.encode()).hexdigest()

    def _to_snake_case(self, name: str) -> str:
        """Convert PascalCase to snake_case."""
        import re
        s1 = re.sub('(.)([A-Z][a-z]+)', r'\1_\2', name)
        return re.sub('([a-z0-9])([A-Z])', r'\1_\2', s1).lower()

    def _toon_type_to_sql(self, toon_type: str) -> str:
        """Convert TOON type to SQL type."""
        type_mapping = {
            "Int": "INTEGER",
            "Float": "DOUBLE PRECISION",
            "String": "TEXT",
            "Bool": "BOOLEAN",
        }
        return type_mapping.get(toon_type, "TEXT")

    def get_version_history(self) -> List[SchemaVersion]:
        """Get all versions in chronological order."""
        return sorted(self.versions.values(), key=lambda v: v.timestamp)

    def export_lineage(self) -> Dict[str, Any]:
        """Export schema lineage as JSON."""
        lineage = {
            "versions": [
                {
                    "version_id": v.version_id,
                    "schema_hash": v.schema_hash,
                    "timestamp": v.timestamp.isoformat(),
                    "parent_version": v.parent_version,
                    "changes": [
                        {
                            "type": c.change_type.value,
                            "path": c.path,
                            "is_breaking": c.is_breaking
                        }
                        for c in v.changes
                    ]
                }
                for v in self.get_version_history()
            ]
        }
        return lineage
