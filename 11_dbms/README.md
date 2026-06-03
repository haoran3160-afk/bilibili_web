# DBMS Dataset and MySQL Schema

This folder contains the normalized database layer for the COMP3013 project.

## Files

- `sql/schema.sql`: MySQL 8 schema with 12 normalized tables, primary keys, foreign keys, indexes, and favorite triggers.
- `sql/load_csv_template.sql`: Template for importing generated CSV files with `LOAD DATA LOCAL INFILE`.
- `build_relational_dataset.py`: Converts existing real Bilibili JSON/CSV data into relational CSV tables and generates realistic workload data.
- `generated_csv/`: Generated CSV files matching the MySQL tables.

## Generate CSV Files

From the project root:

```bash
python3 11_dbms/build_relational_dataset.py
```

Default output scale:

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

The video, uploader, category, week, and weekly ranking records come from the
real project data. User behavior tables and historical statistics are generated
from the real video distribution to satisfy the course scale requirement and to
support performance testing.

## Import Into MySQL

```bash
mysql -u root -p < 11_dbms/sql/schema.sql
```

Then edit `sql/load_csv_template.sql` and replace:

```text
/ABS/PATH/TO/database
```

with the absolute path to this project folder. Then run:

```bash
mysql --local-infile=1 -u root -p bilibili_dbms < 11_dbms/sql/load_csv_template.sql
```
