"""
SQLite to PostgreSQL migration script.
"""
import asyncio
import sqlite3
from typing import Any

import asyncpg
from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


async def migrate_table(
    sqlite_conn: sqlite3.Connection,
    pg_conn: asyncpg.Connection,
    table_name: str,
    column_mapping: dict[str, str] | None = None
):
    """
    Migrate a single table from SQLite to PostgreSQL.
    
    Args:
        sqlite_conn: SQLite connection
        pg_conn: PostgreSQL connection
        table_name: Name of table to migrate
        column_mapping: Optional mapping of column names (sqlite -> postgres)
    """
    logger.info(f"Migrating table: {table_name}")
    
    # Get data from SQLite
    cursor = sqlite_conn.cursor()
    cursor.execute(f"SELECT * FROM {table_name}")
    rows = cursor.fetchall()
    columns = [desc[0] for desc in cursor.description]
    
    if not rows:
        logger.info(f"No data in table {table_name}")
        return
    
    # Apply column mapping if provided
    if column_mapping:
        columns = [column_mapping.get(col, col) for col in columns]
    
    # Prepare insert statement
    placeholders = ", ".join([f"${i+1}" for i in range(len(columns))])
    insert_sql = f"""
        INSERT INTO {table_name} ({', '.join(columns)})
        VALUES ({placeholders})
        ON CONFLICT (id) DO NOTHING
    """
    
    # Insert data into PostgreSQL
    count = 0
    for row in rows:
        try:
            await pg_conn.execute(insert_sql, *row)
            count += 1
        except Exception as e:
            logger.error(f"Error inserting row: {e}")
            continue
    
    logger.info(f"Migrated {count}/{len(rows)} rows from {table_name}")


async def main():
    """Main migration function."""
    # Parse PostgreSQL connection string
    db_url = settings.DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
    
    # Connect to SQLite
    sqlite_conn = sqlite3.connect("resume_builder.db")
    
    # Connect to PostgreSQL
    pg_conn = await asyncpg.connect(db_url)
    
    try:
        logger.info("Starting migration...")
        
        # Migrate tables in dependency order
        tables = [
            "resumes",
            "job_descriptions",
            "job_analyses",
            "generation_runs",
            "generated_sections",
            "resume_chunks",
            "evaluation_scores",
        ]
        
        for table in tables:
            try:
                await migrate_table(sqlite_conn, pg_conn, table)
            except Exception as e:
                logger.error(f"Error migrating table {table}: {e}")
                continue
        
        logger.info("Migration completed successfully!")
    
    finally:
        sqlite_conn.close()
        await pg_conn.close()


if __name__ == "__main__":
    asyncio.run(main())
