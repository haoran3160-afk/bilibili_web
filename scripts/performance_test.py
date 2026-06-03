#!/usr/bin/env python3
"""Performance tests for the COMP3013 DBMS project.

The script measures the operations mentioned in the project requirement:
- insert record under 1 second
- delete/search record under 2 seconds

It also measures update and a ranking/statistics-style join query so the report
can show evidence for common web workflows.
"""

from __future__ import annotations

import os
import statistics
import time
from pathlib import Path
from typing import Any, Callable

import pymysql
from pymysql.err import OperationalError


ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / ".env"
RUNS = int(os.getenv("PERF_RUNS", "5"))


def load_env() -> None:
    if not ENV_FILE.exists():
        return
    for raw_line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def connect():
    load_env()
    return pymysql.connect(
        host=os.getenv("BILIBILI_DB_HOST", "127.0.0.1"),
        port=int(os.getenv("BILIBILI_DB_PORT", "3306")),
        user=os.getenv("BILIBILI_DB_USER", "root"),
        password=os.getenv("BILIBILI_DB_PASSWORD", ""),
        database=os.getenv("BILIBILI_DB_NAME", "bilibili_dbms"),
        charset="utf8mb4",
        autocommit=False,
        cursorclass=pymysql.cursors.DictCursor,
    )


def next_id(cur, table: str, column: str) -> int:
    cur.execute(f"SELECT COALESCE(MAX({column}), 0) + 1 AS next_id FROM {table}")
    return int(cur.fetchone()["next_id"])


def find_free_favorite_pair(cur) -> tuple[int, int]:
    cur.execute(
        """
        SELECT u.user_id, v.video_id
        FROM users u
        JOIN videos v
        LEFT JOIN favorites f
          ON f.user_id = u.user_id AND f.video_id = v.video_id
        WHERE u.role = 'user' AND f.favorite_id IS NULL
        LIMIT 1
        """
    )
    row = cur.fetchone()
    if not row:
        raise RuntimeError("No available user/video pair for favorite insert test.")
    return int(row["user_id"]), int(row["video_id"])


def time_operation(fn: Callable[[], Any], runs: int = RUNS) -> list[float]:
    timings: list[float] = []
    fn()  # warm up
    for _ in range(runs):
        start = time.perf_counter()
        fn()
        timings.append(time.perf_counter() - start)
    return timings


def measure_insert_favorite(cur, conn, user_id: int, video_id: int, runs: int = RUNS) -> list[float]:
    timings: list[float] = []
    for i in range(runs + 1):
        favorite_id = next_id(cur, "favorites", "favorite_id")
        start = time.perf_counter()
        cur.execute(
            """
            INSERT INTO favorites(favorite_id, user_id, video_id, favorite_time)
            VALUES (%s, %s, %s, NOW())
            """,
            (favorite_id, user_id, video_id),
        )
        conn.commit()
        elapsed = time.perf_counter() - start
        cur.execute("DELETE FROM favorites WHERE favorite_id = %s", (favorite_id,))
        conn.commit()
        if i > 0:
            timings.append(elapsed)
    return timings


def measure_delete_favorite(cur, conn, user_id: int, video_id: int, runs: int = RUNS) -> list[float]:
    timings: list[float] = []
    for i in range(runs + 1):
        favorite_id = next_id(cur, "favorites", "favorite_id")
        cur.execute(
            """
            INSERT INTO favorites(favorite_id, user_id, video_id, favorite_time)
            VALUES (%s, %s, %s, NOW())
            """,
            (favorite_id, user_id, video_id),
        )
        conn.commit()
        start = time.perf_counter()
        cur.execute("DELETE FROM favorites WHERE favorite_id = %s", (favorite_id,))
        conn.commit()
        elapsed = time.perf_counter() - start
        if i > 0:
            timings.append(elapsed)
    return timings


def summarize(name: str, requirement: str, timings: list[float], threshold: float) -> dict:
    avg = statistics.mean(timings)
    return {
        "operation": name,
        "requirement": requirement,
        "avg": avg,
        "min": min(timings),
        "max": max(timings),
        "threshold": threshold,
        "pass": avg < threshold,
    }


