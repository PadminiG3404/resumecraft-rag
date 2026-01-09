# PostgreSQL Migration Guide

## Overview

This guide helps you migrate from SQLite to PostgreSQL for production deployment.

## Prerequisites

- PostgreSQL 14+ installed
- Admin access to PostgreSQL server
- Backup of existing SQLite database

## Step 1: Install PostgreSQL Driver

```bash
pip install psycopg2-binary asyncpg
```

## Step 2: Create PostgreSQL Database

```sql
-- Connect to PostgreSQL as admin
psql -U postgres

-- Create database
CREATE DATABASE resume_builder;

-- Create user (optional)
CREATE USER resume_app WITH ENCRYPTED PASSWORD 'your_password';
GRANT ALL PRIVILEGES ON DATABASE resume_builder TO resume_app;
```

## Step 3: Update Configuration

Update `.env` file:

```env
# Change from SQLite
# DATABASE_URL=sqlite+aiosqlite:///./resume_builder.db

# To PostgreSQL
DATABASE_URL=postgresql+asyncpg://resume_app:your_password@localhost:5432/resume_builder
```

For production with connection pooling:

```env
DATABASE_URL=postgresql+asyncpg://resume_app:your_password@localhost:5432/resume_builder?pool_size=20&max_overflow=10
```

## Step 4: Run Migrations

The application will automatically create tables on first run, but for better control, use Alembic:

```bash
# Install Alembic
pip install alembic

# Initialize Alembic (if not already done)
alembic init alembic

# Create migration
alembic revision --autogenerate -m "Initial schema"

# Apply migration
alembic upgrade head
```

## Step 5: Migrate Data (Optional)

To migrate existing data from SQLite to PostgreSQL:

```python
# Use the provided migration script
python scripts/migrate_sqlite_to_postgres.py
```

## Step 6: Vector Store Configuration

### Option 1: Continue with FAISS (Local)

```env
VECTOR_STORE_TYPE=faiss
FAISS_PATH=./storage/vectorstore/faiss.index
```

### Option 2: Azure AI Search (Production)

```env
VECTOR_STORE_TYPE=azure
AZURE_SEARCH_ENDPOINT=https://your-service.search.windows.net
AZURE_SEARCH_API_KEY=your_api_key
AZURE_SEARCH_INDEX=resume-chunks
```

### Option 3: pgvector (PostgreSQL Extension)

```sql
-- Enable pgvector extension
CREATE EXTENSION vector;

-- Create table for embeddings
CREATE TABLE resume_embeddings (
    id TEXT PRIMARY KEY,
    chunk_id TEXT NOT NULL,
    embedding vector(1536) NOT NULL,
    metadata JSONB
);

-- Create index for similarity search
CREATE INDEX ON resume_embeddings USING ivfflat (embedding vector_cosine_ops);
```

```env
VECTOR_STORE_TYPE=postgres
```

## Step 7: Performance Tuning

### PostgreSQL Configuration

Add to `postgresql.conf`:

```conf
# Increase shared buffers for better caching
shared_buffers = 256MB

# Increase work memory for complex queries
work_mem = 16MB

# Increase maintenance work memory
maintenance_work_mem = 64MB

# Increase effective cache size
effective_cache_size = 1GB
```

### Connection Pooling

Use PgBouncer for connection pooling:

```bash
# Install PgBouncer
sudo apt-get install pgbouncer

# Configure
# Edit /etc/pgbouncer/pgbouncer.ini
```

## Step 8: Backup Strategy

### Automated Backups

```bash
# Create backup script
cat > backup_postgres.sh << 'EOF'
#!/bin/bash
BACKUP_DIR="/backups/resume_builder"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
pg_dump -U resume_app resume_builder > "$BACKUP_DIR/backup_$TIMESTAMP.sql"
# Keep only last 7 days
find $BACKUP_DIR -name "backup_*.sql" -mtime +7 -delete
EOF

chmod +x backup_postgres.sh

# Add to crontab
crontab -e
# Add: 0 2 * * * /path/to/backup_postgres.sh
```

## Step 9: Monitoring

### Key Metrics to Monitor

- Connection pool usage
- Query performance (slow queries)
- Table sizes and indexes
- Replication lag (if using replication)

### Useful Queries

```sql
-- Check active connections
SELECT count(*) FROM pg_stat_activity;

-- Find slow queries
SELECT pid, now() - query_start as duration, query
FROM pg_stat_activity
WHERE state = 'active'
ORDER BY duration DESC;

-- Table sizes
SELECT
    schemaname,
    tablename,
    pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) AS size
FROM pg_tables
WHERE schemaname = 'public'
ORDER BY pg_total_relation_size(schemaname||'.'||tablename) DESC;
```

## Rollback Plan

If you need to rollback to SQLite:

1. Backup PostgreSQL data
2. Update `.env` to use SQLite URL
3. Restart application
4. Restore data if needed

## Testing

After migration, test:

1. Resume upload and parsing
2. Job description analysis
3. Generation in all modes (prompt-only, RAG)
4. Vector search functionality
5. API endpoints
6. Performance under load

## Troubleshooting

### Connection Issues

```bash
# Test connection
psql postgresql://resume_app:password@localhost:5432/resume_builder

# Check PostgreSQL is running
sudo systemctl status postgresql

# Check logs
sudo tail -f /var/log/postgresql/postgresql-14-main.log
```

### Performance Issues

- Check slow query log
- Analyze table statistics: `ANALYZE;`
- Rebuild indexes: `REINDEX DATABASE resume_builder;`
- Check for missing indexes

### Migration Errors

- Ensure data types are compatible
- Check for constraint violations
- Verify foreign keys are created
- Test with small dataset first

## Production Checklist

- [ ] PostgreSQL 14+ installed
- [ ] Database created with proper user
- [ ] Connection pooling configured
- [ ] SSL enabled for connections
- [ ] Automated backups configured
- [ ] Monitoring in place
- [ ] Firewall rules configured
- [ ] Data migrated and verified
- [ ] Load testing completed
- [ ] Rollback plan documented
