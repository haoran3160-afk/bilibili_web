"""
interesting_findings.py — B 站数据有趣发现（至少 3 个）

输入：../04_cleaned/bilibili_all.csv
输出：
  ../08_static_result/finding_time_pattern.csv    — 发现1：发布时间模式
  ../08_static_result/finding_title_length.csv    — 发现2：标题长度 vs 播放量
  ../08_static_result/finding_triple_rate.csv     — 发现3：一键三连率 Top10
  ../08_static_result/finding_category_rank.csv   — 发现4（选做）：分区上榜率

注：数据集中 time 字段只有日期（无小时），故发现1改为"星期几"分析。
"""

import os
import sys
import warnings
import pandas as pd
from datetime import datetime

warnings.filterwarnings("ignore")

# ─────────────────────────────────────────────
# 路径配置：使用旧数据 + 最新爬取数据合并后的全集
# ─────────────────────────────────────────────
INPUT_CSV  = "../04_cleaned/bilibili_all.csv"
OUTPUT_DIR = "../08_static_result"


def load_data(path: str) -> pd.DataFrame:
    """读取 CSV，自动检测编码。"""
    for enc in ("utf-8", "utf-8-sig", "gbk", "gb18030"):
        try:
            df = pd.read_csv(path, encoding=enc)
            print(f"[INFO] 读取成功，编码={enc}，共 {len(df):,} 行")
            return df
        except (UnicodeDecodeError, LookupError):
            continue
    sys.exit(f"[ERROR] 无法读取：{path}")


# ══════════════════════════════════════════════
# 发现 1：发布时间（星期几）对播放量的影响
# ══════════════════════════════════════════════
def finding_time_pattern(df: pd.DataFrame):
    """
    分析说明：
      检查 time 字段是否含小时。
      — 含小时（格式 YYYY-MM-DD HH:MM:SS）：按小时分组。
      — 仅有日期（格式 YYYY-MM-DD）：改做"星期几"分析，
        提取 weekday（0=周一 … 6=周日），统计各天的视频数和平均播放量。

    解读：
      周末（周五/六/日）通常是 UP 主选择投稿的高峰，
      因为受众在周末刷 B 站时间更充裕，播放量和互动率往往更高。
      若工作日中某天表现突出，可能与平台推荐算法的周期性推送有关。
    """
    out_path = os.path.join(OUTPUT_DIR, "finding_time_pattern.csv")

    if "time" not in df.columns:
        print("[发现1] time 列不存在，跳过。")
        return

    # 判断是否包含小时信息
    sample = df["time"].dropna().astype(str).iloc[0]
    has_hour = len(sample) > 10  # "YYYY-MM-DD" 长度 = 10

    if has_hour:
        # ── 按小时分组 ──────────────────────────
        df["_hour"] = pd.to_datetime(df["time"], errors="coerce").dt.hour
        group_col   = "_hour"
        label_col   = "hour"
        print("[发现1] time 含小时信息，按小时分组。")
    else:
        # ── 按星期几分组 ────────────────────────
        # 原始 time 字段仅有日期，无小时数据，改做"星期几"分析
        df["_weekday"] = pd.to_datetime(df["time"], errors="coerce").dt.weekday
        group_col = "_weekday"
        label_col = "weekday"
        print("[发现1] time 仅含日期，改做星期几分析。")

    result = (
        df.groupby(group_col)
        .agg(video_count=("view", "count"), avg_view=("view", "mean"))
        .reset_index()
        .rename(columns={group_col: label_col})
    )
    result["avg_view"] = result["avg_view"].round(0).astype(int)

    if label_col == "weekday":
        weekday_map = {0: "周一", 1: "周二", 2: "周三", 3: "周四",
                       4: "周五", 5: "周六", 6: "周日"}
        result["weekday_name"] = result["weekday"].map(weekday_map)

    result.to_csv(out_path, index=False, encoding="utf-8-sig")
    print(f"[发现1] 结果已保存：{out_path}")

    # 找最高播放量的时间段
    best_row = result.loc[result["avg_view"].idxmax()]
    if label_col == "weekday":
        best_label = best_row.get("weekday_name", str(best_row["weekday"]))
    else:
        best_label = f"{int(best_row['hour'])}:00"

    print(
        f"[发现1] 解读：平均播放量最高的发布时段是【{best_label}】"
        f"（均播放量 {best_row['avg_view']:,}），"
        "在该时段投稿竞争较少或受众在线率高，更容易获得推荐流量。"
    )

    # 清理临时列
    for col in ["_hour", "_weekday"]:
        if col in df.columns:
            df.drop(columns=[col], inplace=True)


