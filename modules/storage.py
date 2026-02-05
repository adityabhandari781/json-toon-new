from typing import Dict, List, Any, Optional
from datetime import datetime
import json
import redis
from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    String,
    Text,
    DateTime,
    Boolean,
    ForeignKey,
    Float,
    JSON
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from loguru import logger
from config import settings

Base = declarative_base()


# Database Models
class SchemaMetadata(Base):
    """Schema metadata table."""
    __tablename__ = "schema_metadata"

    id = Column(Integer, primary_key=True)
    version_id = Column(String(100), unique=True, nullable=False)
    schema_hash = Column(String(64), nullable=False)
    toon_schema = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.now)
    parent_version_id = Column(String(100), nullable=True)
    is_active = Column(Boolean, default=True)

    # Relationships
    statistics = relationship("SchemaStatistics", back_populates="schema")
    versions = relationship("SchemaVersion", back_populates="schema")
    runs = relationship("ExperimentRun", back_populates="schema")


class SchemaStatistics(Base):
    """Schema statistics table."""
    __tablename__ = "schema_statistics"

    id = Column(Integer, primary_key=True)
    schema_id = Column(Integer, ForeignKey("schema_metadata.id"))
    document_count = Column(Integer, default=0)
    field_count = Column(Integer, default=0)
    type_count = Column(Integer, default=0)
    avg_confidence = Column(Float, default=0.0)
    token_reduction_pct = Column(Float, default=0.0)
    inference_time_ms = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.now)

    # Relationships
    schema = relationship("SchemaMetadata", back_populates="statistics")


class SchemaVersion(Base):
    """Schema version history table."""
    __tablename__ = "schema_versions"

    id = Column(Integer, primary_key=True)
    schema_id = Column(Integer, ForeignKey("schema_metadata.id"))
    version_number = Column(Integer, nullable=False)
    changes = Column(JSON, nullable=True)
    is_breaking = Column(Boolean, default=False)
    migration_script = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.now)

    # Relationships
    schema = relationship("SchemaMetadata", back_populates="versions")


class SchemaLineage(Base):
    """Schema lineage tracking table."""
    __tablename__ = "schema_lineage"

    id = Column(Integer, primary_key=True)
    parent_version_id = Column(String(100), nullable=False)
    child_version_id = Column(String(100), nullable=False)
    change_type = Column(String(50), nullable=False)
    created_at = Column(DateTime, default=datetime.now)


class LLMModel(Base):
    """LLM model dimension table."""
    __tablename__ = "llm_models"

    id = Column(Integer, primary_key=True)
    name = Column(String(50), unique=True, nullable=False)
    provider = Column(String(50), nullable=True)
    
    # Relationships
    runs = relationship("ExperimentRun", back_populates="model")


class EvaluationQuestion(Base):
    """Evaluation question dimension table."""
    __tablename__ = "evaluation_questions"

    id = Column(Integer, primary_key=True)
    content = Column(Text, unique=True, nullable=False)
    category = Column(String(50), nullable=True)

    # Relationships
    results = relationship("ExperimentResult", back_populates="question")


class ExperimentRun(Base):
    """Experiment run header table."""
    __tablename__ = "experiment_runs"

    id = Column(Integer, primary_key=True)
    schema_id = Column(Integer, ForeignKey("schema_metadata.id"))
    model_id = Column(Integer, ForeignKey("llm_models.id"))
    created_at = Column(DateTime, default=datetime.now)

    # Relationships
    schema = relationship("SchemaMetadata", back_populates="runs")
    model = relationship("LLMModel", back_populates="runs")
    results = relationship("ExperimentResult", back_populates="run")


class ExperimentResult(Base):
    """Experiment result detail table."""
    __tablename__ = "experiment_results"

    id = Column(Integer, primary_key=True)
    run_id = Column(Integer, ForeignKey("experiment_runs.id"))
    question_id = Column(Integer, ForeignKey("evaluation_questions.id"))
    
    json_answer = Column(Text, nullable=True)
    toon_answer = Column(Text, nullable=True)
    
    # Metrics
    json_time_ms = Column(Float, default=0.0)
    toon_time_ms = Column(Float, default=0.0)
    time_reduction_percent = Column(Float, default=0.0)
    
    json_tokens = Column(Integer, default=0)
    toon_tokens = Column(Integer, default=0)
    token_reduction_percent = Column(Float, default=0.0)

    # Relationships
    run = relationship("ExperimentRun", back_populates="results")
    question = relationship("EvaluationQuestion", back_populates="results")


