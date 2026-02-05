-- TOON Schema Inference System Database Initialization
-- PostgreSQL 15+ required

-- Drop existing tables if they exist
DROP TABLE IF EXISTS schema_lineage CASCADE;
DROP TABLE IF EXISTS schema_versions CASCADE;
DROP TABLE IF EXISTS schema_statistics CASCADE;
DROP TABLE IF EXISTS schema_metadata CASCADE;

-- Create schema_metadata table
CREATE TABLE schema_metadata (
    id SERIAL PRIMARY KEY,
    version_id VARCHAR(100) UNIQUE NOT NULL,
    schema_hash VARCHAR(64) NOT NULL,
    toon_schema TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    parent_version_id VARCHAR(100),
    is_active BOOLEAN DEFAULT TRUE,

    -- Indexes
    CONSTRAINT fk_parent_version
        FOREIGN KEY (parent_version_id)
        REFERENCES schema_metadata(version_id)
);

CREATE INDEX idx_schema_version_id ON schema_metadata(version_id);
CREATE INDEX idx_schema_hash ON schema_metadata(schema_hash);
CREATE INDEX idx_schema_created_at ON schema_metadata(created_at DESC);

-- Create schema_statistics table
CREATE TABLE schema_statistics (
    id SERIAL PRIMARY KEY,
    schema_id INTEGER NOT NULL,
    document_count INTEGER DEFAULT 0,
    field_count INTEGER DEFAULT 0,
    type_count INTEGER DEFAULT 0,
    avg_confidence DOUBLE PRECISION DEFAULT 0.0,
    token_reduction_pct DOUBLE PRECISION DEFAULT 0.0,
    inference_time_ms DOUBLE PRECISION DEFAULT 0.0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_schema_stats
        FOREIGN KEY (schema_id)
        REFERENCES schema_metadata(id)
        ON DELETE CASCADE
);

CREATE INDEX idx_stats_schema_id ON schema_statistics(schema_id);

-- Create schema_versions table
CREATE TABLE schema_versions (
    id SERIAL PRIMARY KEY,
    schema_id INTEGER NOT NULL,
    version_number INTEGER NOT NULL,
    changes JSONB,
    is_breaking BOOLEAN DEFAULT FALSE,
    migration_script TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_schema_version
        FOREIGN KEY (schema_id)
        REFERENCES schema_metadata(id)
        ON DELETE CASCADE,

    CONSTRAINT unique_schema_version
        UNIQUE (schema_id, version_number)
);

CREATE INDEX idx_version_schema_id ON schema_versions(schema_id);
CREATE INDEX idx_version_number ON schema_versions(version_number);
CREATE INDEX idx_version_breaking ON schema_versions(is_breaking);

-- Create schema_lineage table
CREATE TABLE schema_lineage (
    id SERIAL PRIMARY KEY,
    parent_version_id VARCHAR(100) NOT NULL,
    child_version_id VARCHAR(100) NOT NULL,
    change_type VARCHAR(50) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT unique_lineage
        UNIQUE (parent_version_id, child_version_id)
);

CREATE INDEX idx_lineage_parent ON schema_lineage(parent_version_id);
CREATE INDEX idx_lineage_child ON schema_lineage(child_version_id);

-- Create views for common queries

-- View: Latest schema versions
CREATE OR REPLACE VIEW v_latest_schemas AS
SELECT
    sm.id,
    sm.version_id,
    sm.schema_hash,
    sm.created_at,
    sm.is_active,
    ss.document_count,
    ss.field_count,
    ss.type_count,
    ss.avg_confidence,
    ss.token_reduction_pct
FROM schema_metadata sm
LEFT JOIN schema_statistics ss ON sm.id = ss.schema_id
WHERE sm.is_active = TRUE
ORDER BY sm.created_at DESC;

-- View: Schema evolution history
CREATE OR REPLACE VIEW v_schema_evolution AS
SELECT
    sv.schema_id,
    sm.version_id,
    sv.version_number,
    sv.is_breaking,
    COUNT(*) FILTER (WHERE (sv.changes->>'is_breaking')::boolean = true) as breaking_changes_count,
    sv.created_at
FROM schema_versions sv
JOIN schema_metadata sm ON sv.schema_id = sm.id
GROUP BY sv.schema_id, sm.version_id, sv.version_number, sv.is_breaking, sv.created_at
ORDER BY sv.created_at DESC;

-- Create functions

-- -- Function: Get schema lineage tree
-- CREATE OR REPLACE FUNCTION get_schema_lineage(p_version_id VARCHAR(100))
-- RETURNS TABLE(
--     version_id VARCHAR(100),
--     parent_id VARCHAR(100),
--     child_id VARCHAR(100),
--     depth INTEGER
-- ) AS $$
-- WITH RECURSIVE lineage_tree AS (
--     -- Base case
--     SELECT
--         p_version_id as version_id,
--         parent_version_id as parent_id,
--         NULL::VARCHAR(100) as child_id,
--         0 as depth
--     FROM schema_metadata
--     WHERE version_id = p_version_id
-- 
--     UNION ALL
-- 
--     -- Recursive case: parents
--     SELECT
--         sm.version_id,
--         sm.parent_version_id as parent_id,
--         NULL::VARCHAR(100),
--         lt.depth - 1
--     FROM schema_metadata sm
--     JOIN lineage_tree lt ON sm.version_id = lt.parent_id
-- 
--     UNION ALL
-- 
--     -- Recursive case: children
--     SELECT
--         sm.version_id,
--         NULL::VARCHAR(100),
--         sm.version_id as child_id,
--         lt.depth + 1
--     FROM schema_metadata sm
--     JOIN lineage_tree lt ON sm.parent_version_id = lt.version_id
-- )
-- SELECT DISTINCT * FROM lineage_tree;
-- $$ LANGUAGE SQL;

-- Insert sample data (optional)
-- This can be used for testing

COMMENT ON TABLE schema_metadata IS 'Stores TOON schema metadata and versions';
COMMENT ON TABLE schema_statistics IS 'Stores inference statistics and performance metrics';
COMMENT ON TABLE schema_versions IS 'Tracks schema version history and changes';
COMMENT ON TABLE schema_lineage IS 'Tracks parent-child relationships between schema versions';

-- Grant permissions (adjust as needed)
-- GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO toon_user;
-- GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO toon_user;

-- Success message
SELECT 'Database initialization completed successfully!' as message;
