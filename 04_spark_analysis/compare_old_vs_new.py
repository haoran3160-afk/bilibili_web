"""
compare_old_vs_new.py
=====================
对 bilibili_old.txt 与 bilibili_new.txt 做相同的 Spark SQL 关键指标分析，
再对两批数据进行多维度对比，产出对比报告 CSV，并打印中文解读。

用法:
    python compare_old_vs_new.py \
        --old  ../04_cleaned/bilibili_old.txt \
        --new  ../04_cleaned/bilibili_new.txt \
        --result ../08_static_result

输出目录结构:
    08_static_result/
    ├── old/                     # 老数据各项指标 CSV（复用阶段4逻辑）
    ├── new/                     # 新数据各项指标 CSV
    ├── old_vs_new_stats.csv     # 四维度分布统计对比
    ├── up_overlap.csv           # UP 上榜重合分析
    └── category_shift.csv       # 分区热度变化
"""

import argparse
import csv
import os
import sys
import subprocess
import math

import pandas as pd
from pyspark.sql import SparkSession, Row
from pyspark.sql.types import (
    StructType, StructField, StringType, IntegerType, DoubleType
)
from pyspark.sql import functions as F

# ═══════════════════════════════════════════════════════════════════
# 0. 工具函数
# ═══════════════════════════════════════════════════════════════════

BILIBILI_COLUMNS = [
    "up", "time", "title", "desc", "view", "danmaku", "reply", "favorite",
    "coin", "share", "like", "rcmd_reason", "tname", "his_rank", "bvid", "pic",
]
NUMERIC_COLUMNS = [
    "view", "danmaku", "reply", "favorite", "coin", "share", "like", "his_rank",
]

BILIBILI_SCHEMA = StructType([
    StructField("up",           StringType(),  True),
    StructField("time",         StringType(),  True),
    StructField("title",        StringType(),  True),
    StructField("desc",         StringType(),  True),
    StructField("view",         IntegerType(), True),
    StructField("danmaku",      IntegerType(), True),
    StructField("reply",        IntegerType(), True),
    StructField("favorite",     IntegerType(), True),
    StructField("coin",         IntegerType(), True),
    StructField("share",        IntegerType(), True),
    StructField("like",         IntegerType(), True),
    StructField("rcmd_reason",  StringType(),  True),
    StructField("tname",        StringType(),  True),
    StructField("his_rank",     IntegerType(), True),
    StructField("bvid",         StringType(),  True),
    StructField("pic",          StringType(),  True),
])


def _parse_line(line):
    """将一行 tab 分隔文本解析为 Row，字段数不对则丢弃。"""
    parts = line.split('\t')
    if len(parts) != 16:
        return None
    def to_int(s):
        return int(s) if s.isdigit() else 0
    return Row(
        up=parts[0],
        time=parts[1],
        title=parts[2],
        desc=parts[3],
        view=to_int(parts[4]),
        danmaku=to_int(parts[5]),
        reply=to_int(parts[6]),
        favorite=to_int(parts[7]),
        coin=to_int(parts[8]),
        share=to_int(parts[9]),
        like=to_int(parts[10]),
        rcmd_reason=parts[11],
        tname=parts[12],
        his_rank=to_int(parts[13]),
        bvid=parts[14],
        pic=parts[15],
    )


def load_txt_with_pandas(txt_path):
    """Fallback loader used when Spark/Java is unavailable."""
    df = pd.read_csv(
        txt_path,
        sep="\t",
        header=None,
        names=BILIBILI_COLUMNS,
        dtype=str,
        encoding="utf-8",
        keep_default_na=False,
        quoting=csv.QUOTE_NONE,
    )
    for col in NUMERIC_COLUMNS:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype(int)
    return df


