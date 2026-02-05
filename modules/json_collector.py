import json
import requests
from pathlib import Path
from typing import Dict, List, Any, Optional
from loguru import logger
from config import settings


class JSONCollector:
    """Collects and validates JSON data from various sources."""

    def __init__(self):
        self.timeout = settings.api_timeout
        self.max_retries = settings.api_max_retries
        self.max_nesting = settings.max_nesting_level

    def fetch_from_api(
        self,
        url: str,
        headers: Optional[Dict[str, str]] = None,
        auth: Optional[tuple] = None,
        params: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """Fetch JSON data from REST API with retry logic."""
        logger.info(f"Fetching JSON from API: {url}")

        for attempt in range(self.max_retries):
            try:
                response = requests.get(
                    url,
                    headers=headers,
                    auth=auth,
                    params=params,
                    timeout=self.timeout
                )
                response.raise_for_status()

                data = response.json()
                validated_data = self._validate_and_normalize(data)
                logger.success(f"Successfully fetched {len(validated_data)} documents from {url}")
                return validated_data

            except requests.RequestException as e:
                logger.warning(f"Attempt {attempt + 1}/{self.max_retries} failed: {e}")
                if attempt == self.max_retries - 1:
                    logger.error(f"Failed to fetch from {url} after {self.max_retries} attempts")
                    raise

        return []

    def load_from_file(self, file_path: str) -> List[Dict[str, Any]]:
        """Load and validate JSON from local file."""
        logger.info(f"Loading JSON from file: {file_path}")
        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        try:
            # Validate UTF-8 encoding
            with open(path, 'r', encoding='utf-8') as f:
                content = f.read()

            # Validate JSON syntax
            data = json.loads(content)
            validated_data = self._validate_and_normalize(data)
            logger.success(f"Successfully loaded {len(validated_data)} documents from {file_path}")
            return validated_data

        except UnicodeDecodeError as e:
            logger.error(f"Invalid UTF-8 encoding in {file_path}: {e}")
            raise
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON syntax in {file_path}: {e}")
            raise

    def _validate_and_normalize(self, data: Any) -> List[Dict[str, Any]]:
        """Validate and normalize JSON data to list of documents."""
        if isinstance(data, dict):
            # Single document
            return [data]
        elif isinstance(data, list):
            # Array of documents
            if not all(isinstance(item, dict) for item in data):
                logger.warning("Non-object items in array will be skipped")
            return [item for item in data if isinstance(item, dict)]
        else:
            raise ValueError("JSON must be an object or array of objects")

    def extract_field_paths(
        self,
        document: Dict[str, Any],
        prefix: str = "",
        level: int = 0
    ) -> Dict[str, Any]:
        """Extract all field paths from nested JSON document."""
        if level > self.max_nesting:
            logger.warning(f"Max nesting level {self.max_nesting} exceeded, truncating")
            return {}

        paths = {}

        for key, value in document.items():
            current_path = f"{prefix}.{key}" if prefix else key

            if isinstance(value, dict):
                # Nested object
                nested_paths = self.extract_field_paths(value, current_path, level + 1)
                paths.update(nested_paths)
            elif isinstance(value, list):
                # Array - extract type of first element
                paths[current_path] = {
                    "value": value,
                    "is_array": True,
                    "array_element_type": type(value[0]).__name__ if value else "unknown"
                }
                # If array of objects, extract nested paths
                if value and isinstance(value[0], dict):
                    nested_paths = self.extract_field_paths(value[0], f"{current_path}[]", level + 1)
                    paths.update(nested_paths)
            else:
                # Primitive value
                paths[current_path] = {
                    "value": value,
                    "is_array": False
                }

        return paths

    def batch_process_files(self, directory: str, pattern: str = "*.json") -> List[Dict[str, Any]]:
        """Process multiple JSON files from a directory."""
        logger.info(f"Batch processing JSON files from {directory}")
        path = Path(directory)

        if not path.exists() or not path.is_dir():
            raise ValueError(f"Invalid directory: {directory}")

        all_documents = []
        for file_path in path.glob(pattern):
            try:
                documents = self.load_from_file(str(file_path))
                all_documents.extend(documents)
            except Exception as e:
                logger.error(f"Error processing {file_path}: {e}")
                continue

        logger.success(f"Batch processed {len(all_documents)} total documents")
        return all_documents
