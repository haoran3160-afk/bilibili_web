"""
clustering.py — KMeans 聚类分析

输入：../04_cleaned/bilibili_all.csv
输出：
  ../08_static_result/elbow.png           — 肘部法则图
  ../08_static_result/cluster_centers.csv — 各聚类中心点 + 样本数
  ../08_static_result/videos_with_cluster.csv — 原始数据附加 cluster_id 列

注意：
  所有特征都先做 log1p 变换（因为播放量等指标是长尾分布，直接 KMeans 会
  被极端值主导），再做 StandardScaler 归一化，使各特征在同一量纲下聚类。
"""

import os
import sys
import warnings
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")          # 无头服务器环境，不显示 GUI 窗口
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")

# ─────────────────────────────────────────────
# 路径配置：使用旧数据 + 最新爬取数据合并后的全集
# ─────────────────────────────────────────────
INPUT_CSV       = "../04_cleaned/bilibili_all.csv"
OUTPUT_DIR      = "../08_static_result"
ELBOW_PNG       = os.path.join(OUTPUT_DIR, "elbow.png")
CENTERS_CSV     = os.path.join(OUTPUT_DIR, "cluster_centers.csv")
VIDEOS_CSV      = os.path.join(OUTPUT_DIR, "videos_with_cluster.csv")

# 聚类特征（7 个互动量指标）
FEATURE_COLS = ["view", "danmaku", "reply", "favorite", "coin", "share", "like"]

# 最终选定的 k 值（可根据肘部图人工调整）
K_FINAL = 4

# 肘部法则搜索范围
K_RANGE = range(2, 11)


def load_data(path: str) -> pd.DataFrame:
    for enc in ("utf-8", "utf-8-sig", "gbk", "gb18030"):
        try:
            df = pd.read_csv(path, encoding=enc)
            print(f"[INFO] 读取成功，编码={enc}，共 {len(df):,} 行")
            return df
        except (UnicodeDecodeError, LookupError):
            continue
    sys.exit(f"[ERROR] 无法读取：{path}")


def get_chinese_font():
    """尝试找一个系统中可用的中文字体，找不到则返回 None（图表会显示方块）。"""
    candidates = [
        "SimHei", "Microsoft YaHei", "WenQuanYi Micro Hei",
        "Noto Sans CJK SC", "Arial Unicode MS",
    ]
    available = {f.name for f in fm.fontManager.ttflist}
    for name in candidates:
        if name in available:
            return name
    return None


def elbow_plot(X_scaled: np.ndarray):
    """
    肘部法则：对 k=2..10 分别跑 KMeans，记录 inertia（簇内平方和）。
    如何从图上找到"肘部"的 k 值：
      - 横轴是 k，纵轴是 inertia（值越小说明簇内越紧凑）。
      - 随着 k 增大，inertia 单调下降，但下降速率会突然放缓——
        那个"折弯"的拐点就是肘部，对应的 k 即为最佳聚类数。
      - 拐点之后再增大 k，inertia 改善不明显，说明再分簇收益递减。
    """
    inertias = []
    for k in K_RANGE:
        km = KMeans(n_clusters=k, random_state=42, n_init=10)
        km.fit(X_scaled)
        inertias.append(km.inertia_)
        print(f"  k={k:2d}  inertia={km.inertia_:.2f}")

    font_name = get_chinese_font()
    if font_name:
        plt.rcParams["font.family"] = font_name
    plt.rcParams["axes.unicode_minus"] = False

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(list(K_RANGE), inertias, marker="o", linewidth=2,
            color="#4C72B0", markerfacecolor="#DD8452")
    ax.axvline(x=K_FINAL, color="red", linestyle="--", alpha=0.6,
               label=f"选定 k={K_FINAL}")
    ax.set_xlabel("聚类数 k", fontsize=13)
    ax.set_ylabel("Inertia（簇内平方和）", fontsize=13)
    ax.set_title("KMeans 肘部法则 — 确定最佳 k 值", fontsize=15)
    ax.legend(fontsize=11)
    ax.grid(True, alpha=0.3)
    plt.tight_layout()
    plt.savefig(ELBOW_PNG, dpi=150)
    plt.close()
    print(f"[INFO] 肘部图已保存：{ELBOW_PNG}")


