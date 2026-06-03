# Bilibili Weekly Video Analytics and Management System

This repository contains a database management system course project for COMP3013. The project builds a weekly Bilibili video analytics platform around a normalized MySQL database, generated relational datasets, and a Flask-based management web application.

The repository is organized as a reproducible academic project and portfolio demo. It focuses on database schema design, data transformation, SQL constraints, trigger-based business logic, analytics workflows, and a practical web interface for querying and managing video ranking data.

## Project Overview

The system models weekly Bilibili video rankings and related user behavior. It supports:

- video search, detail pages, ranking views, and category-based browsing
- uploader, category, tag, weekly ranking, and video statistics analysis
- user registration, login, favorites, comments, and admin management flows
- MySQL schema setup with primary keys, foreign keys, unique constraints, indexes, and triggers
- CSV-based database import for reproducible local deployment
- offline analytics and visualization assets for course presentation

## Architecture

```text
Raw / crawled data
        |
        v
Preprocessing and cleaning scripts
        |
        v
Relational CSV generation
        |
        v
MySQL schema + CSV import
        |
        v
Flask web application
        |
        v
Search, ranking, statistics, user actions, and admin views
```

Core modules:

| Path | Purpose |
|---|---|
| `01_crawler/` | Data collection scripts used during the course project. |
| `03_preprocess/` | Data preprocessing and cleaning utilities. |
| `05_hadoop_scripts/` | Hadoop-oriented processing scripts for batch analysis. |
| `06_spark_analysis/` | Spark analysis scripts. |
| `07_extra_analysis/` | Additional exploratory analysis. |
| `09_visualization/` | Generated visualization pages and chart assets. |
| `10_web_app/` | Flask web application, templates, static assets, and database access code. |
| `11_dbms/` | MySQL schema, generated relational CSV tables, and dataset builder. |
| `scripts/` | Cross-platform setup helpers for environment checks, SQL generation, and web startup. |
| `run_scripts/` | Teammate-friendly Windows and macOS entry scripts. |
| `docs/` | ER diagrams, final report, and presentation materials. |

## Database Design

The MySQL layer contains 12 normalized tables:

```text
users, uploaders, categories, videos, weeks, weekly_rankings,
video_statistics, tags, video_tags, favorites, comments, admin_logs
```

Main design points:

- `videos` is the central entity connected to uploaders, categories, tags, weekly rankings, statistics, comments, and favorites.
- `weekly_rankings`, `video_tags`, and `favorites` model many-to-many relationships through association tables.
- `video_statistics` stores historical metric snapshots for each video.
- Unique constraints protect natural keys such as `bvid`, `username`, `email`, `category_name`, and `tag_name`.
- Composite constraints enforce ranking and interaction integrity, including `(week_id, rank_position)`, `(week_id, video_id)`, `(video_id, record_date)`, and `(user_id, video_id)`.
- Triggers update the latest `video_statistics.favorite_count` when a favorite is inserted or deleted.

ER diagrams and schema visuals are available in `docs/er_diagram/`.

## Dataset

The reproducible relational dataset is stored in `11_dbms/generated_csv/`.

Approximate table scale:

| Table | Rows |
|---|---:|
| users | 20,000 |
| uploaders | 3,240 |
| categories | 106 |
| videos | 8,632 |
| weeks | 247 |
| weekly_rankings | 8,671 |
| video_statistics | 51,792 |
| tags | 500 |
| video_tags | 86,320 |
| favorites | 100,000 |
| comments | 80,000 |
| admin_logs | 10,000 |

The repository does not track local runtime databases, credentials, virtual environments, or MySQL data directories.

## Quick Start

### Requirements

- Python 3.10 or 3.11
- MySQL 8.x or 9.x
- MySQL command-line client with `LOCAL INFILE` support

### 1. Install Python dependencies

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

On macOS or Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure database credentials

Copy the example environment file:

```bash
copy .env.example .env
```

On macOS or Linux:

```bash
cp .env.example .env
```

Edit `.env` and set your local MySQL password:

```text
BILIBILI_DB_HOST=127.0.0.1
BILIBILI_DB_PORT=3306
BILIBILI_DB_USER=root
BILIBILI_DB_PASSWORD=your_mysql_password
BILIBILI_DB_NAME=bilibili_dbms
BILIBILI_SECRET_KEY=change-this-local-secret
```

### 3. Import the MySQL database

Windows:

```bat
run_scripts\windows_setup_db.bat
```

macOS or Linux:

```bash
./run_scripts/mac_setup_db.sh
```

The setup script recreates the database, generates a local `LOAD DATA` SQL file with the correct absolute CSV paths, imports all 12 tables, and prints row counts.

### 4. Start the web application

Windows:

```bat
run_scripts\windows_run_web.bat
```

macOS or Linux:

```bash
./run_scripts/mac_run_web.sh
```

Open:

```text
http://127.0.0.1:5001
```

Demo admin account:

```text
username: admin_00001
password: bilibili-admin_00001-demo
```

More detailed setup notes are in `docs/RUN_GUIDE.md`.

## Course Deliverables

- Final report: `docs/presentation/COMP3013_Group20_Final_Report.pdf`
- Presentation deck: `docs/presentation/Group20.pptx`
- ER diagrams: `docs/er_diagram/`

## Notes

This is a school course project and portfolio demonstration. The code and data are intended for local academic evaluation and technical review. Do not use the demo credentials or default development secret in production.
