from modules.storage import DualStorage, Base
from loguru import logger
import sys

# Force UTF-8 for Windows
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')

def main():
    logger.info("Initializing storage to create missing tables...")
    storage = DualStorage()
    
    try:
        # Create engine
        from sqlalchemy import create_engine
        from config import settings
        
        engine = create_engine(settings.postgres_url)
        
        # Create normalized tables
        logger.info("Creating normalized tables...")
        from modules.storage import LLMModel, EvaluationQuestion, ExperimentRun, ExperimentResult
        
        LLMModel.__table__.create(engine)
        EvaluationQuestion.__table__.create(engine)
        ExperimentRun.__table__.create(engine)
        ExperimentResult.__table__.create(engine)
        
        logger.success("Normalized tables created successfully!")
        
    except Exception as e:
        if "already exists" in str(e):
            logger.info("Table already exists.")
        else:
            logger.error(f"Failed to create table: {e}")

if __name__ == "__main__":
    main()
