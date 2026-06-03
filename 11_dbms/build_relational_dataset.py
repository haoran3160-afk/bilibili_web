"""
Build normalized CSV files for the COMP3013 DBMS project.

The script uses real Bilibili weekly JSON / cleaned CSV data as the seed data,
then generates realistic workload tables such as users, favorites, comments,
admin logs, historical statistics, and video-tag links.

Output files are written to 11_dbms/generated_csv by default and match the
tables in 11_dbms/sql/schema.sql.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import re
from collections import Counter, OrderedDict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RAW_DIRS = [ROOT / "00_raw_data" / "data", ROOT / "02_data_new"]
DEFAULT_CLEANED_CSV = ROOT / "04_cleaned" / "bilibili_all.csv"
DEFAULT_OUTPUT_DIR = ROOT / "11_dbms" / "generated_csv"

COMMENT_TEMPLATES = [
    "这个视频信息量很大，值得收藏。",
    "标题很吸引人，内容也比较完整。",
    "这个 UP 主的作品质量一直很稳定。",
    "数据表现很好，适合放进热门视频分析。",
    "看完之后理解了为什么能上每周必看。",
    "互动数据很高，说明观众反馈不错。",
    "这个分区最近热度确实很高。",
    "内容节奏不错，推荐给同学一起看。",
    "适合作为案例分析视频传播效果。",
    "这个选题很有代表性。",
]

GENERIC_TAGS = [
    "热门", "每周必看", "高互动", "高播放", "推荐", "原创", "剪辑", "教程", "生活",
    "校园", "娱乐", "知识", "游戏", "音乐", "动画", "影视", "科技", "美食", "旅行", "运动",
]

KEYWORD_TAGS = [
    "B站", "挑战", "合集", "评测", "解说", "攻略", "翻唱", "舞蹈", "VLOG", "手工",
    "学习", "考试", "科普", "纪录片", "剧情", "搞笑", "二创", "直播", "动画", "毕业",
    "大学", "校园", "美食", "游戏", "音乐", "电影", "综艺", "体育", "旅行", "实验",
]


def clean_text(value: Any, max_len: int | None = None) -> str:
    if value is None:
        text = ""
    else:
        text = str(value)
    text = text.replace("\t", " ").replace("\n", " ").replace("\r", " ").strip()
    if max_len is not None:
        text = text[:max_len]
    return text


def from_ts(value: Any, fallback: datetime | None = None) -> datetime:
    try:
        return datetime.fromtimestamp(int(value))
    except (TypeError, ValueError, OSError):
        return fallback or datetime(2024, 1, 1, 12, 0, 0)


def dt(value: datetime) -> str:
    return value.strftime("%Y-%m-%d %H:%M:%S")


def date_only(value: datetime) -> str:
    return value.strftime("%Y-%m-%d")


def stable_int(text: str, modulo: int) -> int:
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return int(digest[:12], 16) % modulo


def load_json_files(raw_dirs: list[Path]) -> list[dict[str, Any]]:
    files: list[Path] = []
    for raw_dir in raw_dirs:
        if raw_dir.exists():
            files.extend(sorted(raw_dir.glob("week_*.json")))

    snapshots = []
    for path in files:
        try:
            with path.open("r", encoding="utf-8") as f:
                payload = json.load(f)
        except (json.JSONDecodeError, OSError):
            continue
        data = payload.get("data", {})
        config = data.get("config", {})
        videos = data.get("list", [])
        if config and isinstance(videos, list):
            snapshots.append({"path": path, "config": config, "videos": videos})
    snapshots.sort(key=lambda item: int(item["config"].get("number", 0)))
    return snapshots


def load_cleaned_csv(path: Path) -> dict[str, dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    if not path.exists():
        return rows
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            bvid = clean_text(row.get("bvid"))
            if bvid:
                rows[bvid] = row
    return rows


def stat_value(video: dict[str, Any], cleaned: dict[str, Any], name: str) -> int:
    stat = video.get("stat", {}) if video else {}
    raw = stat.get(name, cleaned.get(name, 0))
    try:
        return max(int(raw), 0)
    except (TypeError, ValueError):
        return 0


def build_core_tables(
    snapshots: list[dict[str, Any]],
    cleaned_rows: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], ...]:
    uploaders = OrderedDict()
    categories = OrderedDict()
    videos = OrderedDict()
    weeks = []
    rankings = []

    uploader_id_by_key: dict[str, int] = {}
    category_id_by_name: dict[str, int] = {}
    video_id_by_bvid: dict[str, int] = {}

    def get_uploader_id(owner: dict[str, Any], fallback_name: str) -> int:
        uid = owner.get("mid")
        name = clean_text(owner.get("name") or fallback_name or "Unknown Uploader", 120)
        key = str(uid) if uid is not None else name
        if key not in uploader_id_by_key:
            uploader_id = len(uploader_id_by_key) + 1
            uploader_id_by_key[key] = uploader_id
            follower_count = 100 + stable_int(key + name, 2_000_000)
            uploaders[uploader_id] = {
                "uploader_id": uploader_id,
                "uploader_name": name,
                "bilibili_uid": uid or "",
                "follower_count": follower_count,
                "profile_url": f"https://space.bilibili.com/{uid}" if uid else "",
                "verified_status": 1 if follower_count >= 100_000 else 0,
            }
        return uploader_id_by_key[key]

    def get_category_id(name: str) -> int:
        name = clean_text(name or "Unknown", 80)
        if name not in category_id_by_name:
            category_id = len(category_id_by_name) + 1
            category_id_by_name[name] = category_id
            categories[category_id] = {
                "category_id": category_id,
                "category_name": name,
                "parent_category": "",
                "description": f"Bilibili category: {name}",
            }
        return category_id_by_name[name]

    for snapshot in snapshots:
        config = snapshot["config"]
        week_number = int(config.get("number") or config.get("id") or len(weeks) + 1)
        start = from_ts(config.get("stime"))
        end = from_ts(config.get("etime"), start + timedelta(days=6))
        week_id = len(weeks) + 1
        weeks.append({
            "week_id": week_id,
            "year": start.year,
            "week_number": week_number,
            "start_date": date_only(start),
            "end_date": date_only(end),
            "subject": clean_text(config.get("subject"), 120),
        })

        for position, item in enumerate(snapshot["videos"], start=1):
            bvid = clean_text(item.get("bvid"))
            if not bvid:
                continue
            cleaned = cleaned_rows.get(bvid, {})
            owner = item.get("owner", {}) if isinstance(item.get("owner"), dict) else {}
            uploader_id = get_uploader_id(owner, cleaned.get("up", ""))
            category_id = get_category_id(item.get("tname") or cleaned.get("tname") or "Unknown")

            if bvid not in video_id_by_bvid:
                video_id = len(video_id_by_bvid) + 1
                video_id_by_bvid[bvid] = video_id
                publish_time = from_ts(item.get("pubdate"))
                aid = item.get("aid") or ""
                videos[video_id] = {
                    "video_id": video_id,
                    "bvid": bvid,
                    "aid": aid,
                    "title": clean_text(item.get("title") or cleaned.get("title"), 255),
                    "description": clean_text(item.get("desc") or cleaned.get("desc")),
                    "publish_time": dt(publish_time),
                    "duration": int(item.get("duration") or 0),
                    "category_id": category_id,
                    "uploader_id": uploader_id,
                    "video_url": f"https://www.bilibili.com/video/{bvid}",
                    "cover_url": clean_text(item.get("pic") or cleaned.get("pic"), 255),
                    "_view": stat_value(item, cleaned, "view"),
                    "_like": stat_value(item, cleaned, "like"),
                    "_coin": stat_value(item, cleaned, "coin"),
                    "_favorite": stat_value(item, cleaned, "favorite"),
                    "_share": stat_value(item, cleaned, "share"),
                    "_comment": stat_value(item, cleaned, "reply"),
                    "_danmaku": stat_value(item, cleaned, "danmaku"),
                    "_tname": clean_text(item.get("tname") or cleaned.get("tname")),
                }

            reason_obj = item.get("rcmd_reason", "")
            reason = reason_obj.get("content", "") if isinstance(reason_obj, dict) else reason_obj
            rankings.append({
                "ranking_id": len(rankings) + 1,
                "week_id": week_id,
                "video_id": video_id_by_bvid[bvid],
                "rank_position": position,
                "reason": clean_text(reason, 500),
                "selected_time": dt(end),
            })

    for bvid, cleaned in cleaned_rows.items():
        if bvid in video_id_by_bvid:
            continue
        uploader_id = get_uploader_id({}, cleaned.get("up", "Unknown Uploader"))
        category_id = get_category_id(cleaned.get("tname") or "Unknown")
        video_id = len(video_id_by_bvid) + 1
        video_id_by_bvid[bvid] = video_id
        publish_time = datetime.strptime(cleaned.get("time") or "2024-01-01", "%Y-%m-%d")
        videos[video_id] = {
            "video_id": video_id,
            "bvid": bvid,
            "aid": "",
            "title": clean_text(cleaned.get("title"), 255),
            "description": clean_text(cleaned.get("desc")),
            "publish_time": dt(publish_time),
            "duration": 0,
            "category_id": category_id,
            "uploader_id": uploader_id,
            "video_url": f"https://www.bilibili.com/video/{bvid}",
            "cover_url": clean_text(cleaned.get("pic"), 255),
            "_view": stat_value({}, cleaned, "view"),
            "_like": stat_value({}, cleaned, "like"),
            "_coin": stat_value({}, cleaned, "coin"),
            "_favorite": stat_value({}, cleaned, "favorite"),
            "_share": stat_value({}, cleaned, "share"),
            "_comment": stat_value({}, cleaned, "reply"),
            "_danmaku": stat_value({}, cleaned, "danmaku"),
            "_tname": clean_text(cleaned.get("tname")),
        }

    return (
        list(uploaders.values()),
        list(categories.values()),
        list(videos.values()),
        weeks,
        rankings,
    )


def build_users(count: int, admin_count: int, rng: random.Random) -> list[dict[str, Any]]:
    users = []
    start = datetime(2021, 1, 1, 9, 0, 0)
    for user_id in range(1, count + 1):
        is_admin = user_id <= admin_count
        username = f"{'admin' if is_admin else 'user'}_{user_id:05d}"
        users.append({
            "user_id": user_id,
            "username": username,
            "password_hash": hashlib.sha256(f"bilibili-{username}-demo".encode()).hexdigest(),
            "email": f"{username}@example.com",
            "role": "admin" if is_admin else "user",
            "registration_date": dt(start + timedelta(minutes=rng.randint(0, 1_800_000))),
            "status": "disabled" if (not is_admin and user_id % 97 == 0) else "active",
        })
    return users


def build_statistics(videos: list[dict[str, Any]], snapshots_per_video: int) -> list[dict[str, Any]]:
    rows = []
    stat_id = 1
    for video in videos:
        publish = datetime.strptime(video["publish_time"], "%Y-%m-%d %H:%M:%S")
        final_values = {
            "view_count": video["_view"],
            "like_count": video["_like"],
            "coin_count": video["_coin"],
            "favorite_count": video["_favorite"],
            "share_count": video["_share"],
            "comment_count": video["_comment"],
            "danmaku_count": video["_danmaku"],
        }
        for idx in range(snapshots_per_video):
            ratio = (idx + 1) / snapshots_per_video
            growth = ratio ** 1.65
            record_date = publish + timedelta(days=idx * 7 + 1)
            row = {
                "stat_id": stat_id,
                "video_id": video["video_id"],
                "record_date": dt(record_date),
            }
            for key, value in final_values.items():
                row[key] = max(int(value * growth), 0)
            rows.append(row)
            stat_id += 1
    return rows


def extract_tags(
    videos: list[dict[str, Any]],
    target_links: int,
    max_tags: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    tag_names = OrderedDict()
    video_to_names: dict[int, list[str]] = {}

    def add_tag(name: str) -> None:
        name = clean_text(name, 80)
        if name and name not in tag_names and len(tag_names) < max_tags:
            tag_names[name] = len(tag_names) + 1

    for name in GENERIC_TAGS + KEYWORD_TAGS:
        add_tag(name)

    for video in videos:
        names = OrderedDict()
        category_name = clean_text(video.get("_tname") or "Unknown")
        if category_name:
            add_tag(category_name)
            if category_name in tag_names:
                names[category_name] = None
        text = f"{video.get('title', '')} {video.get('description', '')}"
        for keyword in KEYWORD_TAGS:
            if keyword.lower() in text.lower():
                add_tag(keyword)
                if keyword in tag_names:
                    names[keyword] = None
        chinese_words = re.findall(r"[\u4e00-\u9fff]{2,6}", text)
        for word, _ in Counter(chinese_words).most_common(4):
            add_tag(word)
            if word in tag_names:
                names[word] = None
        video_to_names[video["video_id"]] = list(names.keys())

    all_names = list(tag_names.keys())
    target_per_video = max(3, min(12, target_links // max(len(videos), 1)))
    links = []
    seen = set()
    for video in videos:
        names = list(video_to_names[video["video_id"]])
        cursor = stable_int(video["bvid"], len(all_names))
        while len(names) < target_per_video:
            candidate = all_names[(cursor + len(names) * 7) % len(all_names)]
            if candidate not in names:
                names.append(candidate)
            else:
                cursor += 1
        for name in names[:target_per_video]:
            key = (video["video_id"], tag_names[name])
            if key not in seen:
                seen.add(key)
                links.append({"video_id": key[0], "tag_id": key[1]})

    tags = [
        {"tag_id": tag_id, "tag_name": name, "description": f"Video tag: {name}"}
        for name, tag_id in tag_names.items()
    ]
    return tags, links


def build_favorites(count: int, user_count: int, videos: list[dict[str, Any]], rng: random.Random) -> list[dict[str, Any]]:
    rows = []
    seen = set()
    video_ids = [v["video_id"] for v in videos]
    weights = [max(v["_view"], 1) ** 0.35 for v in videos]
    start = datetime(2022, 1, 1, 8, 0, 0)
    while len(rows) < count:
        user_id = rng.randint(1, user_count)
        video_id = rng.choices(video_ids, weights=weights, k=1)[0]
        key = (user_id, video_id)
        if key in seen:
            continue
        seen.add(key)
        rows.append({
            "favorite_id": len(rows) + 1,
            "user_id": user_id,
            "video_id": video_id,
            "favorite_time": dt(start + timedelta(minutes=rng.randint(0, 2_200_000))),
        })
    return rows


def build_comments(count: int, user_count: int, videos: list[dict[str, Any]], rng: random.Random) -> list[dict[str, Any]]:
    rows = []
    video_ids = [v["video_id"] for v in videos]
    weights = [max(v["_comment"] + v["_danmaku"], 1) ** 0.4 for v in videos]
    start = datetime(2022, 1, 1, 8, 0, 0)
    for comment_id in range(1, count + 1):
        video_id = rng.choices(video_ids, weights=weights, k=1)[0]
        template = rng.choice(COMMENT_TEMPLATES)
        rows.append({
            "comment_id": comment_id,
            "video_id": video_id,
            "user_id": rng.randint(1, user_count),
            "comment_text": template,
            "comment_time": dt(start + timedelta(minutes=rng.randint(0, 2_300_000))),
            "like_count": rng.randint(0, 300),
        })
    return rows


def build_admin_logs(count: int, admin_count: int, max_video_id: int, rng: random.Random) -> list[dict[str, Any]]:
    actions = ["INSERT", "UPDATE", "DELETE", "LOGIN", "IMPORT"]
    tables = ["videos", "categories", "tags", "comments", "weekly_rankings"]
    start = datetime(2023, 1, 1, 9, 0, 0)
    rows = []
    for log_id in range(1, count + 1):
        target_table = rng.choice(tables)
        rows.append({
            "log_id": log_id,
            "admin_id": rng.randint(1, admin_count),
            "action_type": rng.choice(actions),
            "target_table": target_table,
            "target_id": rng.randint(1, max_video_id) if target_table == "videos" else rng.randint(1, 5000),
            "action_time": dt(start + timedelta(minutes=rng.randint(0, 1_600_000))),
        })
    return rows


def strip_internal_video_fields(videos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    public_fields = [
        "video_id", "bvid", "aid", "title", "description", "publish_time", "duration",
        "category_id", "uploader_id", "video_url", "cover_url",
    ]
    return [{field: video.get(field, "") for field in public_fields} for video in videos]


def write_csv(output_dir: Path, name: str, rows: list[dict[str, Any]], fields: list[str]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"{name}.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows([{field: row.get(field, "") for field in fields} for row in rows])
    display_path = path.resolve()
    try:
        display = display_path.relative_to(ROOT)
    except ValueError:
        display = display_path
    print(f"[OK] {display}: {len(rows):,} rows")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build normalized DBMS CSV files.")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--cleaned-csv", type=Path, default=DEFAULT_CLEANED_CSV)
    parser.add_argument("--users", type=int, default=20_000)
    parser.add_argument("--admins", type=int, default=10)
    parser.add_argument("--favorites", type=int, default=100_000)
    parser.add_argument("--comments", type=int, default=80_000)
    parser.add_argument("--admin-logs", type=int, default=10_000)
    parser.add_argument("--stats-per-video", type=int, default=6)
    parser.add_argument("--video-tag-links", type=int, default=90_000)
    parser.add_argument("--max-tags", type=int, default=500)
    parser.add_argument("--seed", type=int, default=3013)
    args = parser.parse_args()

    rng = random.Random(args.seed)
    snapshots = load_json_files(DEFAULT_RAW_DIRS)
    cleaned_rows = load_cleaned_csv(args.cleaned_csv)
    if not snapshots and not cleaned_rows:
        raise SystemExit("No source data found. Check raw JSON directories and cleaned CSV path.")

    uploaders, categories, videos, weeks, rankings = build_core_tables(snapshots, cleaned_rows)
    users = build_users(args.users, args.admins, rng)
    statistics = build_statistics(videos, args.stats_per_video)
    tags, video_tags = extract_tags(videos, args.video_tag_links, args.max_tags)
    favorites = build_favorites(args.favorites, args.users, videos, rng)
    comments = build_comments(args.comments, args.users, videos, rng)
    admin_logs = build_admin_logs(args.admin_logs, args.admins, len(videos), rng)

    output_dir = args.output_dir.resolve()
    write_csv(output_dir, "users", users, [
        "user_id", "username", "password_hash", "email", "role", "registration_date", "status",
    ])
    write_csv(output_dir, "uploaders", uploaders, [
        "uploader_id", "uploader_name", "bilibili_uid", "follower_count", "profile_url", "verified_status",
    ])
    write_csv(output_dir, "categories", categories, [
        "category_id", "category_name", "parent_category", "description",
    ])
    write_csv(output_dir, "videos", strip_internal_video_fields(videos), [
        "video_id", "bvid", "aid", "title", "description", "publish_time", "duration",
        "category_id", "uploader_id", "video_url", "cover_url",
    ])
    write_csv(output_dir, "weeks", weeks, [
        "week_id", "year", "week_number", "start_date", "end_date", "subject",
    ])
    write_csv(output_dir, "weekly_rankings", rankings, [
        "ranking_id", "week_id", "video_id", "rank_position", "reason", "selected_time",
    ])
    write_csv(output_dir, "video_statistics", statistics, [
        "stat_id", "video_id", "view_count", "like_count", "coin_count", "favorite_count",
        "share_count", "comment_count", "danmaku_count", "record_date",
    ])
    write_csv(output_dir, "tags", tags, ["tag_id", "tag_name", "description"])
    write_csv(output_dir, "video_tags", video_tags, ["video_id", "tag_id"])
    write_csv(output_dir, "favorites", favorites, ["favorite_id", "user_id", "video_id", "favorite_time"])
    write_csv(output_dir, "comments", comments, [
        "comment_id", "video_id", "user_id", "comment_text", "comment_time", "like_count",
    ])
    write_csv(output_dir, "admin_logs", admin_logs, [
        "log_id", "admin_id", "action_type", "target_table", "target_id", "action_time",
    ])

    print("\nImport order:")
    print("users -> uploaders -> categories -> videos -> weeks -> weekly_rankings")
    print("video_statistics -> tags -> video_tags -> favorites -> comments -> admin_logs")


if __name__ == "__main__":
    main()