class DualStorage:
    """Dual storage manager: PostgreSQL for metadata, Redis for caching."""

    def __init__(self):
        self.postgres_engine = None
        self.postgres_session = None
        self.redis_client = None
        self.cache_ttl = settings.cache_ttl_seconds

    def initialize(self):
        """Initialize database connections."""
        logger.info("Initializing dual storage")

        # PostgreSQL
        try:
            self.postgres_engine = create_engine(
                settings.postgres_url,
                pool_size=10,
                max_overflow=20
            )
            Base.metadata.create_all(self.postgres_engine)
            Session = sessionmaker(bind=self.postgres_engine)
            self.postgres_session = Session()
            logger.success("PostgreSQL connection established")
        except Exception as e:
            logger.error(f"Failed to connect to PostgreSQL: {e}")
            raise

        # Redis
        try:
            self.redis_client = redis.from_url(
                settings.redis_url,
                decode_responses=True
            )
            self.redis_client.ping()
            logger.success("Redis connection established")
        except Exception as e:
            logger.error(f"Failed to connect to Redis: {e}")
            raise

    def close(self):
        """Close database connections."""
        if self.postgres_session:
            self.postgres_session.close()
        if self.redis_client:
            self.redis_client.close()
        logger.info("Database connections closed")

    # Schema Metadata Operations
    def save_schema_metadata(
        self,
        version_id: str,
        schema_hash: str,
        toon_schema: str,
        parent_version_id: Optional[str] = None
    ) -> int:
        """Save schema metadata to PostgreSQL."""
        logger.info(f"Saving schema metadata: {version_id}")

        schema = SchemaMetadata(
            version_id=version_id,
            schema_hash=schema_hash,
            toon_schema=toon_schema,
            parent_version_id=parent_version_id
        )

        self.postgres_session.add(schema)
        self.postgres_session.commit()

        # Cache in Redis
        self._cache_schema(version_id, toon_schema)

        logger.success(f"Saved schema metadata with ID: {schema.id}")
        return schema.id

    def get_schema_metadata(self, version_id: str) -> Optional[Dict[str, Any]]:
        """Get schema metadata by version ID."""
        # Try cache first
        cached = self._get_cached_schema(version_id)
        if cached:
            return cached

        # Query database
        schema = self.postgres_session.query(SchemaMetadata).filter_by(
            version_id=version_id
        ).first()

        if schema:
            result = {
                "id": schema.id,
                "version_id": schema.version_id,
                "schema_hash": schema.schema_hash,
                "toon_schema": schema.toon_schema,
                "created_at": schema.created_at.isoformat(),
                "parent_version_id": schema.parent_version_id
            }
            # Cache result
            self._cache_schema(version_id, schema.toon_schema)
            return result

        return None

    def save_statistics(
        self,
        schema_id: int,
        document_count: int,
        field_count: int,
        type_count: int,
        avg_confidence: float,
        token_reduction_pct: float,
        inference_time_ms: float
    ):
        """Save schema statistics."""
        logger.info(f"Saving statistics for schema ID: {schema_id}")

        stats = SchemaStatistics(
            schema_id=schema_id,
            document_count=document_count,
            field_count=field_count,
            type_count=type_count,
            avg_confidence=avg_confidence,
            token_reduction_pct=token_reduction_pct,
            inference_time_ms=inference_time_ms
        )

        self.postgres_session.add(stats)
        self.postgres_session.commit()
        logger.success("Statistics saved")

    def save_version_history(
        self,
        schema_id: int,
        version_number: int,
        changes: List[Dict[str, Any]],
        is_breaking: bool,
        migration_script: Optional[str] = None
    ):
        """Save schema version history."""
        logger.info(f"Saving version history for schema ID: {schema_id}")

        version = SchemaVersion(
            schema_id=schema_id,
            version_number=version_number,
            changes=changes,
            is_breaking=is_breaking,
            migration_script=migration_script
        )

        self.postgres_session.add(version)
        self.postgres_session.commit()
        logger.success("Version history saved")

    def save_lineage(self, parent_version_id: str, child_version_id: str, change_type: str):
        """Save schema lineage relationship."""
        lineage = SchemaLineage(
            parent_version_id=parent_version_id,
            child_version_id=child_version_id,
            change_type=change_type
        )

        self.postgres_session.add(lineage)
        self.postgres_session.commit()

    def save_comparison_results(self, schema_id: int, model_name: str, results: List[Dict[str, Any]]):
        """Save LLM comparison results to normalized tables."""
        logger.info(f"Saving comparison run for schema: {schema_id}, model: {model_name}")

        # 1. Get or Create Model
        model = self.postgres_session.query(LLMModel).filter_by(name=model_name).first()
        if not model:
            model = LLMModel(name=model_name, provider="Ollama")
            self.postgres_session.add(model)
            self.postgres_session.commit()

        # 2. Create Run
        run = ExperimentRun(schema_id=schema_id, model_id=model.id)
        self.postgres_session.add(run)
        self.postgres_session.commit()

        # 3. Save Results
        for res in results:
            question_text = res['question']
            
            # Get or Create Question
            question = self.postgres_session.query(EvaluationQuestion).filter_by(content=question_text).first()
            if not question:
                question = EvaluationQuestion(content=question_text, category="General")
                self.postgres_session.add(question)
                self.postgres_session.commit()

            # Create Result
            result = ExperimentResult(
                run_id=run.id,
                question_id=question.id,
                json_answer=res['json_response']['answer'],
                toon_answer=res['toon_response']['answer'],
                
                # Metrics
                json_time_ms=res['json_response']['time_ms'],
                toon_time_ms=res['toon_response']['time_ms'],
                time_reduction_percent=res['comparison']['time_reduction_percent'],
                
                json_tokens=res['json_response']['prompt_tokens'],
                toon_tokens=res['toon_response']['prompt_tokens'],
                token_reduction_percent=res['comparison']['token_reduction_percent']
            )
            self.postgres_session.add(result)
            
        self.postgres_session.commit()
        logger.success(f"Saved run {run.id} with {len(results)} results")

    def bulk_insert_metadata(self, metadata_list: List[Dict[str, Any]]) -> int:
        """Bulk insert schema metadata (for >10K/min performance)."""
        logger.info(f"Bulk inserting {len(metadata_list)} metadata records")

        schemas = [
            SchemaMetadata(**metadata)
            for metadata in metadata_list
        ]

        self.postgres_session.bulk_save_objects(schemas)
        self.postgres_session.commit()

        logger.success(f"Bulk inserted {len(metadata_list)} records")
        return len(metadata_list)

    # Redis Cache Operations
    def _cache_schema(self, version_id: str, toon_schema: str):
        """Cache TOON schema in Redis."""
        cache_key = f"toon:schema:{version_id}"
        self.redis_client.setex(
            cache_key,
            self.cache_ttl,
            toon_schema
        )
        logger.debug(f"Cached schema: {version_id}")

    def _get_cached_schema(self, version_id: str) -> Optional[Dict[str, Any]]:
        """Get cached TOON schema from Redis."""
        cache_key = f"toon:schema:{version_id}"
        cached = self.redis_client.get(cache_key)

        if cached:
            logger.debug(f"Cache hit for schema: {version_id}")
            return {
                "version_id": version_id,
                "toon_schema": cached,
                "from_cache": True
            }

        logger.debug(f"Cache miss for schema: {version_id}")
        return None

    def cache_inference_result(self, document_hash: str, result: Dict[str, Any]):
        """Cache inference result."""
        cache_key = f"toon:inference:{document_hash}"
        self.redis_client.setex(
            cache_key,
            self.cache_ttl,
            json.dumps(result)
        )

    def get_cached_inference(self, document_hash: str) -> Optional[Dict[str, Any]]:
        """Get cached inference result."""
        cache_key = f"toon:inference:{document_hash}"
        cached = self.redis_client.get(cache_key)

        if cached:
            return json.loads(cached)
        return None

    # Query Operations
    def get_all_versions(self) -> List[Dict[str, Any]]:
        """Get all schema versions."""
        schemas = self.postgres_session.query(SchemaMetadata).order_by(
            SchemaMetadata.created_at.desc()
        ).all()

        return [
            {
                "id": s.id,
                "version_id": s.version_id,
                "schema_hash": s.schema_hash,
                "created_at": s.created_at.isoformat(),
                "is_active": s.is_active
            }
            for s in schemas
        ]

    def get_lineage_tree(self, version_id: str) -> Dict[str, Any]:
        """Get schema lineage tree."""
        lineages = self.postgres_session.query(SchemaLineage).filter(
            (SchemaLineage.parent_version_id == version_id) |
            (SchemaLineage.child_version_id == version_id)
        ).all()

        return {
            "version_id": version_id,
            "parents": [
                l.parent_version_id for l in lineages
                if l.child_version_id == version_id
            ],
            "children": [
                l.child_version_id for l in lineages
                if l.parent_version_id == version_id
            ]
        }

    def get_statistics(self, schema_id: int) -> Optional[Dict[str, Any]]:
        """Get schema statistics."""
        stats = self.postgres_session.query(SchemaStatistics).filter_by(
            schema_id=schema_id
        ).first()

        if stats:
            return {
                "document_count": stats.document_count,
                "field_count": stats.field_count,
                "type_count": stats.type_count,
                "avg_confidence": stats.avg_confidence,
                "token_reduction_pct": stats.token_reduction_pct,
                "inference_time_ms": stats.inference_time_ms
            }
        return None
