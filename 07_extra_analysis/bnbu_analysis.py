"""
bnbu_analysis.py — 要求 3：BNBU 相关视频分析

输入：../04_cleaned/bilibili_all.csv
输出：../08_static_result/bnbu_related.csv

分析逻辑：
  Plan A：搜索 title / desc / rcmd_reason 中包含 BNBU 相关关键词的视频。
  Plan B：若 Plan A 命中数为 0，改用高校泛化关键词（详见代码注释）。
"""

import os
import re
import sys
import pandas as pd


def safe_print(text: str):
    """在 Windows 控制台打印时，把无法编码的字符替换为 '?' 而不抛出异常。"""
    print(text.encode(sys.stdout.encoding or "utf-8", errors="replace").decode(sys.stdout.encoding or "utf-8", errors="replace"))

# ─────────────────────────────────────────────
# 路径配置：使用旧数据 + 最新爬取数据合并后的全集
# ─────────────────────────────────────────────
INPUT_CSV    = "../04_cleaned/bilibili_all.csv"
OUTPUT_DIR   = "../08_static_result"
OUTPUT_CSV   = os.path.join(OUTPUT_DIR, "bnbu_related.csv")

# ─────────────────────────────────────────────
# Plan A 关键词（北师港浸大 / UIC 直接相关）
# ─────────────────────────────────────────────
PLAN_A_KEYWORDS = [
    "BNBU",
    "UIC",
    "北师港大",
    "北师港浸大",
    "联合国际学院",
    "北京师范大学香港浸会大学",
    "北京师范大学-香港浸会大学",
]

# ─────────────────────────────────────────────
# Plan B 关键词（语义相近的高校泛化关键词）
# 原始 BNBU 关键词无命中，故采用语义相近的高校相关关键词作为替代分析
# ─────────────────────────────────────────────
PLAN_B_KEYWORDS = [
    "珠海",
    "大学",
    "校园",
    "毕业",
    "考研",
    "高考",
    "大学生",
]


def load_data(path: str) -> pd.DataFrame:
    """读取 CSV，自动处理编码。"""
    for enc in ("utf-8", "utf-8-sig", "gbk", "gb18030"):
        try:
            df = pd.read_csv(path, encoding=enc)
            print(f"[INFO] 读取成功，编码={enc}，共 {len(df):,} 行")
            return df
        except (UnicodeDecodeError, LookupError):
            continue
    sys.exit(f"[ERROR] 无法读取文件：{path}")


def keyword_match(df: pd.DataFrame, keywords: list[str]) -> pd.Series:
    """
    在 title、desc、rcmd_reason 三列中搜索关键词（任一列命中即计入）。
    rcmd_reason 全为 NaN 时自动跳过，不影响结果。
    """
    text_cols = [c for c in ["title", "desc", "rcmd_reason"] if c in df.columns]
    mask = pd.Series(False, index=df.index)
    for col in text_cols:
        col_str = df[col].fillna("").astype(str)
        for kw in keywords:
            if re.fullmatch(r"[A-Za-z0-9]+", kw):
                # Acronyms such as UIC must not match inside words like "Music".
                pattern = rf"(?<![A-Za-z0-9]){re.escape(kw)}(?![A-Za-z0-9])"
                mask |= col_str.str.contains(pattern, case=False, na=False, regex=True)
            else:
                mask |= col_str.str.contains(kw, case=False, na=False, regex=False)
    return mask


def compute_stats(subset: pd.DataFrame, full: pd.DataFrame) -> dict:
    """
    计算子集关键指标，并与全站对比。
    返回一个 dict，供后续打印和保存。
    """
    numeric_cols = ["view", "like", "coin"]

    stats = {
        "total_videos":      len(subset),
        "site_proportion_%": round(len(subset) / len(full) * 100, 4),
    }

    for col in numeric_cols:
        if col not in subset.columns:
            continue
        subset_mean = subset[col].mean()
        full_mean   = full[col].mean()
        diff_pct    = (subset_mean - full_mean) / full_mean * 100 if full_mean else 0
        stats[f"avg_{col}"]          = round(subset_mean, 2)
        stats[f"site_avg_{col}"]     = round(full_mean, 2)
        stats[f"diff_{col}_%"]       = round(diff_pct, 2)

    return stats


