from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    # PostgreSQL
    postgres_host: str = Field(default="localhost")
    postgres_port: int = Field(default=5432)
    postgres_db: str = Field(default="toon_schema_db")
    postgres_user: str = Field(default="postgres")
    postgres_password: str = Field(default="")

    # Redis
    redis_host: str = Field(default="localhost")
    redis_port: int = Field(default=6379)
    redis_db: int = Field(default=0)
    redis_password: str = Field(default="")

    # API
    api_timeout: int = Field(default=30)
    api_max_retries: int = Field(default=3)

    # ML
    kmeans_n_clusters: int = Field(default=5)
    type_confidence_threshold: float = Field(default=0.9)
    optional_field_threshold: float = Field(default=0.8)
    enum_cardinality_threshold: int = Field(default=10)

    # Performance
    max_nesting_level: int = Field(default=10)
    bulk_insert_batch_size: int = Field(default=1000)
    cache_ttl_seconds: int = Field(default=3600)

    # Logging
    log_level: str = Field(default="INFO")
    log_file: str = Field(default="logs/toon_system.log")

    class Config:
        env_file = ".env"
        case_sensitive = False

    @property
    def postgres_url(self) -> str:
        return f"postgresql://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"

    @property
    def redis_url(self) -> str:
        # auth = f":{self.redis_password}@" if self.redis_password else ""
        # return f"redis://{auth}{self.redis_host}:{self.redis_port}/{self.redis_db}"
        if self.redis_password:
            auth = f":{self.redis_password}@"
        else:
            auth = ""
        return f"redis://{auth}{self.redis_host}:{self.redis_port}/{self.redis_db}"


settings = Settings()
