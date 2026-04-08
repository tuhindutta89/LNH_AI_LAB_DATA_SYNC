import os
import psycopg2
import json
from collections import defaultdict
from dotenv import load_dotenv
load_dotenv()

TYPE_MAP = {
    "character varying": "varchar",
    "character": "char",
    "text": "text",
    "integer": "int",
    "bigint": "bigint",
    "smallint": "smallint",
    "numeric": "numeric",
    "date": "date",
    "timestamp without time zone": "timestamp",
    "timestamp with time zone": "timestamptz",
    "boolean": "boolean"
}

query = """
SELECT
    c.table_schema,
    c.table_name,
    c.column_name,
    c.data_type
FROM information_schema.columns c
WHERE c.table_schema = 'dbo'
  AND c.table_name IN ('dim_customer_partner_list')
ORDER BY c.table_name, c.ordinal_position;
"""

pg_conn = psycopg2.connect(
    host=os.getenv("POSTGRES_HOST"),
    dbname=os.getenv("POSTGRES_DB"),
    user=os.getenv("POSTGRES_USER"),
    password=os.getenv("POSTGRES_PASSWORD"),
    port=5432
)
pg_conn.autocommit = True

with pg_conn.cursor() as cur:
    cur.execute(query)
    rows = cur.fetchall()

metadata = {
    "tables": defaultdict(lambda: {"columns": []})
}

for schema, table, column, dtype in rows:
    key = f"{schema}.{table}"
    metadata["tables"][key]["columns"].append({
        "name": column,
        "type": TYPE_MAP.get(dtype, dtype)
    })

metadata["tables"] = dict(metadata["tables"])

json_payload = json.dumps(metadata, indent=2)
print(json_payload)
