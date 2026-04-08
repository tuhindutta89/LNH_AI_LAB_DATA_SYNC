# ============================================================
# MSSQL → PostgreSQL CHUNKED Direct Sync with Validation
# ============================================================

import os
import io
import pandas as pd
import psycopg2
from sqlalchemy import create_engine, text
from urllib.parse import quote_plus
import struct
from azure.identity import ClientSecretCredential
import pyodbc
import logging
from datetime import datetime
import json
from dotenv import load_dotenv
load_dotenv()

# ============================================================
# LOGGING CONFIGURATION
# ============================================================

handlers_list = [logging.StreamHandler()] 

log_file = None
is_local = os.getenv("IS_LOCAL_ENV", "false").lower() == "true"
LOG_DIR = os.getenv("LOG_DIR")

if is_local or LOG_DIR:
    if not LOG_DIR:
        LOG_DIR = "./log_dir"
    os.makedirs(LOG_DIR, exist_ok=True)
    log_file = os.path.join(
        LOG_DIR,
        f"mssql_to_postgres_chunked_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
    )
    handlers_list.append(logging.FileHandler(log_file, encoding="utf-8"))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=handlers_list
)

logger = logging.getLogger(__name__)


# ============================================================
# CONFIGURATION
# ============================================================

CONFIG_FILE = "config.json"

try:
    with open(CONFIG_FILE, "r") as f:
        config = json.load(f)
        logger.info(f"Loaded configuration from {CONFIG_FILE}")
except FileNotFoundError:
    logger.error(f"Configuration file {CONFIG_FILE} not found!")
    raise

# Set variables from config with fallbacks or environment overrides if needed
MSSQL_SCHEMA = os.getenv("MSSQL_SCHEMA", config.get("mssql_schema", "dbo"))
POSTGRES_SCHEMA = os.getenv("POSTGRES_SCHEMA", config.get("postgres_schema", "dbo"))
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", config.get("chunk_size", 50000)))

# Load Mappings
TABLE_MAPPING = config.get("table_mappings", {})
if not TABLE_MAPPING:
    raise ValueError("Table mapping is empty in config.json")

# Load Clean List (Convert list to set for faster lookup)
CLEAN_NULL_STRING_TABLES = set(config.get("clean_null_string_tables", []))


# ============================================================
# MSSQL CONNECTION (AAD)
# ============================================================

tenant_id = os.getenv("TENANT_ID")
client_id = os.getenv("CLIENT_ID")
client_secret = os.getenv("CLIENT_SECRET")

mssql_server = os.getenv("MSSQL_SERVER")
mssql_database = os.getenv("MSSQL_DATABASE")

driver = next(
    d for d in pyodbc.drivers()
    if d in ["ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server"]
)

credential = ClientSecretCredential(
    tenant_id=tenant_id,
    client_id=client_id,
    client_secret=client_secret
)

token = credential.get_token("https://database.windows.net/.default").token
token_bytes = token.encode("utf-16-le")
token_struct = struct.pack(f"<I{len(token_bytes)}s", len(token_bytes), token_bytes)

mssql_conn_str = (
    f"DRIVER={{{driver}}};"
    f"SERVER={mssql_server};"
    f"DATABASE={mssql_database};"
    "Encrypt=yes;TrustServerCertificate=no;"
)

engine_mssql = create_engine(
    f"mssql+pyodbc:///?odbc_connect={quote_plus(mssql_conn_str)}",
    connect_args={"attrs_before": {1256: token_struct}}
)

# ============================================================
# POSTGRES CONNECTION
# ============================================================

pg_conn = psycopg2.connect(
    host=os.getenv("POSTGRES_HOST"),
    dbname=os.getenv("POSTGRES_DB"),
    user=os.getenv("POSTGRES_USER"),
    password=os.getenv("POSTGRES_PASSWORD"),
    port=5432
)
pg_conn.autocommit = True

# ============================================================
# HELPER FUNCTIONS
# ============================================================

def get_mssql_row_count(table):
    sql = f"SELECT COUNT(*) FROM {MSSQL_SCHEMA}.{table}"
    with engine_mssql.connect() as conn:
        return conn.execute(text(sql)).scalar()

def get_postgres_row_count(table):
    with pg_conn.cursor() as cur:
        cur.execute(f"SELECT COUNT(*) FROM {POSTGRES_SCHEMA}.{table}")
        return cur.fetchone()[0]

def truncate_postgres_table(table):
    with pg_conn.cursor() as cur:
        cur.execute(f"TRUNCATE TABLE {POSTGRES_SCHEMA}.{table};")

def stream_mssql_to_postgres_chunked(mssql_table, pg_table):
    """
    Streams MSSQL table into PostgreSQL using chunked COPY.
    Returns total rows loaded.
    """
    logger.info(f"Starting chunked load for table {mssql_table}")

    sql = f"SELECT * FROM {MSSQL_SCHEMA}.{mssql_table}"
    total_loaded = 0
    chunk_num = 0

    for chunk_df in pd.read_sql(sql, engine_mssql, chunksize=CHUNK_SIZE):
        chunk_num += 1
        chunk_rows = len(chunk_df)

        if mssql_table in CLEAN_NULL_STRING_TABLES:
            chunk_df = chunk_df.replace("NULL", "")

        buffer = io.StringIO()
        chunk_df.to_csv(buffer, index=False, header=True)
        buffer.seek(0)

        with pg_conn.cursor() as cur:
            cur.copy_expert(
                f"""
                COPY {POSTGRES_SCHEMA}.{pg_table}
                FROM STDIN WITH CSV HEADER
                """,
                buffer
            )

        total_loaded += chunk_rows
        logger.info(
            f"Chunk {chunk_num} loaded for {pg_table} "
            f"({chunk_rows} rows, total={total_loaded})"
        )

    return total_loaded

# ============================================================
# MAIN EXECUTION
# ============================================================

logger.info("Starting MSSQL -> PostgreSQL CHUNKED sync job")

for mssql_table, pg_table in TABLE_MAPPING.items():
    logger.info(f"Processing table: {mssql_table} -> {pg_table}")

    try:
        mssql_count = get_mssql_row_count(mssql_table)
        logger.info(f"MSSQL row count for {mssql_table}: {mssql_count}")

        logger.info(f"Truncating PostgreSQL table: {pg_table}")
        truncate_postgres_table(pg_table)

        loaded_count = stream_mssql_to_postgres_chunked(
            mssql_table, pg_table
        )

        logger.info(f"Total rows loaded into {pg_table}: {loaded_count}")

        if loaded_count != mssql_count:
            raise RuntimeError(
                f"Load mismatch for {pg_table}: "
                f"MSSQL={mssql_count}, Loaded={loaded_count}"
            )

        pg_count = get_postgres_row_count(pg_table)
        logger.info(f"PostgreSQL row count for {pg_table}: {pg_count}")

        if pg_count != mssql_count:
            raise RuntimeError(
                f"ROW COUNT MISMATCH for {pg_table}: "
                f"MSSQL={mssql_count}, Postgres={pg_count}"
            )

        logger.info(f"Validation passed for table: {pg_table}")

    except Exception:
        logger.exception(f"FAILED processing table {mssql_table}")
        raise

# ============================================================
# CLEANUP
# ============================================================

logger.info("Closing database connections")
pg_conn.close()
engine_mssql.dispose()

logger.info("MSSQL -> PostgreSQL CHUNKED sync completed successfully")
if log_file:
    logger.info(f"Log file written to: {log_file}")
else:
    logger.info("No file log was created (running in non-local environment)")