"""
regression.py — 线性回归：预测视频播放量

输入：../04_cleaned/bilibili_all.csv
输出：
  ../08_static_result/regression_result.csv  — R²、MSE 及各特征系数
  ../08_static_result/regression_residual.png — 残差图

模型说明：
  目标变量：view（播放量）
  特征变量：like, coin, share, favorite
    — 排除 danmaku / reply，因为这两个指标与 view 高度同步（几乎同义），
      纳入会导致多重共线性，系数估计失真。
  变换：对特征和目标均做 log1p 变换（缓解长尾分布）。
  在 log 空间里线性回归等价于幂律关系：
    log(view+1) ≈ β₀ + β₁·log(like+1) + …
  系数解读：β=0.3 意味着 like 增加 1%，view 约增加 0.3%（弹性系数）。
"""

import os
import sys
import warnings
import numpy as np
import pandas as pd


def safe_print(text: str):
    """Windows 控制台安全打印：把无法编码的字符替换为 '?' 而不抛异常。"""
    enc = sys.stdout.encoding or "utf-8"
    print(text.encode(enc, errors="replace").decode(enc, errors="replace"))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from sklearn.linear_model import LinearRegression
from sklearn.model_selection import train_test_split
from sklearn.metrics import r2_score, mean_squared_error

warnings.filterwarnings("ignore")

# ─────────────────────────────────────────────
# 路径配置：使用旧数据 + 最新爬取数据合并后的全集
# ─────────────────────────────────────────────
INPUT_CSV     = "../04_cleaned/bilibili_all.csv"
OUTPUT_DIR    = "../08_static_result"
RESULT_CSV    = os.path.join(OUTPUT_DIR, "regression_result.csv")
RESIDUAL_PNG  = os.path.join(OUTPUT_DIR, "regression_residual.png")

TARGET_COL    = "view"
FEATURE_COLS  = ["like", "coin", "share", "favorite"]

RANDOM_STATE  = 42
TEST_SIZE     = 0.2   # 8:2 划分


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
    candidates = [
        "SimHei", "Microsoft YaHei", "WenQuanYi Micro Hei",
        "Noto Sans CJK SC", "Arial Unicode MS",
    ]
    available = {f.name for f in fm.fontManager.ttflist}
    for name in candidates:
        if name in available:
            return name
    return None


def plot_residuals(y_test_log: np.ndarray, y_pred_log: np.ndarray):
    """
    残差图（Residual Plot）：
      横轴 = 预测值（log 空间），纵轴 = 残差（真实 - 预测）。
      理想残差应随机分布在 y=0 附近，无系统性偏差（扇形/弧形趋势）。
      若出现明显的模式（如喇叭口），说明存在异方差，模型需进一步改进。
    """
    residuals = y_test_log - y_pred_log

    font_name = get_chinese_font()
    if font_name:
        plt.rcParams["font.family"] = font_name
    plt.rcParams["axes.unicode_minus"] = False

    fig, axes = plt.subplots(1, 2, figsize=(12, 5))

    # 左图：残差 vs 预测值
    ax = axes[0]
    ax.scatter(y_pred_log, residuals, alpha=0.3, s=10, color="#4C72B0")
    ax.axhline(0, color="red", linewidth=1.5, linestyle="--")
    ax.set_xlabel("预测值 log(view+1)", fontsize=12)
    ax.set_ylabel("残差（真实 - 预测）", fontsize=12)
    ax.set_title("残差 vs 预测值", fontsize=13)
    ax.grid(True, alpha=0.3)

    # 右图：残差分布直方图
    ax2 = axes[1]
    ax2.hist(residuals, bins=50, color="#DD8452", edgecolor="white", alpha=0.85)
    ax2.axvline(0, color="red", linewidth=1.5, linestyle="--")
    ax2.set_xlabel("残差", fontsize=12)
    ax2.set_ylabel("频数", fontsize=12)
    ax2.set_title("残差分布直方图", fontsize=13)
    ax2.grid(True, alpha=0.3)

    plt.suptitle("线性回归残差分析（log 空间）", fontsize=15)
    plt.tight_layout()
    plt.savefig(RESIDUAL_PNG, dpi=150)
    plt.close()
    print(f"[INFO] 残差图已保存：{RESIDUAL_PNG}")