# ══════════════════════════════════════════════
# 发现 2：标题长度 vs 播放量
# ══════════════════════════════════════════════
def finding_title_length(df: pd.DataFrame):
    """
    分析说明：
      计算每个视频标题的字符数，按区间分桶（[0-10], [10-20], [20-30], [30+]），
      统计每桶的视频数和平均播放量。

    解读：
      标题过短（≤10字）可能缺乏关键词，搜索曝光率低；
      标题过长（≥30字）可能导致显示截断，失去点击吸引力；
      15~25 字通常是 B 站标题的"甜区"，既包含核心关键词又不至于过长。
    """
    out_path = os.path.join(OUTPUT_DIR, "finding_title_length.csv")

    if "title" not in df.columns:
        print("[发现2] title 列不存在，跳过。")
        return

    df["_title_len"] = df["title"].fillna("").astype(str).str.len()

    bins   = [0, 10, 20, 30, float("inf")]
    labels = ["0-10字", "10-20字", "20-30字", "30字以上"]
    df["_len_bucket"] = pd.cut(df["_title_len"], bins=bins, labels=labels, right=False)

    result = (
        df.groupby("_len_bucket", observed=True)
        .agg(video_count=("view", "count"), avg_view=("view", "mean"))
        .reset_index()
        .rename(columns={"_len_bucket": "title_length_range"})
    )
    result["avg_view"] = result["avg_view"].round(0).astype(int)

    result.to_csv(out_path, index=False, encoding="utf-8-sig")
    print(f"[发现2] 结果已保存：{out_path}")

    best_row = result.loc[result["avg_view"].idxmax()]
    print(
        f"[发现2] 解读：标题长度在【{best_row['title_length_range']}】的视频平均播放量最高"
        f"（{best_row['avg_view']:,}）。"
        "合理的标题长度有助于关键词覆盖与用户点击欲望的平衡。"
    )

    # 清理临时列
    for col in ["_title_len", "_len_bucket"]:
        if col in df.columns:
            df.drop(columns=[col], inplace=True)


# ══════════════════════════════════════════════
# 发现 3：一键三连率分析（B 站文化特色）
# ══════════════════════════════════════════════
def finding_triple_rate(df: pd.DataFrame):
    """
    分析说明：
      B 站"一键三连"= 同时点赞 + 投币 + 收藏，是观众对内容高度认可的表现。
      定义三连率 = (like + 2*coin + favorite) / view
        — 投币成本高（每天有上限），故权重设为 2。
        — 只考虑 view > 10000 的视频，避免分母过小导致比率虚高。
      找出三连率最高的 Top10 视频。

    解读：
      高三连率视频通常是知识类、干货类、情感共鸣类内容——
      这类内容让观众愿意主动给出"认可"，而不只是被动观看。
      相较于单纯播放量高的娱乐向视频，高三连率代表更深度的用户互动。
    """
    out_path = os.path.join(OUTPUT_DIR, "finding_triple_rate.csv")

    required = ["view", "like", "coin", "favorite"]
    missing  = [c for c in required if c not in df.columns]
    if missing:
        print(f"[发现3] 缺少列 {missing}，跳过。")
        return

    # 过滤 view > 10000，避免分母过小干扰
    df_filtered = df[df["view"] > 10000].copy()
    df_filtered["triple_rate"] = (
        (df_filtered["like"] + 2 * df_filtered["coin"] + df_filtered["favorite"])
        / df_filtered["view"]
    )

    top10_cols = ["title", "view", "like", "coin", "favorite", "triple_rate", "tname"]
    top10_cols = [c for c in top10_cols if c in df_filtered.columns]
    top10 = (
        df_filtered.nlargest(10, "triple_rate")[top10_cols]
        .reset_index(drop=True)
    )
    top10["triple_rate"] = top10["triple_rate"].round(4)

    top10.to_csv(out_path, index=False, encoding="utf-8-sig")
    print(f"[发现3] 结果已保存：{out_path}")

    print("[发现3] Top10 高三连率视频：")
    for i, row in top10.iterrows():
        title_show = str(row["title"])[:35]
        cat = row.get("tname", "—")
        print(
            f"  {i+1:2d}. {title_show:<35s}"
            f"  三连率={row['triple_rate']:.4f}"
            f"  分区={cat}"
        )

    print(
        "[发现3] 解读：高三连率视频往往是知识干货、深度测评或情感共鸣类内容，"
        "观众对其价值认可度高，愿意主动给出点赞/投币/收藏的综合支持。"
        "这类内容的创作者通常拥有忠实的粉丝群体，粉丝黏性强于单纯流量型 UP 主。"
    )


