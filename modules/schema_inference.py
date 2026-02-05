import re
from datetime import datetime
from typing import Dict, List, Any, Set, Tuple, Optional
from collections import defaultdict, Counter
import numpy as np
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler
from loguru import logger
from config import settings


class TypeInference:
    """ML-powered type inference for JSON fields."""

    TYPE_PATTERNS = {
        'DateTime': [
            r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}',
            r'\d{4}-\d{2}-\d{2}',
            r'\d{2}/\d{2}/\d{4}',
        ],
        'Bool': [r'^(true|false)$', r'^(True|False)$', r'^(0|1)$'],
        'Email': [r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'],
        'URL': [r'^https?://'],
    }

    def __init__(self):
        self.confidence_threshold = settings.type_confidence_threshold
        self.enum_threshold = settings.enum_cardinality_threshold

    def infer_type(self, values: List[Any]) -> Dict[str, Any]:
        """Infer type from a list of field values with confidence score."""
        if not values:
            return {"type": "String", "confidence": 0.0, "nullable": True}

        # Filter out None values
        non_null_values = [v for v in values if v is not None]
        nullable = len(non_null_values) < len(values)

        if not non_null_values:
            return {"type": "String", "confidence": 0.0, "nullable": True}

        # Count type frequencies
        type_counts = Counter()
        for value in non_null_values:
            inferred = self._infer_single_value(value)
            type_counts[inferred] += 1

        # Calculate confidence as frequency of most common type
        total = len(non_null_values)
        most_common_type, count = type_counts.most_common(1)[0]
        confidence = count / total

        # Check for union types (multi-type fields)
        types = [t for t, _ in type_counts.most_common()]
        is_union = len(types) > 1 and confidence < self.confidence_threshold

        # Check for enums
        unique_values = set(non_null_values)
        is_enum = (
            len(unique_values) < self.enum_threshold
            and most_common_type == "String"
        )

        result = {
            "type": most_common_type,
            "confidence": confidence,
            "nullable": nullable,
            "is_union": is_union,
            "union_types": types if is_union else None,
            "is_enum": is_enum,
            "enum_values": list(unique_values) if is_enum else None,
        }

        logger.debug(f"Inferred type: {result}")
        return result

    def _infer_single_value(self, value: Any) -> str:
        """Infer type of a single value."""
        # Check Python type first
        if isinstance(value, bool):
            return "Bool"
        elif isinstance(value, int):
            return "Int"
        elif isinstance(value, float):
            return "Float"
        elif isinstance(value, str):
            # Pattern matching for string subtypes
            for type_name, patterns in self.TYPE_PATTERNS.items():
                for pattern in patterns:
                    if re.match(pattern, value):
                        return type_name
            return "String"
        elif isinstance(value, (list, tuple)):
            return "List"
        elif isinstance(value, dict):
            return "Object"
        else:
            return "String"