def name_cluster(centers_df: pd.DataFrame) -> dict:
    """
    根据各聚类中心点的特征值给聚类起中文名字。

    命名依据（均在 log1p 逆变换后的原始量纲上比较）：
      - "爆款视频"  ：view 最大的那个簇，流量最高，通常是综合热榜顶部内容。
      - "高质量小众"：coin/view 比率最高（投币成本高，说明用户认可度极高），
                       但绝对播放量不一定大，常见于知识/学习类内容。
      - "互动活跃型"：danmaku/view 比率最高（弹幕多说明用户参与讨论积极），
                       常见于游戏、番剧、鬼畜等互动娱乐内容。
      - "普通内容"  ：剩余的簇，各指标处于中低水平，代表大多数日常投稿。
    """
    names = {}
    # 还原到原始量纲方便比较（中心点已是 log1p + scaled，直接用 scaled 值比较）
    raw = centers_df.copy()

    # 找各指标最高的聚类 ID
    max_view_id = raw["view"].idxmax()
    raw["coin_view_ratio"] = raw["coin"] / (raw["view"] + 1e-9)
    raw["danmaku_view_ratio"] = raw["danmaku"] / (raw["view"] + 1e-9)

    max_coin_ratio_id    = raw["coin_view_ratio"].idxmax()
    max_danmaku_ratio_id = raw["danmaku_view_ratio"].idxmax()

    assigned = set()
    for cid in raw.index:
        if cid == max_view_id and cid not in assigned:
            names[cid] = "爆款视频"
            assigned.add(cid)
        elif cid == max_coin_ratio_id and cid not in assigned:
            names[cid] = "高质量小众"
            assigned.add(cid)
        elif cid == max_danmaku_ratio_id and cid not in assigned:
            names[cid] = "互动活跃型"
            assigned.add(cid)

    # 剩余簇均命名为"普通内容"（如有多个则加编号）
    remainder = [c for c in raw.index if c not in assigned]
    for i, cid in enumerate(remainder):
        suffix = f"_{i+1}" if len(remainder) > 1 else ""
        names[cid] = f"普通内容{suffix}"

    return names


def run_clustering():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    df = load_data(INPUT_CSV)

    # ── 特征工程 ──────────────────────────────
    # 1. 取出 7 个互动量特征，丢弃含 NaN 的行
    feat_df = df[FEATURE_COLS].dropna()
    valid_idx = feat_df.index
    print(f"[INFO] 有效样本数（去掉 NaN 后）：{len(feat_df):,}")

    # 2. log1p 变换：缓解长尾分布，使极端大值的影响下降
    #    log1p(x) = ln(1+x)，x=0 时结果仍为 0，不产生负无穷
    X_log = np.log1p(feat_df.values.astype(float))

    # 3. StandardScaler 归一化：让各特征均值=0、方差=1，避免量纲差异主导距离
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X_log)

    # ── 肘部法则 ─────────────────────────────
    print("\n[肘部法则] 计算 k=2..10 的 inertia：")
    elbow_plot(X_scaled)

    # ── KMeans 聚类（k=K_FINAL）─────────────
    print(f"\n[KMeans] 使用 k={K_FINAL} 聚类……")
    km = KMeans(n_clusters=K_FINAL, random_state=42, n_init=10)
    labels = km.fit_predict(X_scaled)

    # ── 聚类中心（还原到 log1p 空间，便于解读）──
    # 逆 scaler：center_log = scaler.inverse_transform(km.cluster_centers_)
    # 再逆 log1p：expm1(x) = e^x - 1
    centers_log = scaler.inverse_transform(km.cluster_centers_)
    centers_raw = np.expm1(centers_log)           # 还原到原始量纲
    centers_df  = pd.DataFrame(centers_raw, columns=FEATURE_COLS)
    centers_df.index.name = "cluster_id"

    # 命名
    cluster_names = name_cluster(centers_df)
    centers_df["cluster_name"] = [cluster_names[i] for i in centers_df.index]

    # 样本数
    unique, counts = np.unique(labels, return_counts=True)
    size_map = dict(zip(unique, counts))
    centers_df["sample_count"] = [size_map[i] for i in centers_df.index]

    centers_df.to_csv(CENTERS_CSV, encoding="utf-8-sig")
    print(f"[INFO] 聚类中心已保存：{CENTERS_CSV}")

    # ── 打印聚类分布 ─────────────────────────
    print("\n======== 聚类样本分布 ========")
    for cid, row in centers_df.iterrows():
        print(
            f"  Cluster {cid} 「{row['cluster_name']}」"
            f"  样本数：{int(row['sample_count']):,}"
            f"  均播放量：{row['view']:,.0f}"
            f"  均投币：{row['coin']:,.0f}"
        )

    # ── 保存带 cluster_id 的完整数据 ──────────
    df_out = df.copy()
    df_out["cluster_id"] = pd.NA          # 默认 NA（NaN 行不参与聚类）
    df_out.loc[valid_idx, "cluster_id"] = labels
    df_out["cluster_name"] = df_out["cluster_id"].map(cluster_names)
    df_out.to_csv(VIDEOS_CSV, index=False, encoding="utf-8-sig")
    print(f"[INFO] 含聚类标签的数据已保存：{VIDEOS_CSV}")


if __name__ == "__main__":
    run_clustering()