# ══════════════════════════════════════════════
# 发现 4（选做）：分区 × 历史排名分布
# ══════════════════════════════════════════════
def finding_category_rank(df: pd.DataFrame):
    """
    分析说明：
      统计每个分区（tname）中：
        - 总视频数
        - 进入过 Top10 的视频数（1 <= his_rank <= 10）
        - 上榜率 = Top10 视频数 / 总视频数

    注：his_rank 为 B 站 API 返回的历史最高排名。his_rank=0 通常表示
        没有进入历史排名；本分析只把 1-10 计为 Top10。
    """
    out_path = os.path.join(OUTPUT_DIR, "finding_category_rank.csv")

    if "tname" not in df.columns or "his_rank" not in df.columns:
        print("[发现4] tname 或 his_rank 列不存在，跳过。")
        return

    df["_is_top10"] = df["his_rank"].between(1, 10)

    result = (
        df.groupby("tname")
        .agg(
            total_videos=("bvid", "count") if "bvid" in df.columns else ("view", "count"),
            top10_videos=("_is_top10", "sum"),
        )
        .reset_index()
    )
    result["top10_rate_%"] = (
        result["top10_videos"] / result["total_videos"] * 100
    ).round(2)
    result["reliable_sample"] = result["total_videos"] >= 20
    result = result.sort_values(
        ["reliable_sample", "top10_rate_%", "total_videos"],
        ascending=[False, False, False],
    )

    result.to_csv(out_path, index=False, encoding="utf-8-sig")
    print(f"[发现4] 结果已保存：{out_path}")

    reliable = result[result["reliable_sample"]]
    top3 = reliable.head(3) if not reliable.empty else result.head(3)
    top3_str = "、".join(
        [f"{r['tname']}（{r['top10_rate_%']}%）" for _, r in top3.iterrows()]
    )

    zero_rank = (df["his_rank"] == 0).mean()
    if zero_rank > 0.5:
        print(
            f"[发现4] 注：当前数据集中 {zero_rank:.1%} 的视频 his_rank=0，"
            "这些视频按未进入历史 Top10 处理。"
        )
    else:
        print(
            f"[发现4] 解读：上榜率最高的三个分区是 {top3_str}，"
            "说明这些分区的内容质量或推荐算法偏好程度相对较高。"
        )

    # 清理临时列
    if "_is_top10" in df.columns:
        df.drop(columns=["_is_top10"], inplace=True)


# ══════════════════════════════════════════════
# 主函数：依次运行所有发现
# ══════════════════════════════════════════════
def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    df = load_data(INPUT_CSV)

    print("\n" + "=" * 55)
    print("【发现 1】发布时间（星期几）对播放量的影响")
    print("=" * 55)
    finding_time_pattern(df)

    print("\n" + "=" * 55)
    print("【发现 2】标题长度 vs 播放量")
    print("=" * 55)
    finding_title_length(df)

    print("\n" + "=" * 55)
    print("【发现 3】一键三连率分析（B 站文化特色）")
    print("=" * 55)
    finding_triple_rate(df)

    print("\n" + "=" * 55)
    print("【发现 4（选做）】分区 × 历史排名分布")
    print("=" * 55)
    finding_category_rank(df)

    print("\n[INFO] 所有发现分析完成！")


if __name__ == "__main__":
    main()