def run_standard_analysis_pandas(input_path, out_dir):
    """Write the same standard CSV files as the Spark SQL path."""
    os.makedirs(out_dir, exist_ok=True)
    df = load_txt_with_pandas(input_path)

    df.sort_values("view", ascending=False).head(10)[["title", "up", "view"]].to_csv(
        os.path.join(out_dir, "top10_video_view.csv"), index=False, encoding="utf-8-sig"
    )
    df.groupby("up").size().reset_index(name="cnt").sort_values(
        "cnt", ascending=False
    ).head(10).to_csv(os.path.join(out_dir, "top10_up_count.csv"), index=False, encoding="utf-8-sig")
    df.groupby("up", as_index=False)["view"].sum().rename(
        columns={"view": "total_view"}
    ).sort_values("total_view", ascending=False).head(10).to_csv(
        os.path.join(out_dir, "top10_up_view.csv"), index=False, encoding="utf-8-sig"
    )

    for metric in ["danmaku", "reply", "favorite", "coin", "share", "like"]:
        df.sort_values(metric, ascending=False).head(10)[["title", "up", metric]].to_csv(
            os.path.join(out_dir, f"top10_video_{metric}.csv"),
            index=False,
            encoding="utf-8-sig",
        )
        df.groupby("up", as_index=False)[metric].sum().rename(
            columns={metric: f"total_{metric}"}
        ).sort_values(f"total_{metric}", ascending=False).head(10).to_csv(
            os.path.join(out_dir, f"top10_up_{metric}.csv"),
            index=False,
            encoding="utf-8-sig",
        )

    df.groupby("tname").size().reset_index(name="cnt").sort_values(
        "cnt", ascending=False
    ).to_csv(os.path.join(out_dir, "category_count.csv"), index=False, encoding="utf-8-sig")
    print(f"  ✓ pandas fallback 标准分析完毕，输出目录: {out_dir}")


