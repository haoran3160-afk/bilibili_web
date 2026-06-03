import os
import json
import csv
import glob
import argparse
import shutil
import subprocess
from datetime import datetime

def load_and_clean(input_dir, output_txt_path, output_csv_path):
    """
    Reads raw bilibili json data, cleans it and outputs to txt and csv formats.
    """
    # Ensure output directories exist
    os.makedirs(os.path.dirname(output_txt_path), exist_ok=True)
    os.makedirs(os.path.dirname(output_csv_path), exist_ok=True)

    json_files = glob.glob(os.path.join(input_dir, "*.json"))
    
    total_json_files = len(json_files)
    total_raw_videos = 0
    cleaned_videos = 0
    
    discard_missing_fields = 0
    discard_numeric_conversion = 0
    discard_duplicate_bvid = 0
    
    bvid_set = set()
    cleaned_data = []
    
    for file_path in json_files:
        with open(file_path, 'r', encoding='utf-8') as f:
            try:
                data = json.load(f)
                video_list = data.get('data', {}).get('list', [])
                total_raw_videos += len(video_list)
                
                for video in video_list:
                    # 1. Deduplicate by bvid: a video might appear in multiple weekly lists
                    bvid = video.get('bvid')
                    if not bvid:
                        discard_missing_fields += 1
                        continue
                        
                    if bvid in bvid_set:
                        discard_duplicate_bvid += 1
                        continue
                        
                    try:
                        up = video.get('owner', {}).get('name')
                        pubdate = video.get('pubdate')
                        title = video.get('title')
                        desc = video.get('desc')
                        
                        stat = video.get('stat', {})
                        view = stat.get('view')
                        danmaku = stat.get('danmaku')
                        reply = stat.get('reply')
                        favorite = stat.get('favorite')
                        coin = stat.get('coin')
                        share = stat.get('share')
                        like = stat.get('like')
                        
                        rcmd_reason_obj = video.get('rcmd_reason', {})
                        rcmd_reason = rcmd_reason_obj.get('content', '') if isinstance(rcmd_reason_obj, dict) else ''
                        
                        tname = video.get('tname')
                        # Bilibili stores historical rank inside stat.his_rank.
                        # Fall back to top-level his_rank for compatibility with
                        # exported datasets that may already be flattened.
                        his_rank = stat.get('his_rank', video.get('his_rank', 999))
                        pic = video.get('pic')
                        
                        # 2. Check missing key fields
                        # Any video without these fields is considered incomplete and discarded
                        if pubdate is None or up is None or title is None or desc is None or tname is None or pic is None or \
                           view is None or danmaku is None or reply is None or favorite is None or coin is None or share is None or like is None:
                            discard_missing_fields += 1
                            continue
                            
                        # Format pubdate to YYYY-MM-DD
                        time_str = datetime.fromtimestamp(pubdate).strftime('%Y-%m-%d')
                        
                        # 3. Clean text fields: replace \t, \n, \r with space to prevent Spark parsing errors
                        # Also strip leading/trailing spaces
                        def clean_text(text):
                            if text is None:
                                return ""
                            text = str(text)
                            text = text.replace('\t', ' ').replace('\n', ' ').replace('\r', ' ')
                            return text.strip()
                        
                        up = clean_text(up)
                        title = clean_text(title)
                        desc = clean_text(desc)
                        rcmd_reason = clean_text(rcmd_reason)
                        tname = clean_text(tname)
                        pic = clean_text(pic)
                        bvid = clean_text(bvid)
                        
                        # 4. Convert numeric fields to int, discard if fails
                        try:
                            view = int(view)
                            danmaku = int(danmaku)
                            reply = int(reply)
                            favorite = int(favorite)
                            coin = int(coin)
                            share = int(share)
                            like = int(like)
                            his_rank = int(his_rank)
                        except (ValueError, TypeError):
                            discard_numeric_conversion += 1
                            continue
                            
                        bvid_set.add(bvid)
                        row = {
                            'up': up,
                            'time': time_str,
                            'title': title,
                            'desc': desc,
                            'view': view,
                            'danmaku': danmaku,
                            'reply': reply,
                            'favorite': favorite,
                            'coin': coin,
                            'share': share,
                            'like': like,
                            'rcmd_reason': rcmd_reason,
                            'tname': tname,
                            'his_rank': his_rank,
                            'bvid': bvid,
                            'pic': pic
                        }
                        cleaned_data.append(row)
                        
                    except Exception as e:
                        discard_missing_fields += 1
                        
            except Exception as e:
                print(f"Error reading {file_path}: {e}")
                
    if cleaned_data:
        sorted_data = sorted(cleaned_data, key=lambda x: x['time'])
        min_date = sorted_data[0]['time']
        max_date = sorted_data[-1]['time']
    else:
        min_date = "N/A"
        max_date = "N/A"
        
    cleaned_videos = len(cleaned_data)
    
    # Output TXT (\t separated, no header, no quotes)
    fields = ['up', 'time', 'title', 'desc', 'view', 'danmaku', 'reply', 'favorite', 'coin', 'share', 'like', 'rcmd_reason', 'tname', 'his_rank', 'bvid', 'pic']
    
    with open(output_txt_path, 'w', encoding='utf-8') as f:
        for row in cleaned_data:
            line = '\t'.join(str(row[field]) for field in fields)
            f.write(line + '\n')
            
    # Output CSV (standard CSV format with headers)
    with open(output_csv_path, 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(cleaned_data)
        
    print(f"--- Processing Statistics ---")
    print(f"Original JSON files: {total_json_files}")
    print(f"Original videos (raw count): {total_raw_videos}")
    print(f"Cleaned videos: {cleaned_videos}")
    print(f"Discarded - Missing fields: {discard_missing_fields}")
    print(f"Discarded - Numeric conversion failed: {discard_numeric_conversion}")
    print(f"Discarded - Duplicate bvid: {discard_duplicate_bvid}")
    print(f"Date range: {min_date} to {max_date}")

def merge_and_dedup(old_csv_path, new_csv_path, output_csv_path, output_txt_path):
    """
    Merges old and new CSV datasets, deduplicating by bvid.
    New data takes precedence over old data (values are more up-to-date).
    Outputs merged result to both CSV and TXT formats.
    Returns (old_count, new_count, merged_count, dedup_count).
    """
    fields = ['up', 'time', 'title', 'desc', 'view', 'danmaku', 'reply', 'favorite',
              'coin', 'share', 'like', 'rcmd_reason', 'tname', 'his_rank', 'bvid', 'pic']

    # Load old data into an ordered dict keyed by bvid
    records = {}  # bvid -> row dict (preserves insertion order in Python 3.7+)
    old_count = 0
    if os.path.exists(old_csv_path):
        with open(old_csv_path, 'r', encoding='utf-8', newline='') as f:
            reader = csv.DictReader(f)
            for row in reader:
                records[row['bvid']] = row
                old_count += 1

    # Load new data; new entries overwrite old ones for the same bvid
    new_count = 0
    if os.path.exists(new_csv_path):
        with open(new_csv_path, 'r', encoding='utf-8', newline='') as f:
            reader = csv.DictReader(f)
            for row in reader:
                records[row['bvid']] = row  # new wins
                new_count += 1

    merged_data = list(records.values())
    merged_count = len(merged_data)
    dedup_count = (old_count + new_count) - merged_count

    # Write merged CSV
    os.makedirs(os.path.dirname(output_csv_path), exist_ok=True)
    with open(output_csv_path, 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(merged_data)

    # Write merged TXT (tab-separated, no header)
    os.makedirs(os.path.dirname(output_txt_path), exist_ok=True)
    with open(output_txt_path, 'w', encoding='utf-8') as f:
        for row in merged_data:
            line = '\t'.join(str(row.get(field, '')) for field in fields)
            f.write(line + '\n')

    return old_count, new_count, merged_count, dedup_count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Clean and merge Bilibili weekly data.")
    parser.add_argument(
        "--upload-hdfs",
        action="store_true",
        help="Upload bilibili_new.txt and bilibili_all.txt to HDFS after cleaning.",
    )
    args = parser.parse_args()

    # Step 1: Process old raw data
    print("=" * 50)
    print("[Step 1] Processing OLD raw data -> bilibili_old")
    print("=" * 50)
    load_and_clean(
        "../00_raw_data/data",
        "../04_cleaned/bilibili_old.txt",
        "../04_cleaned/bilibili_old.csv"
    )

    # Step 2: Process new crawled data
    print()
    print("=" * 50)
    print("[Step 2] Processing NEW crawled data -> bilibili_new")
    print("=" * 50)
    load_and_clean(
        "../02_data_new",
        "../04_cleaned/bilibili_new.txt",
        "../04_cleaned/bilibili_new.csv"
    )

    # Step 3: Merge old + new, deduplicate by bvid (new wins)
    print()
    print("=" * 50)
    print("[Step 3] Merging old + new -> bilibili_all (new data wins on conflict)")
    print("=" * 50)
    old_cnt, new_cnt, merged_cnt, dedup_cnt = merge_and_dedup(
        "../04_cleaned/bilibili_old.csv",
        "../04_cleaned/bilibili_new.csv",
        "../04_cleaned/bilibili_all.csv",
        "../04_cleaned/bilibili_all.txt"
    )

    # Step 4: Print summary statistics
    print()
    print("=" * 50)
    print("[Step 4] Merge Summary Statistics")
    print("=" * 50)
    print(f"  Old data records   : {old_cnt}")
    print(f"  New data records   : {new_cnt}")
    print(f"  Merged records     : {merged_cnt}")
    print(f"  Deduped (removed)  : {dedup_cnt}")

    # Step 5: Optional HDFS upload. Local analysis and web app use the files above.
    print()
    print("=" * 50)
    print("[Step 5] Optional HDFS Upload")
    print("=" * 50)
    if not args.upload_hdfs:
        print("  Skipped. Use --upload-hdfs when Docker/Hadoop is running.")
    elif shutil.which("docker") is None:
        print("  [WARN] docker command not found. Skipping HDFS upload.")
    else:
        hdfs_cmds = [
            ["docker", "exec", "namenode", "hdfs", "dfs", "-mkdir", "-p", "/bilibili"],
            ["docker", "exec", "namenode", "hdfs", "dfs", "-put", "-f",
             "/data/bilibili_new.txt", "/bilibili/"],
            ["docker", "exec", "namenode", "hdfs", "dfs", "-put", "-f",
             "/data/bilibili_all.txt", "/bilibili/"],
        ]
        for cmd in hdfs_cmds:
            cmd_str = ' '.join(cmd)
            print(f"  Running: {cmd_str}")
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode == 0:
                print("  [OK] Command completed.")
            else:
                print(f"  [WARN] Command returned code {result.returncode}.")
                if result.stderr:
                    print(f"  stderr: {result.stderr.strip()}")

    print()
    print("All steps completed.")