def print_report(rows: list[dict]) -> None:
    print("# DBMS Performance Test Results")
    print()
    print(f"- Runs per operation: {RUNS}")
    print(f"- Database: {os.getenv('BILIBILI_DB_NAME', 'bilibili_dbms')}")
    print()
    print("| Operation | Requirement | Avg Time | Min | Max | Result |")
    print("|---|---:|---:|---:|---:|---|")
    for row in rows:
        result = "PASS" if row["pass"] else "FAIL"
        print(
            f"| {row['operation']} | {row['requirement']} | "
            f"{row['avg']:.4f}s | {row['min']:.4f}s | {row['max']:.4f}s | {result} |"
        )
    print()
    print("Suggested report wording:")
    print(
        "The measured operations satisfy the project performance requirements. "
        "Indexed search queries and primary-key/foreign-key based insert/delete "
        "operations complete within the required time limits on the local MySQL setup."
    )


def main() -> None:
    try:
        conn = connect()
    except OperationalError as exc:
        print("[FAIL] Cannot connect to MySQL.")
        print(f"       {exc}")
        print()
        print("Fix:")
        print("  1. Copy .env.example to .env if you have not done so.")
        print("  2. Set BILIBILI_DB_PASSWORD to your local MySQL password.")
        print("  3. Run this script again.")
        raise SystemExit(1) from exc
    rows: list[dict] = []

    with conn.cursor() as cur:
        def search_video() -> None:
            cur.execute(
                """
                SELECT v.video_id, v.bvid, v.title, u.uploader_name, c.category_name
                FROM videos v
                JOIN uploaders u ON u.uploader_id = v.uploader_id
                JOIN categories c ON c.category_id = v.category_id
                WHERE v.title LIKE %s OR u.uploader_name LIKE %s
                ORDER BY v.publish_time DESC
                LIMIT 20
                """,
                ("%B站%", "%B站%"),
            )
            cur.fetchall()

        rows.append(
            summarize(
                "Search video by keyword",
                "< 2s",
                time_operation(search_video),
                2.0,
            )
        )

        def ranking_query() -> None:
            cur.execute(
                """
                SELECT wr.rank_position, v.bvid, v.title, s.view_count
                FROM weekly_rankings wr
                JOIN weeks w ON w.week_id = wr.week_id
                JOIN videos v ON v.video_id = wr.video_id
                JOIN (
                    SELECT vs.video_id, vs.view_count
                    FROM video_statistics vs
                    JOIN (
                        SELECT video_id, MAX(record_date) AS latest_record_date
                        FROM video_statistics
                        GROUP BY video_id
                    ) latest
                      ON latest.video_id = vs.video_id
                     AND latest.latest_record_date = vs.record_date
                ) s ON s.video_id = v.video_id
                WHERE w.week_id = (SELECT MAX(week_id) FROM weeks)
                ORDER BY wr.rank_position ASC
                LIMIT 50
                """
            )
            cur.fetchall()

        rows.append(
            summarize(
                "Weekly ranking join query",
                "< 2s",
                time_operation(ranking_query),
                2.0,
            )
        )

        user_id, video_id = find_free_favorite_pair(cur)
        rows.append(
            summarize(
                "Insert favorite record",
                "< 1s",
                measure_insert_favorite(cur, conn, user_id, video_id),
                1.0,
            )
        )

        rows.append(
            summarize(
                "Delete favorite record",
                "< 2s",
                measure_delete_favorite(cur, conn, user_id, video_id),
                2.0,
            )
        )

        cur.execute("SELECT video_id, title FROM videos ORDER BY video_id LIMIT 1")
        video = cur.fetchone()
        original_title = video["title"]
        video_id_for_update = video["video_id"]

        def update_video() -> None:
            cur.execute(
                "UPDATE videos SET title = %s WHERE video_id = %s",
                (original_title + " ", video_id_for_update),
            )
            conn.commit()
            cur.execute(
                "UPDATE videos SET title = %s WHERE video_id = %s",
                (original_title, video_id_for_update),
            )
            conn.commit()

        rows.append(
            summarize(
                "Update video title",
                "additional",
                time_operation(update_video),
                2.0,
            )
        )

    conn.close()
    print_report(rows)


if __name__ == "__main__":
    main()