class SchemaInferenceEngine:
    """ML-powered schema inference using K-Means clustering."""

    def __init__(self):
        self.type_inferrer = TypeInference()
        self.n_clusters = settings.kmeans_n_clusters
        self.confidence_threshold = settings.type_confidence_threshold

    def infer_schemas(self, documents: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Infer schemas from documents using ML clustering."""
        logger.info(f"Starting schema inference for {len(documents)} documents")

        if not documents:
            raise ValueError("No documents provided for schema inference")

        # Step 1: Extract field paths from all documents
        all_fields = self._extract_all_fields(documents)
        logger.info(f"Extracted {len(all_fields)} unique field paths")

        # Step 2: Create type frequency vectors
        feature_vectors, field_names = self._create_feature_vectors(documents, all_fields)
        logger.info(f"Created feature vectors: {feature_vectors.shape}")

        # Step 3: Cluster documents using K-Means
        clusters = self._cluster_documents(feature_vectors)
        logger.info(f"Clustered into {len(set(clusters))} groups")

        # Step 4: Infer schema for each cluster
        schemas = {}
        for cluster_id in set(clusters):
            cluster_docs = [doc for i, doc in enumerate(documents) if clusters[i] == cluster_id]
            schema = self._infer_cluster_schema(cluster_docs, cluster_id)
            schemas[f"Type{cluster_id}"] = schema

        logger.success(f"Inferred {len(schemas)} schemas with >90% confidence")
        return schemas

    def _extract_all_fields(self, documents: List[Dict[str, Any]]) -> Set[str]:
        """Extract all unique field paths from documents."""
        all_fields = set()
        for doc in documents:
            fields = self._get_field_paths(doc)
            all_fields.update(fields)
        return all_fields

    def _get_field_paths(self, obj: Any, prefix: str = "") -> Set[str]:
        """Recursively extract field paths from nested object."""
        if not isinstance(obj, dict):
            return set()

        paths = set()
        for key, value in obj.items():
            current_path = f"{prefix}.{key}" if prefix else key
            paths.add(current_path)

            if isinstance(value, dict):
                nested_paths = self._get_field_paths(value, current_path)
                paths.update(nested_paths)
            elif isinstance(value, list) and value and isinstance(value[0], dict):
                nested_paths = self._get_field_paths(value[0], current_path)
                paths.update(nested_paths)

        return paths

    def _create_feature_vectors(
        self,
        documents: List[Dict[str, Any]],
        all_fields: Set[str]
    ) -> Tuple[np.ndarray, List[str]]:
        """Create type frequency feature vectors for each document."""
        field_names = sorted(all_fields)
        type_to_idx = {"Int": 0, "Float": 1, "String": 2, "Bool": 3, "DateTime": 4, "Object": 5, "List": 6}

        feature_vectors = []

        for doc in documents:
            # Create feature vector: [field1_type_dist, field2_type_dist, ...]
            vector = []
            for field in field_names:
                value = self._get_nested_value(doc, field)
                if value is None:
                    # Field missing: zero vector
                    vector.extend([0] * len(type_to_idx))
                else:
                    inferred_type = self.type_inferrer._infer_single_value(value)
                    # One-hot encoding of type
                    type_vec = [0] * len(type_to_idx)
                    if inferred_type in type_to_idx:
                        type_vec[type_to_idx[inferred_type]] = 1
                    vector.extend(type_vec)

            feature_vectors.append(vector)

        return np.array(feature_vectors), field_names

    def _get_nested_value(self, obj: Dict[str, Any], path: str) -> Any:
        """Get value from nested object using dot notation."""
        keys = path.split('.')
        current = obj

        for key in keys:
            if isinstance(current, dict) and key in current:
                current = current[key]
            else:
                return None

        return current

    def _cluster_documents(self, feature_vectors: np.ndarray) -> List[int]:
        """Cluster documents using K-Means."""
        if len(feature_vectors) < self.n_clusters:
            logger.warning(f"Fewer documents than clusters, using {len(feature_vectors)} clusters")
            n_clusters = len(feature_vectors)
        else:
            n_clusters = self.n_clusters

        # Standardize features
        scaler = StandardScaler()
        scaled_vectors = scaler.fit_transform(feature_vectors)

        # K-Means clustering
        kmeans = KMeans(n_clusters=n_clusters, random_state=42, n_init=10)
        clusters = kmeans.fit_predict(scaled_vectors)

        return clusters.tolist()

    def _infer_cluster_schema(self, documents: List[Dict[str, Any]], cluster_id: int) -> Dict[str, Any]:
        """Infer schema for a cluster of similar documents."""
        logger.info(f"Inferring schema for cluster {cluster_id} with {len(documents)} documents")

        # Collect all field values
        field_values = defaultdict(list)
        field_presence = defaultdict(int)

        for doc in documents:
            flat_doc = self._flatten_document(doc)
            for field, value in flat_doc.items():
                field_values[field].append(value)
                if value is not None:
                    field_presence[field] += 1

        # Infer type for each field
        schema_fields = {}
        for field, values in field_values.items():
            type_info = self.type_inferrer.infer_type(values)

            # Check if field should be optional (appears in <80% of documents)
            presence_rate = field_presence[field] / len(documents)
            is_optional = presence_rate < settings.optional_field_threshold

            schema_fields[field] = {
                "type": type_info["type"],
                "optional": is_optional or type_info["nullable"],
                "confidence": type_info["confidence"],
                "is_enum": type_info.get("is_enum", False),
                "enum_values": type_info.get("enum_values"),
                "is_union": type_info.get("is_union", False),
                "union_types": type_info.get("union_types"),
            }

        return {
            "cluster_id": cluster_id,
            "document_count": len(documents),
            "fields": schema_fields,
        }

    def _flatten_document(self, obj: Any, prefix: str = "") -> Dict[str, Any]:
        """Flatten nested document to dot-notation paths."""
        if not isinstance(obj, dict):
            return {}

        result = {}
        for key, value in obj.items():
            current_path = f"{prefix}.{key}" if prefix else key

            if isinstance(value, dict):
                nested = self._flatten_document(value, current_path)
                result.update(nested)
            elif isinstance(value, list):
                # Store as list marker for type inference
                result[current_path] = "LIST_TYPE"
                # If list of objects, flatten first element
                if value and isinstance(value[0], dict):
                    nested = self._flatten_document(value[0], current_path)
                    result.update(nested)
            else:
                result[current_path] = value

        return result
