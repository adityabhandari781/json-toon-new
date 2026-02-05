import argparse
import sys
import io
import time
import json
from pathlib import Path
from loguru import logger
from modules.json_collector import JSONCollector
from modules.schema_inference import SchemaInferenceEngine
from modules.toon_generator import TOONGenerator
from modules.sql_mapper import SQLMapper
from modules.evolution_tracker import EvolutionTracker
from modules.storage import DualStorage
from modules.redis_cache import RedisCache
from modules.pdf_parser import PDFParser
from modules.comparator import DataComparator
from config import settings


def setup_logging():
    """Setup logging configuration."""
    logger.remove()
    logger.add(
        sys.stderr,
        level=settings.log_level,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>"
    )

    # File logging
    log_path = Path(settings.log_file)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logger.add(
        settings.log_file,
        rotation="100 MB",
        retention="30 days",
        level="DEBUG"
    )


def infer_schema_from_json(args):
    """Infer TOON schema from JSON data."""
    logger.info("=== Starting Schema Inference Pipeline ===")
    start_time = time.time()

    # Initialize modules
    collector = JSONCollector()
    inference_engine = SchemaInferenceEngine()
    toon_generator = TOONGenerator()
    storage = None

    # Only initialize storage if saving to DB
    if args.save_to_db:
        storage = DualStorage()
        try:
            storage.initialize()
        except Exception as e:
            logger.warning(f"Database not available: {e}")
            logger.warning("Continuing without database support")
            storage = None

    try:

        # Step 1: Collect JSON documents
        logger.info("Step 1: Collecting JSON documents")
        if args.pdf_file:
            # Convert PDF to JSON first
            logger.info(f"Converting PDF to JSON: {args.pdf_file}")
            pdf_parser = PDFParser()
            pdf_data = pdf_parser.pdf_to_json(args.pdf_file, schema_hint=args.pdf_schema)

            # Save intermediate JSON
            json_output = args.pdf_file.replace('.pdf', '_extracted.json')
            with open(json_output, 'w', encoding='utf-8') as f:
                json.dump(pdf_data, f, indent=2)
            logger.success(f"Extracted JSON saved to: {json_output}")

            documents = [pdf_data]
        elif args.api_url:
            documents = collector.fetch_from_api(args.api_url, headers=None)
        elif args.json_file:
            documents = collector.load_from_file(args.json_file)
        elif args.json_dir:
            documents = collector.batch_process_files(args.json_dir)
        else:
            logger.error("No input source specified")
            return

        logger.info(f"Collected {len(documents)} documents")

        # Step 2: Infer schemas using ML
        logger.info("Step 2: Running ML-powered schema inference")
        schemas = inference_engine.infer_schemas(documents)

        # Step 3: Generate TOON schema
        logger.info("Step 3: Generating TOON schema")
        toon_schema = toon_generator.generate_toon(schemas)

        # Step 4: Save to output file
        if args.output:
            output_path = Path(args.output)
            output_path.write_text(toon_schema, encoding='utf-8')
            logger.success(f"TOON schema saved to: {args.output}")

        # Step 5: Generate SQL if requested
        if args.generate_sql:
            logger.info("Step 4: Generating SQL DDL")
            sql_mapper = SQLMapper()
            sql_ddl = sql_mapper.generate_sql(toon_schema)

            sql_output = args.output.replace('.toon', '.sql') if args.output else 'schema.sql'
            Path(sql_output).write_text(sql_ddl, encoding='utf-8')
            logger.success(f"SQL DDL saved to: {sql_output}")

        # Step 6: Cache in Redis
        if args.cache_redis:
            logger.info("Step 5: Caching in Redis")
            redis_cache = RedisCache()
            if redis_cache.connect():
                # Calculate original JSON size
                original_json = json.dumps(documents)
                inference_time_ms = (time.time() - start_time) * 1000

                metadata = {
                    "document_count": len(documents),
                    "type_count": len(schemas),
                    "inference_time_ms": inference_time_ms,
                    "original_json_size": len(original_json),
                    "toon_size": len(toon_schema),
                    "token_reduction_pct": (1 - len(toon_schema) / len(original_json)) * 100
                }

                version_id = RedisCache.generate_version_id(toon_schema)
                redis_cache.cache_toon_schema(version_id, toon_schema, metadata)
                redis_cache.close()

        # Step 7: Save to database (PostgreSQL)
        if args.save_to_db and storage:
            logger.info("Step 6: Saving to PostgreSQL")
            version_id = f"v1_{int(time.time())}"
            import hashlib
            schema_hash = hashlib.sha256(toon_schema.encode()).hexdigest()

            schema_id = storage.save_schema_metadata(
                version_id=version_id,
                schema_hash=schema_hash,
                toon_schema=toon_schema
            )

            # Save statistics
            inference_time_ms = (time.time() - start_time) * 1000
            avg_confidence = sum(
                sum(f.get("confidence", 0) for f in s.get("fields", {}).values())
                for s in schemas.values()
            ) / max(sum(len(s.get("fields", {})) for s in schemas.values()), 1)

            storage.save_statistics(
                schema_id=schema_id,
                document_count=len(documents),
                field_count=sum(len(s.get("fields", {})) for s in schemas.values()),
                type_count=len(schemas),
                avg_confidence=avg_confidence,
                token_reduction_pct=70.0,  # Estimated
                inference_time_ms=inference_time_ms
            )

        elapsed = time.time() - start_time
        logger.success(f"=== Pipeline completed in {elapsed:.2f}s ===")

        # Print summary
        print(f"\n{'='*60}")
        print(f"Schema Inference Summary")
        print(f"{'='*60}")
        print(f"Documents processed: {len(documents)}")
        print(f"Types inferred: {len(schemas)}")
        print(f"Inference time: {elapsed:.2f}s")
        print(f"Output: {args.output}")
        print(f"{'='*60}\n")

        # Show comparison between JSON and TOON
        if not args.quiet:
            # Use first document for comparison
            comparison_data = documents[0] if len(documents) == 1 else documents
            DataComparator.compare_and_display(comparison_data, toon_schema, show_diff=True)

    except Exception as e:
        logger.error(f"Pipeline failed: {e}")
        raise
    finally:
        if storage:
            storage.close()