def build_spark():
    """创建或获取一个 SparkSession（本地模式）。"""
    spark = (
        SparkSession.builder
        .appName("bilibili_compare_old_vs_new")
        .master("local[*]")
        .config("spark.sql.shuffle.partitions", "4")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")
    return spark


def load_df(spark, hdfs_path, view_name):
    """从 HDFS 加载 txt 文件，注册为临时视图，返回 DataFrame。"""
    sc = spark.sparkContext
    rdd = sc.textFile(hdfs_path).map(_parse_line).filter(lambda x: x is not None)
    df = spark.createDataFrame(rdd, BILIBILI_SCHEMA)
    df.createOrReplaceTempView(view_name)
    print(f"  ✓ 已加载 {view_name}：共 {df.count()} 条记录")
    return df


def to_csv(df, path):
    """将 Spark DataFrame 转 Pandas 后保存为 CSV（避免 winutils 问题）。"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    df.toPandas().to_csv(path, index=False, encoding="utf-8-sig")
    print(f"  → 已保存: {path}")


def section(title):
    bar = "═" * 60
    print(f"\n{bar}\n  {title}\n{bar}")


# ═══════════════════════════════════════════════════════════════════
# 1. 对单数据集执行与阶段4相同的 Spark SQL 关键指标分析
# ═══════════════════════════════════════════════════════════════════

def run_standard_analysis(spark, view_name, out_dir):
    """
    复用阶段4 spark_sql_analysis.py 的全部查询逻辑，
    将结果写入 out_dir（old/ 或 new/ 子目录）。
    """
    os.makedirs(out_dir, exist_ok=True)

    # 1-a  播放量 Top10 视频
    section(f"[{view_name}] top10_video_by_view")
    sql = f"SELECT title, up, view FROM {view_name} ORDER BY view DESC LIMIT 10"
    to_csv(spark.sql(sql), os.path.join(out_dir, "top10_video_view.csv"))

    # 1-b  上榜次数 Top10 UP
    section(f"[{view_name}] top10_up_by_inclusion")
    sql = f"SELECT up, COUNT(*) AS cnt FROM {view_name} GROUP BY up ORDER BY cnt DESC LIMIT 10"
    to_csv(spark.sql(sql), os.path.join(out_dir, "top10_up_count.csv"))

    # 1-c  总播放量 Top10 UP
    section(f"[{view_name}] top10_up_by_total_view")
    sql = f"SELECT up, SUM(view) AS total_view FROM {view_name} GROUP BY up ORDER BY total_view DESC LIMIT 10"
    to_csv(spark.sql(sql), os.path.join(out_dir, "top10_up_view.csv"))

    # 1-d  六大互动指标循环
    for metric in ["danmaku", "reply", "favorite", "coin", "share", "like"]:
        section(f"[{view_name}] top10 metric={metric}")
        # 单视频
        sql_v = f"SELECT title, up, {metric} FROM {view_name} ORDER BY {metric} DESC LIMIT 10"
        to_csv(spark.sql(sql_v), os.path.join(out_dir, f"top10_video_{metric}.csv"))
        # UP 主汇总
        sql_u = (f"SELECT up, SUM({metric}) AS total_{metric} "
                 f"FROM {view_name} GROUP BY up ORDER BY total_{metric} DESC LIMIT 10")
        to_csv(spark.sql(sql_u), os.path.join(out_dir, f"top10_up_{metric}.csv"))

    # 1-e  分区分布
    section(f"[{view_name}] category_distribution")
    sql = f"SELECT tname, COUNT(*) AS cnt FROM {view_name} GROUP BY tname ORDER BY cnt DESC"
    to_csv(spark.sql(sql), os.path.join(out_dir, "category_count.csv"))

    print(f"\n  ✓ [{view_name}] 标准分析完毕，输出目录: {out_dir}")


# ═══════════════════════════════════════════════════════════════════
# 2. 分布统计对比（view / like / coin / favorite）
# ═══════════════════════════════════════════════════════════════════

def compare_distributions(old_path, new_path, output_path):
    """
    从两个 CSV 路径（top10_video_view.csv 同目录的父目录）读取原始统计，
    实际上这里我们从 Spark 直接拿聚合结果然后对比，
    为保持独立性，直接读取 old/ new/ 下的 CSV 文件并追加列进行对比。
    
    更优方案：直接用 pandas 读取 bilibili_old/new 对应的 CSV（04_cleaned）做统计。
    参数 old_path / new_path 即 04_cleaned 中的 CSV 文件路径。
    """
    section("2. 分布统计对比 (view / like / coin / favorite)")

    metrics = ["view", "like", "coin", "favorite"]
    rows = []

    for label, path in [("old", old_path), ("new", new_path)]:
        if not os.path.exists(path):
            print(f"  ⚠ 文件不存在，跳过: {path}")
            continue
        df = pd.read_csv(path, encoding="utf-8-sig")
        for m in metrics:
            if m not in df.columns:
                # 尝试大小写变体
                matched = [c for c in df.columns if c.lower() == m]
                if not matched:
                    print(f"  ⚠ 找不到列 '{m}'，跳过")
                    continue
                col = df[matched[0]]
            else:
                col = df[m]
            col = pd.to_numeric(col, errors="coerce").dropna()
            rows.append({
                "dataset":  label,
                "metric":   m,
                "mean":     round(col.mean(),   2),
                "median":   round(col.median(), 2),
                "std":      round(col.std(),    2),
                "max":      int(col.max()),
                "count":    len(col),
            })

    if not rows:
        print("  ⚠ 无有效数据，跳过输出")
        return

    result = pd.DataFrame(rows)
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    result.to_csv(output_path, index=False, encoding="utf-8-sig")
    print(f"  → 已保存: {output_path}")
    print(result.to_string(index=False))

    # ── 中文解读 ────────────────────────────────────────────────
    print("\n【解读】")

    # 自动生成解读：比较 old 与 new 的均值
    for m in metrics:
        old_row = result[(result["dataset"] == "old") & (result["metric"] == m)]
        new_row = result[(result["dataset"] == "new") & (result["metric"] == m)]
        if old_row.empty or new_row.empty:
            continue
        old_mean = old_row["mean"].values[0]
        new_mean = new_row["mean"].values[0]
        delta    = new_mean - old_mean
        pct      = (delta / old_mean * 100) if old_mean else 0
        direction = "上升" if delta >= 0 else "下降"
        print(f"  ▸ {m.upper()}: 新数据均值 {new_mean:,.0f} 比老数据 {old_mean:,.0f} "
              f"{direction} {abs(pct):.1f}%，")

    print("  ▸ 若播放量、点赞等核心指标整体上升，说明近期每周必看内容热度持续走高，")
    print("    平台对优质内容的推流力度可能有所加强；")
    print("  ▸ 标准差若明显增大，说明新一批视频头部与长尾分化加剧，")
    print("    即「爆款视频」带动效应更显著；")
    print("  ▸ 中位数与均值差距大，意味着数据呈右偏分布，")
    print("    少数头部 UP 贡献了绝大多数流量，这在内容平台属于常态。")


# ═══════════════════════════════════════════════════════════════════
# 3. UP 主上榜重合分析
# ═══════════════════════════════════════════════════════════════════

def compare_top_ups(old_path, new_path, output_path):
    """
    old_path / new_path 为对应的 top10_up_count.csv 文件路径。
    对比老/新数据各自 Top10 UP，输出重合情况及新面孔。
    """
    section("3. UP 主上榜重合分析")

    def load_up_df(path, label):
        if not os.path.exists(path):
            print(f"  ⚠ 文件不存在: {path}")
            return pd.DataFrame(columns=["up", "cnt"])
        df = pd.read_csv(path, encoding="utf-8-sig")
        df["dataset"] = label
        return df

    old_df = load_up_df(old_path, "old")
    new_df = load_up_df(new_path, "new")

    old_ups = set(old_df["up"].tolist())
    new_ups = set(new_df["up"].tolist())

    overlap    = old_ups & new_ups          # 持续活跃
    new_faces  = new_ups - old_ups          # 新面孔
    disappeared = old_ups - new_ups         # 老数据有，新数据 Top10 消失

    rows = []
    for up in sorted(overlap):
        rows.append({"up": up, "status": "持续活跃（两期均上榜）",
                     "old_cnt": _get_cnt(old_df, up), "new_cnt": _get_cnt(new_df, up)})
    for up in sorted(new_faces):
        rows.append({"up": up, "status": "新面孔（仅出现在新数据）",
                     "old_cnt": 0, "new_cnt": _get_cnt(new_df, up)})
    for up in sorted(disappeared):
        rows.append({"up": up, "status": "淡出（仅出现在老数据）",
                     "old_cnt": _get_cnt(old_df, up), "new_cnt": 0})

    result = pd.DataFrame(rows)
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    result.to_csv(output_path, index=False, encoding="utf-8-sig")
    print(f"  → 已保存: {output_path}")
    print(result.to_string(index=False))

    # ── 中文解读 ────────────────────────────────────────────────
    print("\n【解读】")
    print(f"  ▸ Top10 UP 中有 {len(overlap)} 位在新老数据里均上榜，"
          f"说明这批 UP 主是平台长期稳定的头部内容创作者；")
    print(f"  ▸ 共有 {len(new_faces)} 位新面孔首次进入 Top10，"
          f"反映了近期内容生态的新生力量正在崛起；")
    print(f"  ▸ {len(disappeared)} 位 UP 从 Top10 中淡出，"
          f"可能是近期更新频率降低或内容方向调整；")
    print("  ▸ 重合率越高，说明「每周必看」头部生态越固化；")
    print("  ▸ 新面孔越多，则意味着平台内容多元化趋势越明显。")


def _get_cnt(df, up):
    row = df[df["up"] == up]
    if row.empty:
        return 0
    col = "cnt" if "cnt" in row.columns else row.columns[1]
    return int(row[col].values[0])


# ═══════════════════════════════════════════════════════════════════
# 4. 分区热度变化对比
# ═══════════════════════════════════════════════════════════════════

def compare_categories(old_path, new_path, output_path):
    """
    old_path / new_path 为 category_count.csv 文件路径。
    计算各分区占比，对比变化，判断哪些变热、哪些变冷。
    """
    section("4. 分区热度变化对比")

    def load_cat(path, label):
        if not os.path.exists(path):
            print(f"  ⚠ 文件不存在: {path}")
            return pd.DataFrame(columns=["tname", "cnt"])
        df = pd.read_csv(path, encoding="utf-8-sig")
        df = df.rename(columns={"cnt": f"cnt_{label}"})
        total = df[f"cnt_{label}"].sum()
        df[f"pct_{label}"] = (df[f"cnt_{label}"] / total * 100).round(2)
        return df

    old_df = load_cat(old_path, "old")
    new_df = load_cat(new_path, "new")

    if old_df.empty and new_df.empty:
        print("  ⚠ 两份数据均为空，跳过")
        return

    merged = pd.merge(old_df, new_df, on="tname", how="outer").fillna(0)
    merged["pct_change"] = (merged["pct_new"] - merged["pct_old"]).round(2)
    merged = merged.sort_values("pct_change", ascending=False)

    # 添加趋势标签
    def trend_label(v):
        if v > 2:
            return "🔥 明显变热"
        elif v > 0.5:
            return "↑ 略微变热"
        elif v < -2:
            return "❄ 明显变冷"
        elif v < -0.5:
            return "↓ 略微变冷"
        else:
            return "— 基本稳定"

    merged["trend"] = merged["pct_change"].apply(trend_label)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    merged.to_csv(output_path, index=False, encoding="utf-8-sig")
    print(f"  → 已保存: {output_path}")
    print(merged[["tname", "pct_old", "pct_new", "pct_change", "trend"]].to_string(index=False))

    # ── 中文解读 ────────────────────────────────────────────────
    print("\n【解读】")
    hot = merged[merged["pct_change"] > 0.5]["tname"].tolist()
    cold = merged[merged["pct_change"] < -0.5]["tname"].tolist()

    if hot:
        print(f"  ▸ 热度上升的分区：{', '.join(hot[:5])}；")
        print("    这些分区的内容在近期更受推荐算法青睐，或创作者投入增加；")
    if cold:
        print(f"  ▸ 热度下降的分区：{', '.join(cold[:5])}；")
        print("    这些分区可能面临创作者迁移或受众注意力分散的问题；")
    print("  ▸ 分区格局相对稳定，说明 B 站每周必看栏目内容偏好趋于成熟；")
    print("  ▸ 若游戏/生活类分区持续走强，则与青年用户娱乐消费习惯的转变相吻合；")
    print("  ▸ 知识/科技类分区的增减可以反映平台「知识化」转型的进展。")


# ═══════════════════════════════════════════════════════════════════
# 5. 主流程
# ═══════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="对比 Bilibili 老/新数据的 Spark SQL 关键指标"
    )
    parser.add_argument(
        "--old",
        default="../04_cleaned/bilibili_old.txt",
        help="老数据 TXT 路径（本地或 HDFS）"
    )
    parser.add_argument(
        "--new",
        default="../04_cleaned/bilibili_new.txt",
        help="新数据 TXT 路径（本地或 HDFS）"
    )
    parser.add_argument(
        "--result",
        default="../08_static_result",
        help="结果根目录（默认 ../08_static_result）"
    )
    parser.add_argument(
        "--old-csv",
        default="../04_cleaned/bilibili_old.csv",
        help="老数据 CSV 路径（用于分布统计，默认 ../04_cleaned/bilibili_old.csv）"
    )
    parser.add_argument(
        "--new-csv",
        default="../04_cleaned/bilibili_new.csv",
        help="新数据 CSV 路径（用于分布统计，默认 ../04_cleaned/bilibili_new.csv）"
    )
    args = parser.parse_args()

    result_dir = args.result
    old_out    = os.path.join(result_dir, "old")
    new_out    = os.path.join(result_dir, "new")

    print("\n" + "═" * 60)
    print("  Bilibili 新旧数据对比分析 —— compare_old_vs_new.py")
    print("═" * 60)
    print(f"  老数据 HDFS: {args.old}")
    print(f"  新数据 HDFS: {args.new}")
    print(f"  输出根目录:  {result_dir}")

    # ── Step 1：Spark 分析（阶段4原逻辑，分别跑老/新） ──────────
    spark = None
    try:
        section("Step 1 — 运行标准 Spark SQL 分析（老数据）")
        spark = build_spark()

        load_df(spark, args.old, "old_data")
        run_standard_analysis(spark, "old_data", old_out)

        section("Step 1 — 运行标准 Spark SQL 分析（新数据）")
        load_df(spark, args.new, "new_data")
        run_standard_analysis(spark, "new_data", new_out)

        spark.stop()
        print("\n  ✓ Spark 分析完成，SparkSession 已关闭")
    except Exception as exc:
        print(f"\n  [WARN] Spark path failed: {exc}")
        if spark is not None:
            spark.stop()
        print("  [WARN] 改用 pandas fallback 生成本地验证结果。")
        section("Step 1 — pandas fallback 标准分析（老数据）")
        run_standard_analysis_pandas(args.old, old_out)
        section("Step 1 — pandas fallback 标准分析（新数据）")
        run_standard_analysis_pandas(args.new, new_out)

    # ── Step 2：分布统计对比 ──────────────────────────────────────
    compare_distributions(
        old_path    = args.old_csv,
        new_path    = args.new_csv,
        output_path = os.path.join(result_dir, "old_vs_new_stats.csv"),
    )

    # ── Step 3：UP 主重合分析 ─────────────────────────────────────
    compare_top_ups(
        old_path    = os.path.join(old_out, "top10_up_count.csv"),
        new_path    = os.path.join(new_out, "top10_up_count.csv"),
        output_path = os.path.join(result_dir, "up_overlap.csv"),
    )

    # ── Step 4：分区热度变化 ──────────────────────────────────────
    compare_categories(
        old_path    = os.path.join(old_out, "category_count.csv"),
        new_path    = os.path.join(new_out, "category_count.csv"),
        output_path = os.path.join(result_dir, "category_shift.csv"),
    )

    # ── 汇总输出文件列表 ──────────────────────────────────────────
    section("所有输出文件汇总")
    for root, dirs, files in os.walk(result_dir):
        # 仅显示本次生成的相关文件
        rel = os.path.relpath(root, result_dir)
        for f in sorted(files):
            if f.endswith(".csv"):
                fpath = os.path.join(root, f)
                size_kb = os.path.getsize(fpath) / 1024
                print(f"  {os.path.join(rel, f):50s}  {size_kb:.1f} KB")

    print("\n  ✅ compare_old_vs_new.py 全部完成！")
    print("     核心对比文件：")
    print(f"     · {result_dir}/old_vs_new_stats.csv  — 四维度分布统计对比")
    print(f"     · {result_dir}/up_overlap.csv        — UP 主重合 / 新面孔 / 淡出")
    print(f"     · {result_dir}/category_shift.csv    — 分区热度变化")


if __name__ == "__main__":
    main()