def run_regression():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    df = load_data(INPUT_CSV)

    # ── 数据准备 ──────────────────────────────
    cols_needed = FEATURE_COLS + [TARGET_COL]
    df_clean = df[cols_needed].dropna()
    print(f"[INFO] 有效样本数（去掉 NaN 后）：{len(df_clean):,}")

    # log1p 变换：缓解长尾分布，稳定方差
    X_raw = df_clean[FEATURE_COLS].values.astype(float)
    y_raw = df_clean[TARGET_COL].values.astype(float)
    X_log = np.log1p(X_raw)
    y_log = np.log1p(y_raw)

    # ── 训练 / 测试分割（8:2）──────────────────
    X_train, X_test, y_train, y_test = train_test_split(
        X_log, y_log, test_size=TEST_SIZE, random_state=RANDOM_STATE
    )
    print(f"[INFO] 训练集：{len(X_train):,}  测试集：{len(X_test):,}")

    # ── 训练线性回归 ──────────────────────────
    model = LinearRegression()
    model.fit(X_train, y_train)
    y_pred = model.predict(X_test)

    # ── 评估指标 ──────────────────────────────
    r2  = r2_score(y_test, y_pred)
    mse = mean_squared_error(y_test, y_pred)

    safe_print(f"\n======== 回归结果 ========")
    safe_print(f"R²  = {r2:.4f}  （模型可解释测试集中 {r2*100:.1f}% 的播放量方差）")
    safe_print(f"MSE = {mse:.4f}  （log 空间均方误差）")
    safe_print(f"\n截距 β₀ = {model.intercept_:.4f}")
    safe_print("各特征系数（log 空间弹性系数）：")

    coef_rows = []
    for feat, coef in zip(FEATURE_COLS, model.coef_):
        # 解读：特征 log 增加 1（即原始特征约增加 e≈2.72 倍），
        #       view 的 log 增加 coef 个单位，即原始 view 约增加 (e^coef - 1)*100%
        pct = (np.expm1(coef)) * 100
        safe_print(f"  {feat:10s}: β = {coef:+.4f}  ->  该特征每增加 1 对数单位，view 约变化 {pct:+.1f}%")
        coef_rows.append({"feature": feat, "coefficient": round(coef, 6),
                          "view_change_%_per_log_unit": round(pct, 2)})

    # 讨论
    # R² 告诉我们什么？
    #   R²=0.xx 表示模型能解释测试集播放量对数方差的 xx%。
    #   R² 越接近 1 说明特征对播放量的线性解释力越强。
    #   本模型在 log 空间拟合，R² 通常比原始空间高，因为 log 变换减弱了极端値影响。
    #
    # 哪个特征预测力最强？
    #   系数绝对値最大的特征对 view 影响最显著。
    #   在 B 站数据中，like（点赞）通常与 view 关联最紧密，
    #   coin（投币）次之，share 和 favorite 可能相对较弱。
    #
    # 模型局限性：
    #   1. 相关 != 因果：高点赞/高播放可能都是内容热度的结果，
    #      而非点赞“导致”播放量提升。
    #   2. 话题性、发布时机、UP 主粉丝数等重要特征未纳入，
    #      导致模型解释力不完整。
    #   3. 线性假设：实际关系可能是非线性的，
    #      log 变换只是近似缓解，不能完全解决。
    #   4. 模型不适合预测冷启动视频（发布初期没有点赞/投币数据时无法预测）。

    # 打印最强特征
    max_coef_feat = FEATURE_COLS[int(np.argmax(np.abs(model.coef_)))]
    safe_print(f"\n最强预测特征：{max_coef_feat}（系数绝对値最大）")

    # ── 保存结果 ──────────────────────────────
    summary_row = {
        "metric":      "model_performance",
        "feature":     "—",
        "R2":          round(r2, 6),
        "MSE_log":     round(mse, 6),
        "coefficient": None,
        "view_change_%_per_log_unit": None,
    }
    coef_rows_full = []
    for row in coef_rows:
        coef_rows_full.append({
            "metric":      "feature_coefficient",
            "feature":     row["feature"],
            "R2":          None,
            "MSE_log":     None,
            "coefficient": row["coefficient"],
            "view_change_%_per_log_unit": row["view_change_%_per_log_unit"],
        })

    result_df = pd.DataFrame([summary_row] + coef_rows_full)
    result_df.to_csv(RESULT_CSV, index=False, encoding="utf-8-sig")
    print(f"\n[INFO] 回归结果已保存：{RESULT_CSV}")

    # ── 残差图 ────────────────────────────────
    plot_residuals(y_test, y_pred)


if __name__ == "__main__":
    run_regression()