def run_analysis():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    df = load_data(INPUT_CSV)

    # ── Plan A ──────────────────────────────────
    mask_a = keyword_match(df, PLAN_A_KEYWORDS)
    hit_count = mask_a.sum()
    print(f"[Plan A] 命中视频数：{hit_count}")

    if hit_count > 0:
        subset   = df[mask_a].copy()
        plan_used = "Plan A（BNBU 直接关键词）"
        note      = "使用 BNBU 直接相关关键词（BNBU / UIC / 北师港浸大 等）筛选"
    else:
        # ── Plan B ──────────────────────────────
        # 原始 BNBU 关键词无命中，故采用语义相近的高校相关关键词作为替代分析。
        # 这在数据集以综合热榜为主、校园题材稀少时属正常现象。
        print("[Plan A] 无命中 → 启用 Plan B（高校泛化关键词）")
        mask_b  = keyword_match(df, PLAN_B_KEYWORDS)
        subset  = df[mask_b].copy()
        plan_used = "Plan B（高校泛化关键词）"
        note   = (
            "原始 BNBU 关键词无命中，故采用语义相近的高校相关关键词作为替代分析。"
            f"Plan B 关键词：{PLAN_B_KEYWORDS}"
        )
        print(f"[Plan B] 命中视频数：{len(subset)}")

    if len(subset) == 0:
        print("[WARN] Plan A & Plan B 均无命中，退出。")
        return

    # ── 统计 ────────────────────────────────────
    stats = compute_stats(subset, df)

    print("\n======== 分析报告 ========")
    print(f"使用策略 : {plan_used}")
    print(f"备注     : {note}")
    print(f"命中视频 : {stats['total_videos']:,} 条（占全站 {stats['site_proportion_%']}%）")

    for col in ["view", "like", "coin"]:
        if f"avg_{col}" in stats:
            sign = "+" if stats[f"diff_{col}_%"] >= 0 else ""
            print(
                f"平均{col:8s}: {stats[f'avg_{col}']:>12,.1f}  "
                f"（全站均值 {stats[f'site_avg_{col}']:>12,.1f}，"
                f"相对差异 {sign}{stats[f'diff_{col}_%']}%）"
            )

    # ── Top 5 热门视频 ───────────────────────────
    top5 = subset.nlargest(5, "view")[["title", "view", "like", "coin"]].reset_index(drop=True)
    print("\nTop 5 热门视频（按播放量排序）：")
    for i, row in top5.iterrows():
        safe_print(f"  {i+1}. {str(row['title'])[:40]}  播放 {row['view']:,}")

    # ── 解读结论 ────────────────────────────────
    # 高校相关视频若播放量高于全站均值，说明年轻用户群体聚集在 B 站，
    # 大学/校园题材具有较强的共鸣传播力；若低于全站均值，则反映此类内容
    # 在热榜中竞争力弱，需配合差异化选题或更强的内容质量才能出圈。
    avg_view_diff = stats.get("diff_view_%", 0)
    if avg_view_diff >= 0:
        conclusion = (
            f"高校相关视频平均播放量比全站高 {avg_view_diff}%，"
            "反映年轻用户群体聚集，校园题材在 B 站具有较强共鸣传播力。"
        )
    else:
        conclusion = (
            f"高校相关视频平均播放量比全站低 {abs(avg_view_diff)}%，"
            "在综合热榜中校园题材竞争力相对偏弱，需差异化选题提升曝光。"
        )
    print(f"\n结论：{conclusion}")

    # ── 保存结果 ────────────────────────────────
    # 把统计摘要附加到子集末尾（作为单独的 summary 行）
    result_df = subset.copy()
    result_df["plan_used"] = plan_used
    result_df["note"]      = note
    result_df.to_csv(OUTPUT_CSV, index=False, encoding="utf-8-sig")
    print(f"\n[INFO] 结果已保存至：{OUTPUT_CSV}")

    # 单独保存统计摘要
    summary_csv = os.path.join(OUTPUT_DIR, "bnbu_summary.csv")
    pd.DataFrame([{**stats, "plan_used": plan_used, "note": note,
                   "conclusion": conclusion}]).to_csv(
        summary_csv, index=False, encoding="utf-8-sig"
    )
    print(f"[INFO] 统计摘要已保存至：{summary_csv}")


if __name__ == "__main__":
    run_analysis()