def track_evolution(args):
    """Track schema evolution between versions."""
    logger.info("=== Tracking Schema Evolution ===")

    tracker = EvolutionTracker()
    storage = DualStorage()

    try:
        storage.initialize()

        # Load schemas
        old_schema_path = Path(args.old_schema)
        new_schema_path = Path(args.new_schema)

        if not old_schema_path.exists() or not new_schema_path.exists():
            logger.error("Schema files not found")
            return

        old_schema = old_schema_path.read_text()
        new_schema = new_schema_path.read_text()

        # Create versions
        old_version = tracker.create_version(old_schema)
        new_version = tracker.create_version(new_schema, old_version.version_id)

        # Calculate diff
        changes = tracker.calculate_diff(old_schema, new_schema)

        # Generate migration
        migration = tracker.generate_migration_script(
            old_version.version_id,
            new_version.version_id
        )

        # Save migration script
        if args.migration_output:
            Path(args.migration_output).write_text(migration)
            logger.success(f"Migration script saved to: {args.migration_output}")

        # Print summary
        print(f"\n{'='*60}")
        print(f"Schema Evolution Summary")
        print(f"{'='*60}")
        print(f"Old version: {old_version.version_id}")
        print(f"New version: {new_version.version_id}")
        print(f"Total changes: {len(changes)}")
        print(f"Breaking changes: {sum(c.is_breaking for c in changes)}")
        print(f"{'='*60}\n")

        # Print changes
        for change in changes:
            prefix = "⚠️ " if change.is_breaking else "✓ "
            print(f"{prefix}{change}")

    except Exception as e:
        logger.error(f"Evolution tracking failed: {e}")
        raise
    finally:
        storage.close()


def list_versions(args):
    """List all schema versions in database."""
    logger.info("=== Listing Schema Versions ===")

    storage = DualStorage()

    try:
        storage.initialize()
        versions = storage.get_all_versions()

        print(f"\n{'='*80}")
        print(f"{'Version ID':<30} {'Created At':<25} {'Status':<10}")
        print(f"{'='*80}")

        for version in versions:
            status = "Active" if version.get("is_active") else "Inactive"
            print(f"{version['version_id']:<30} {version['created_at']:<25} {status:<10}")

        print(f"{'='*80}")
        print(f"Total versions: {len(versions)}\n")

    except Exception as e:
        logger.error(f"Failed to list versions: {e}")
        raise
    finally:
        storage.close()


def main():
    """Main CLI entry point."""
    # Force UTF-8 encoding for Windows terminals
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')

    setup_logging()

    parser = argparse.ArgumentParser(
        description="TOON Schema Inference & SQL Integration System",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )

    subparsers = parser.add_subparsers(dest='command', help='Commands')

    # Infer command
    infer_parser = subparsers.add_parser('infer', help='Infer TOON schema from JSON or PDF')
    infer_parser.add_argument('--api-url', help='REST API URL to fetch JSON')
    infer_parser.add_argument('--json-file', help='Path to JSON file')
    infer_parser.add_argument('--json-dir', help='Directory containing JSON files')
    infer_parser.add_argument('--pdf-file', help='Path to PDF file (will extract to JSON first)')
    infer_parser.add_argument('--pdf-schema', choices=['invoice', 'resume', 'research_paper', 'generic'],
                             default='generic', help='PDF document type hint')
    infer_parser.add_argument('--output', '-o', default='schema.toon', help='Output TOON file')
    infer_parser.add_argument('--generate-sql', action='store_true', help='Generate SQL DDL')
    infer_parser.add_argument('--cache-redis', action='store_true', help='Cache TOON schema in Redis')
    infer_parser.add_argument('--save-to-db', action='store_true', help='Save to PostgreSQL database')
    infer_parser.add_argument('--quiet', '-q', action='store_true', help='Suppress output')

    # Evolve command
    evolve_parser = subparsers.add_parser('evolve', help='Track schema evolution')
    evolve_parser.add_argument('--old-schema', required=True, help='Old TOON schema file')
    evolve_parser.add_argument('--new-schema', required=True, help='New TOON schema file')
    evolve_parser.add_argument('--migration-output', '-o', default='migration.sql', help='Migration script output')

    # List command
    list_parser = subparsers.add_parser('list', help='List schema versions')

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    try:
        if args.command == 'infer':
            infer_schema_from_json(args)
        elif args.command == 'evolve':
            track_evolution(args)
        elif args.command == 'list':
            list_versions(args)
    except KeyboardInterrupt:
        logger.warning("Operation cancelled by user")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()
