#!/usr/bin/env python3
"""
Database setup script for TOON Schema Inference System
"""

import sys
import subprocess
from pathlib import Path
from loguru import logger

# Add project root to sys.path to find local config.py
sys.path.insert(0, str(Path(__file__).parent.parent))

import psycopg2
from config import settings


def create_database():
    """Create PostgreSQL database if it doesn't exist."""
    logger.info(f"Creating database: {settings.postgres_db}")

    try:
        # Connect to default postgres database
        conn = psycopg2.connect(
            host=settings.postgres_host,
            port=settings.postgres_port,
            user=settings.postgres_user,
            password=settings.postgres_password,
            database='postgres'
        )
        conn.autocommit = True
        cursor = conn.cursor()

        # Check if database exists
        cursor.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s",
            (settings.postgres_db,)
        )

        if cursor.fetchone():
            logger.info(f"Database {settings.postgres_db} already exists")
        else:
            cursor.execute(f'CREATE DATABASE "{settings.postgres_db}"')
            logger.success(f"Created database: {settings.postgres_db}")

        cursor.close()
        conn.close()

    except psycopg2.Error as e:
        logger.error(f"Failed to create database: {e}")
        raise


def run_init_script():
    """Run SQL initialization script."""
    logger.info("Running database initialization script")

    script_path = Path(__file__).parent / "init_db.sql"

    if not script_path.exists():
        logger.error(f"Init script not found: {script_path}")
        raise FileNotFoundError(f"Init script not found: {script_path}")

    try:
        conn = psycopg2.connect(
            host=settings.postgres_host,
            port=settings.postgres_port,
            user=settings.postgres_user,
            password=settings.postgres_password,
            database=settings.postgres_db
        )

        cursor = conn.cursor()

        # Read and execute SQL script
        with open(script_path, 'r') as f:
            sql_script = f.read()

        cursor.execute(sql_script)
        conn.commit()

        logger.success("Database schema initialized successfully")

        cursor.close()
        conn.close()

    except psycopg2.Error as e:
        logger.error(f"Failed to run init script: {e}")
        raise


def check_redis():
    """Check Redis connection."""
    logger.info("Checking Redis connection")

    try:
        import redis
        client = redis.from_url(settings.redis_url)
        client.ping()
        logger.success("Redis connection successful")
        client.close()
    except Exception as e:
        logger.warning(f"Redis connection failed: {e}")
        logger.warning("Redis is optional but recommended for caching")


def create_directories():
    """Create required directories."""
    logger.info("Creating required directories")

    directories = [
        "logs",
        "data",
        "data/samples",
        "output",
    ]

    for directory in directories:
        path = Path(directory)
        path.mkdir(parents=True, exist_ok=True)
        logger.debug(f"Created directory: {directory}")

    logger.success("Directories created")


def install_dependencies():
    """Install Python dependencies."""
    logger.info("Installing Python dependencies")

    try:
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "-r", "requirements.txt"],
            check=True,
            capture_output=True
        )
        logger.success("Dependencies installed successfully")
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        logger.warning(f"Could not install dependencies automatically: {e}")
        logger.warning("Please ensure dependencies are installed manually: pip install -r requirements.txt")


def main():
    """Main setup function."""
    logger.info("=== TOON System Setup ===")

    try:
        # Check if .env file exists
        if not Path(".env").exists():
            logger.warning(".env file not found, using default configuration")
            logger.info("Copy .env.example to .env and configure your settings")

        # Create directories
        create_directories()

        # Install dependencies
        install_dependencies()

        # Create database
        create_database()

        # Run init script
        run_init_script()

        # Check Redis
        check_redis()

        logger.success("=== Setup completed successfully! ===")
        print("\n" + "="*60)
        print("TOON System is ready to use!")
        print("="*60)
        print("\nQuick start:")
        print("  python cli.py infer --json-file data/sample.json --output schema.toon")
        print("  python cli.py list")
        print("\nFor help:")
        print("  python cli.py --help")
        print("="*60 + "\n")

    except Exception as e:
        logger.error(f"Setup failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
