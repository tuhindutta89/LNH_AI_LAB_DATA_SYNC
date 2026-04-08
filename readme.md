
# fabric_pg_data_sync

Lightweight script to perform chunked, validated data syncs from an Azure AD-protected MSSQL server into PostgreSQL.

**What it does**
- Streams tables from MSSQL to PostgreSQL in configurable chunks to avoid memory spikes.
- Truncates the target PostgreSQL table, copies data using PostgreSQL COPY (CSV), and validates row counts.
- Supports Azure AD (Client Secret) authentication for the source MSSQL database.

**Files**
- `fabric_pg_data_sync.py` — main sync script (edit configuration constants at top of file).
- `requirements.txt` — Python dependencies.

**Requirements**
- Python 3.8+
- ODBC Driver 17 or 18 for SQL Server installed on the host
- PostgreSQL server accessible from the host

Install dependencies:

```bash
pip install -r requirements.txt
```

Configuration
-------------
The script is configured via environment variables (you can place them in a `.env` file used by `python-dotenv`) and a small set of constants near the top of `fabric_pg_data_sync.py`.

Required environment variables
- `TENANT_ID` — Azure AD tenant id
- `CLIENT_ID` — Azure AD client id
- `CLIENT_SECRET` — Azure AD client secret
- `MSSQL_SERVER` — MSSQL server hostname (or server\instance)
- `MSSQL_DATABASE` — MSSQL database name
- `POSTGRES_HOST` — Postgres host
- `POSTGRES_DB` — Postgres database name
- `POSTGRES_USER` — Postgres username
- `POSTGRES_PASSWORD` — Postgres password

Script-level configuration (in `fabric_pg_data_sync.py`)
- `CHUNK_SIZE` — number of rows per chunk (default 50000)
- `TABLE_MAPPING` — mapping dict of source MSSQL table name → target Postgres table name
- `CLEAN_NULL_STRING_TABLES` — set of MSSQL tables where the string "NULL" should be replaced with empty string
- `MSSQL_SCHEMA` / `POSTGRES_SCHEMA` — schema names used for source and target

Usage
-----
1. Populate environment variables (or create a `.env` file in the project root).
2. Ensure ODBC driver is installed and accessible to `pyodbc`.
3. Run the script:

```bash
python fabric_pg_data_sync.py
```

Behavior & Safety notes
- The script truncates each target Postgres table before loading.
- After loading, it verifies the loaded row count matches the source MSSQL count and raises an error on mismatch.
- Logs are written to `./log_dir` with a timestamped filename. Console output is also provided.
- The script uses Azure AD token-based auth to connect to MSSQL via `pyodbc` (requires valid AAD app and permissions).

Troubleshooting
- ODBC driver not found: install Microsoft ODBC Driver 17 or 18 for SQL Server.
- AAD token errors: verify `TENANT_ID`, `CLIENT_ID`, `CLIENT_SECRET`, and that the app has access to the database.
- Connection/network errors: confirm hostnames, ports, firewall rules, and credentials for both MSSQL and Postgres.

Development
-----------
- Edit the `TABLE_MAPPING` and `CHUNK_SIZE` values directly in `fabric_pg_data_sync.py` to tune behavior.
- Add tables to `CLEAN_NULL_STRING_TABLES` when the source contains the literal string `NULL` that should be treated as empty.

License & Contributing
----------------------
This repository does not include an explicit license. If you plan to share or publish, add a LICENSE file. Contributions welcome — open an issue or submit a PR with changes and tests.

If you want, I can:
- add a sample `.env.example` file
- add a CLI wrapper to pass table mappings or chunk size at runtime
