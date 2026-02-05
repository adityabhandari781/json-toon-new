"""
Redis-only caching for TOON schemas (no PostgreSQL required)
"""

from typing import Dict, Any, Optional
import json
import hashlib
from datetime import datetime
import redis
from loguru import logger
from config import settings


class RedisCache:
    """Redis-only cache for TOON schemas."""

    def __init__(self):
        self.redis_client = None
        self.cache_ttl = settings.cache_ttl_seconds

    def connect(self):
        """Connect to Redis."""
        try:
            self.redis_client = redis.from_url(
                settings.redis_url,
                decode_responses=True
            )
            self.redis_client.ping()
            logger.success(f"✅ Connected to Redis at {settings.redis_host}:{settings.redis_port}")
            return True
        except Exception as e:
            logger.error(f"❌ Failed to connect to Redis: {e}")
            return False

    def close(self):
        """Close Redis connection."""
        if self.redis_client:
            self.redis_client.close()
            logger.info("Redis connection closed")

    def cache_toon_schema(self, version_id: str, toon_schema: str, metadata: Dict[str, Any] = None) -> bool:
        """
        Cache TOON schema in Redis.

        Args:
            version_id: Unique version identifier
            toon_schema: TOON schema text
            metadata: Optional metadata (document_count, inference_time, etc.)

        Returns:
            True if cached successfully
        """
        try:
            # Cache the TOON schema
            schema_key = f"toon:schema:{version_id}"
            self.redis_client.setex(
                schema_key,
                self.cache_ttl,
                toon_schema
            )

            # Cache metadata
            if metadata:
                meta_key = f"toon:meta:{version_id}"
                metadata['cached_at'] = datetime.now().isoformat()
                self.redis_client.setex(
                    meta_key,
                    self.cache_ttl,
                    json.dumps(metadata)
                )

            # Add to index
            self.redis_client.zadd(
                "toon:index",
                {version_id: datetime.now().timestamp()}
            )

            logger.success(f"✅ Cached TOON schema: {version_id} (TTL: {self.cache_ttl}s)")

            # Calculate token reduction
            if metadata and 'original_json_size' in metadata:
                reduction = (1 - len(toon_schema) / metadata['original_json_size']) * 100
                logger.info(f"📊 Token reduction: {reduction:.1f}%")

            return True

        except Exception as e:
            logger.error(f"Failed to cache TOON schema: {e}")
            return False

    def get_toon_schema(self, version_id: str) -> Optional[Dict[str, Any]]:
        """
        Retrieve TOON schema from cache.

        Returns:
            Dict with schema and metadata, or None if not found
        """
        try:
            schema_key = f"toon:schema:{version_id}"
            toon_schema = self.redis_client.get(schema_key)

            if not toon_schema:
                logger.warning(f"Cache miss for: {version_id}")
                return None

            # Get metadata
            meta_key = f"toon:meta:{version_id}"
            metadata_json = self.redis_client.get(meta_key)
            metadata = json.loads(metadata_json) if metadata_json else {}

            logger.success(f"✅ Cache hit for: {version_id} (sub-millisecond)")

            return {
                "version_id": version_id,
                "toon_schema": toon_schema,
                "metadata": metadata,
                "from_cache": True
            }

        except Exception as e:
            logger.error(f"Failed to retrieve from cache: {e}")
            return None

    def list_cached_schemas(self, limit: int = 10) -> list:
        """List recently cached schemas."""
        try:
            # Get recent schemas from index
            schemas = self.redis_client.zrevrange("toon:index", 0, limit - 1, withscores=True)

            result = []
            for version_id, timestamp in schemas:
                meta_key = f"toon:meta:{version_id}"
                metadata_json = self.redis_client.get(meta_key)
                metadata = json.loads(metadata_json) if metadata_json else {}

                result.append({
                    "version_id": version_id,
                    "timestamp": datetime.fromtimestamp(timestamp).isoformat(),
                    "metadata": metadata
                })

            return result

        except Exception as e:
            logger.error(f"Failed to list schemas: {e}")
            return []

    def get_cache_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        try:
            info = self.redis_client.info('stats')
            total_keys = self.redis_client.dbsize()

            # Count TOON schemas
            toon_schemas = len(self.redis_client.keys("toon:schema:*"))

            return {
                "total_keys": total_keys,
                "toon_schemas_cached": toon_schemas,
                "total_commands": info.get('total_commands_processed', 0),
                "hits": info.get('keyspace_hits', 0),
                "misses": info.get('keyspace_misses', 0),
                "hit_rate": f"{info.get('keyspace_hits', 0) / max(info.get('keyspace_hits', 0) + info.get('keyspace_misses', 0), 1) * 100:.1f}%"
            }

        except Exception as e:
            logger.error(f"Failed to get stats: {e}")
            return {}

    def clear_cache(self, pattern: str = "toon:*"):
        """Clear cached schemas."""
        try:
            keys = self.redis_client.keys(pattern)
            if keys:
                self.redis_client.delete(*keys)
                logger.success(f"Cleared {len(keys)} keys matching: {pattern}")
            else:
                logger.info("No keys to clear")
        except Exception as e:
            logger.error(f"Failed to clear cache: {e}")

    @staticmethod
    def generate_version_id(toon_schema: str) -> str:
        """Generate version ID from schema hash."""
        schema_hash = hashlib.sha256(toon_schema.encode()).hexdigest()
        timestamp = int(datetime.now().timestamp())
        return f"v{timestamp}_{schema_hash[:8]}"
