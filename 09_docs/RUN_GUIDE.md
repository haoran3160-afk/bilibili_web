# Run Guide

This guide explains how to run the final MySQL + Flask version of the Bilibili Weekly Video Analytics and Management System.

## Requirements

- Python 3.10 or 3.11
- MySQL 8.x or 9.x
- `mysql` command-line client

The setup scripts use `LOAD DATA LOCAL INFILE`, so MySQL must allow local file import.

## Environment Setup

From the project root:

```bat
copy .env.example .env
```

Edit `.env`:

```text
BILIBILI_DB_HOST=127.0.0.1
BILIBILI_DB_PORT=3306
BILIBILI_DB_USER=root
BILIBILI_DB_PASSWORD=your_mysql_password
BILIBILI_DB_NAME=bilibili_dbms
BILIBILI_SECRET_KEY=change-this-local-secret
```

Create a Python environment:

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Windows Commands

Check environment:

```bat
run_scripts\windows_check_env.bat
```

Import database:

```bat
run_scripts\windows_setup_db.bat
```

Start web app:

```bat
run_scripts\windows_run_web.bat
```

## macOS / Linux Commands

Check environment:

```bash
./run_scripts/mac_check_env.sh
```

Import database:

```bash
./run_scripts/mac_setup_db.sh
```

Start web app:

```bash
./run_scripts/mac_run_web.sh
```

## Database Import Behavior

`windows_setup_db.bat` and `mac_setup_db.sh` recreate the `bilibili_dbms` database. They should be used for first-time setup or reset only.

The setup flow is:

1. Run `08_dbms/sql/schema.sql`.
2. Generate `08_dbms/sql/load_csv_auto.sql` for the current local path.
3. Import CSV files from `08_dbms/generated_csv/`.
4. Run row-count verification.

`load_csv_auto.sql` is intentionally not tracked because it contains machine-specific absolute paths.

## Common Problems

### MySQL client not found

Install MySQL Server or add the MySQL `bin` directory to PATH.

### Access denied for user root

Check `BILIBILI_DB_PASSWORD` in `.env`.

### Loading local data is disabled

Run this in MySQL:

```sql
SET GLOBAL local_infile = 1;
```

Then rerun the setup script.

### Port 5001 is already in use

Stop the previous Flask process or change the port in the run script.
