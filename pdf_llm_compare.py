#!/usr/bin/env python3
"""
Complete Pipeline: PDF → JSON → TOON → Redis → Ollama Comparison

Usage:
    python pdf_llm_compare.py research_paper.pdf
"""

import sys
import json
import time
from pathlib import Path
from loguru import logger

from modules.pdf_parser import PDFParser
from modules.storage import DualStorage
from modules.llm_comparator import OllamaComparator


def main(pdf_path: str):
    """Run the complete PDF → JSON → TOON → Redis → Ollama LLM comparison pipeline."""

    logger.info("="*80)
    logger.info("🚀 PDF → JSON → TOON → Redis → Ollama LLM Comparison Pipeline")
    logger.info("="*80)

    # Step 1: Parse PDF to JSON
    logger.info("\n📄 STEP 1: Parsing PDF to JSON")
    pdf_parser = PDFParser()
    json_data = pdf_parser.pdf_to_json(pdf_path, schema_hint="research_paper")

    # Save JSON
    json_output = pdf_path.replace('.pdf', '_extracted.json')
    with open(json_output, 'w', encoding='utf-8') as f:
        json.dump(json_data, f, indent=2, ensure_ascii=False)
    logger.success(f"✅ JSON saved to: {json_output}")

    # Step 2: Convert JSON to TOON using Rust tool
    logger.info("\n🔄 STEP 2: Converting JSON to TOON using Rust tool")
    
    toon_output = pdf_path.replace('.pdf', '_schema.toon')
    try:
        import subprocess
        # Path to the compiled Rust binary
        rust_tool = Path("./target/release/json-toon.exe")
        if not rust_tool.exists():
            # Fallback for dev/testing if not in release
            rust_tool = Path("./target/debug/json-toon.exe")
            
        if not rust_tool.exists():
            logger.error("❌ Rust tool not found. Please run 'cargo build --release' first.")
            return

        subprocess.run([
            str(rust_tool), 
            "json-to-toon", 
            "--input", json_output, 
            "--output", toon_output
        ], check=True, capture_output=True, text=True)
        
        with open(toon_output, 'r', encoding='utf-8') as f:
            toon_schema = f.read()
            
        logger.success(f"✅ TOON conversion complete via Rust: {toon_output}")
    except subprocess.CalledProcessError as e:
        logger.error(f"❌ Rust TOON conversion failed: {e.stderr}")
        return
    except Exception as e:
        logger.error(f"❌ Error during TOON conversion: {e}")
        return

    # Step 3: Save schema to DB (replaces Redis cache)
    logger.info("\n💾 STEP 3: Saving Schema to Database")
    storage = DualStorage()
    try:
        storage.initialize()
        
        # Calculate hash for versioning
        import hashlib
        schema_hash = hashlib.sha256(toon_schema.encode()).hexdigest()
        version_id = f"v{int(time.time())}_{schema_hash[:8]}"
        
        schema_id = storage.save_schema_metadata(
            version_id=version_id,
            schema_hash=schema_hash,
            toon_schema=toon_schema
        )
    except Exception as e:
        logger.error(f"❌ Failed to save schema to DB: {e}")
        schema_id = None

    # Step 4: Test Ollama connection
    logger.info("\n🤖 STEP 4: Testing Ollama connection")
    ollama = OllamaComparator(ollama_url="http://127.0.0.1:11434")
    if not ollama.test_ollama_connection():
        logger.error("❌ Ollama not available. Make sure it's running: ollama serve")
        logger.info("You can still check the JSON and TOON files!")
        if storage:
            storage.close()
        return

    # Step 5: Compare LLM responses
    logger.info("\n🔬 STEP 5: Comparing LLM responses (JSON vs TOON)")

    # Define research paper questions
    questions = [
        "What is the main topic of this research paper?",
        "Who are the authors?",
        "What are the key findings or contributions?",
        "Summarize the abstract in one sentence.",
        "What methodology was used in this research?"
    ]

    comparison_results = ollama.compare_responses(json_data, toon_schema, questions)

    # Save comparison results to DB
    if schema_id:
        try:
            logger.info("\n💾 Saving comparison results to PostgreSQL")
            storage.save_comparison_results(
                schema_id=schema_id,
                model_name=comparison_results['model'],
                results=comparison_results['results']
            )
        except Exception as e:
            logger.error(f"❌ Failed to save comparison results: {e}")
        finally:
            storage.close()

    # Save comparison results to file
    results_output = pdf_path.replace('.pdf', '_comparison.json')
    with open(results_output, 'w', encoding='utf-8') as f:
        json.dump(comparison_results, f, indent=2)
    logger.success(f"✅ Comparison results saved to: {results_output}")

    logger.info("\n" + "="*80)
    logger.info("✨ Pipeline Complete!")
    logger.info("="*80)
    logger.info(f"📁 Generated files:")
    logger.info(f"  • JSON: {json_output}")
    logger.info(f"  • TOON: {toon_output}")
    logger.info(f"  • Results: {results_output}")
    logger.info("="*80)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python pdf_llm_compare.py <path_to_research_paper.pdf>")
        print("\nExample:")
        print("  python pdf_llm_compare.py my_paper.pdf")
        sys.exit(1)

    pdf_file = sys.argv[1]

    if not Path(pdf_file).exists():
        print(f"Error: File not found: {pdf_file}")
        sys.exit(1)

    main(pdf_file)
