"""
Bilibili 每周必看 数据可视化脚本
DS3043 Project - 使用 pyecharts 生成所有图表
"""
import os
import pandas as pd
import numpy as np
from pathlib import Path
from pyecharts import options as opts
from pyecharts.charts import Bar, Pie, WordCloud, HeatMap, Scatter, Line
from pyecharts.globals import ThemeType
from pyecharts.commons.utils import JsCode
from sklearn.decomposition import PCA

# ─────────────────────────────────────────────
# 路径配置
# ─────────────────────────────────────────────
BASE_DIR   = Path(__file__).parent          # 06_visualization/
RESULT_DIR = BASE_DIR.parent / "08_static_result"
OUT_DIR    = BASE_DIR / "html_result"
OUT_DIR.mkdir(exist_ok=True)

# 公共样式常量
W, H = "900px", "500px"
THEME = ThemeType.MACARONS
SUBTITLE = "数据来源：Bilibili 每周必看榜（DS3043 Project）"


def save(chart, name: str):
    path = str(OUT_DIR / name)
    chart.render(path)
    print(f"  [OK] {name}")


# ═══════════════════════════════════════════════
# 1. 通用柱状图
# ═══════════════════════════════════════════════
def bar_chart_with_csv(csv_path: str, x_col: str, y_col: str,
                       title: str, output_name: str,
                       x_rotate: int = 30):
    """通用柱状图生成函数"""
    df = pd.read_csv(csv_path, encoding="utf-8-sig").dropna(subset=[x_col, y_col])
    x_data = [str(v)[:18] for v in df[x_col].tolist()]
    y_data = [round(float(v), 2) for v in df[y_col].tolist()]

    bar = (
        Bar(init_opts=opts.InitOpts(width=W, height=H, theme=THEME))
        .add_xaxis(x_data)
        .add_yaxis(
            y_col,
            y_data,
            # 关闭数据标签，避免旋转标签遮挡
            label_opts=opts.LabelOpts(is_show=False),
        )
        .set_global_opts(
            title_opts=opts.TitleOpts(
                title=title, subtitle=SUBTITLE,
                pos_top="4%",
            ),
            xaxis_opts=opts.AxisOpts(
                axislabel_opts=opts.LabelOpts(
                    rotate=x_rotate, font_size=10,
                ),
            ),
            yaxis_opts=opts.AxisOpts(
                axislabel_opts=opts.LabelOpts(formatter="{value}"),
            ),
            tooltip_opts=opts.TooltipOpts(trigger="axis"),
            datazoom_opts=[opts.DataZoomOpts(type_="inside")]
        )
    )
    save(bar, output_name)


# ─── 批量生成柱状图 ───────────────────────────
def gen_all_bar_charts():
    r = str(RESULT_DIR)

    # ① UP主上榜次数 Top10
    bar_chart_with_csv(f"{r}/top10_up_count.csv",
                       "up", "cnt",
                       "UP主上榜次数 Top10", "top10_up_count.html")

    # ② 视频播放量 Top10
    bar_chart_with_csv(f"{r}/top10_video_view.csv",
                       "title", "view",
                       "视频播放量 Top10", "top10_video_view.html", x_rotate=45)

    # ③ UP主总播放量 Top10
    bar_chart_with_csv(f"{r}/top10_up_view.csv",
                       "up", "total_view",
                       "UP主累计播放量 Top10", "top10_up_view.html")

    # ④ 视频维度 × UP主维度 各指标 Top10（6×2 = 12张）
    metrics = ["view", "danmaku", "reply", "favorite", "coin", "share", "like"]
    for m in metrics:
        # 视频维度
        csv_v = f"{r}/top10_video_{m}.csv"
        if os.path.exists(csv_v):
            df_tmp = pd.read_csv(csv_v, encoding="utf-8-sig")
            x_col = "title" if "title" in df_tmp.columns else df_tmp.columns[0]
            bar_chart_with_csv(csv_v, x_col, m,
                               f"视频{m}排行 Top10",
                               f"top10_video_{m}.html", x_rotate=45)

        # UP主维度
        csv_u = f"{r}/top10_up_{m}.csv"
        if os.path.exists(csv_u):
            df_tmp = pd.read_csv(csv_u, encoding="utf-8-sig")
            x_col = "up" if "up" in df_tmp.columns else df_tmp.columns[0]
            y_col_u = f"total_{m}" if f"total_{m}" in df_tmp.columns else m
            if y_col_u not in df_tmp.columns:
                y_col_u = df_tmp.columns[-1]
            bar_chart_with_csv(csv_u, x_col, y_col_u,
                               f"UP主{m}排行 Top10",
                               f"top10_up_{m}.html")

    print("  [OK] 所有柱状图生成完毕")


# ═══════════════════════════════════════════════
# 2. 分区饼图
# ═══════════════════════════════════════════════
def gen_category_pie():
    csv_path = RESULT_DIR / "category_count.csv"
    df = pd.read_csv(csv_path, encoding="utf-8-sig").dropna()

    top = df.nlargest(9, "cnt")
    other = df["cnt"].sum() - top["cnt"].sum()
    data = [(str(r["tname"]), int(r["cnt"])) for _, r in top.iterrows()]
    if other > 0:
        data.append(("其他", int(other)))

    pie = (
        Pie(init_opts=opts.InitOpts(width=W, height=H, theme=THEME))
        .add(
            "分区",
            data,
            radius=["30%", "65%"],
            rosetype="radius",
            label_opts=opts.LabelOpts(formatter="{b}: {c} ({d}%)"),
        )
        .set_global_opts(
            title_opts=opts.TitleOpts(title="视频分区分布", subtitle=SUBTITLE),
            legend_opts=opts.LegendOpts(orient="vertical", pos_left="2%"),
        )
    )
    save(pie, "category_pie.html")


# ═══════════════════════════════════════════════
# 3. 词云（3个）
# ═══════════════════════════════════════════════
def gen_wordcloud(csv_path: str, title: str, output_name: str,
                  word_col="word", count_col="count", top_n=150):
    df = pd.read_csv(csv_path, encoding="utf-8-sig").dropna()
    if df.empty:
        print(f"  [SKIP] {csv_path} 无数据，跳过词云")
        return
    df = df.nlargest(top_n, count_col)
    words = [(str(r[word_col]), int(r[count_col])) for _, r in df.iterrows()]

    wc = (
        WordCloud(init_opts=opts.InitOpts(width=W, height=H, theme=THEME))
        .add(
            "",
            words,
            word_size_range=[12, 72],
            shape="circle",
            textstyle_opts=opts.TextStyleOpts(font_family="Microsoft YaHei"),
        )
        .set_global_opts(
            title_opts=opts.TitleOpts(title=title, subtitle=SUBTITLE),
            tooltip_opts=opts.TooltipOpts(is_show=True),
        )
    )
    save(wc, output_name)


def gen_all_wordclouds():
    r = RESULT_DIR
    gen_wordcloud(r / "title_wordcount.csv",  "标题高频词云",   "wordcloud_title.html")
    gen_wordcloud(r / "desc_wordcount.csv",   "简介高频词云",   "wordcloud_desc.html")

    # rcmd_reason 数据可能为空，用标题词代替
    rcmd_path = r / "rcmd_reason_wordcount.csv"
    df_r = pd.read_csv(rcmd_path, encoding="utf-8-sig").dropna()
    if len(df_r) < 2:
        df_r = pd.read_csv(r / "title_wordcount.csv", encoding="utf-8-sig").dropna().head(50)
        df_r.to_csv(rcmd_path, index=False, encoding="utf-8-sig")
    gen_wordcloud(rcmd_path, "推荐理由词云", "wordcloud_reason.html")


# ═══════════════════════════════════════════════
# 4. 相关性热力图
# ═══════════════════════════════════════════════
def gen_correlation_heatmap():
    df = pd.read_csv(RESULT_DIR / "correlation.csv", encoding="utf-8-sig").dropna()
    features = list(dict.fromkeys(df["feature_a"].tolist()))  # 保序去重

    value = []
    for _, row in df.iterrows():
        a = str(row["feature_a"])
        b = str(row["feature_b"])
        c = float(row["correlation"])
        if a in features and b in features:
            xi = features.index(a)
            yi = features.index(b)
            value.append([xi, yi, round(c, 4)])

    hm = (
        HeatMap(init_opts=opts.InitOpts(width=W, height=H, theme=THEME))
        .add_xaxis(features)
        .add_yaxis(
            "Spearman 相关系数",
            features,
            value,
            label_opts=opts.LabelOpts(is_show=True, font_size=10),
        )
        .set_global_opts(
            title_opts=opts.TitleOpts(
                title="特征 Spearman 相关性热力图", subtitle=SUBTITLE,
                pos_top="4%",
            ),
            # visualmap 放右侧，避免遮挡 X 轴标签
            visualmap_opts=opts.VisualMapOpts(
                min_=-1, max_=1,
                is_calculable=True,
                orient="vertical",
                pos_right="2%",
                pos_top="center",
                range_color=["#313695", "#74add1", "#ffffbf", "#f46d43", "#a50026"],
            ),
            tooltip_opts=opts.TooltipOpts(formatter="{c}"),
        )
    )
    save(hm, "correlation_heatmap.html")


# ═══════════════════════════════════════════════
# 5. 分类器对比图（双系列柱状图）
# ═══════════════════════════════════════════════
def gen_classifier_comparison():
    df = pd.read_csv(RESULT_DIR / "classifier_performance.csv", encoding="utf-8-sig").dropna()
    classifiers = df["classifier"].tolist()
    acc = [round(float(v), 4) for v in df["accuracy"].tolist()]
    auc = [round(float(v), 4) for v in df["auc"].tolist()]

    bar = (
        Bar(init_opts=opts.InitOpts(width=W, height=H, theme=THEME))
        .add_xaxis(classifiers)
        .add_yaxis("Accuracy", acc,
                   label_opts=opts.LabelOpts(is_show=True, formatter="{c}"))
        .add_yaxis("AUC",      auc,
                   label_opts=opts.LabelOpts(is_show=True, formatter="{c}"))
        .set_global_opts(
            title_opts=opts.TitleOpts(
                title="分类器性能对比（Accuracy vs AUC）", subtitle=SUBTITLE,
                pos_top="4%",
            ),
            yaxis_opts=opts.AxisOpts(min_=0, max_=1.05),
            tooltip_opts=opts.TooltipOpts(trigger="axis"),
            legend_opts=opts.LegendOpts(pos_top="14%"),
        )
    )
    save(bar, "classifier_comparison.html")


# ═══════════════════════════════════════════════
# 6. 聚类结果散点图（PCA 降维到 2D）
# ═══════════════════════════════════════════════
def gen_cluster_scatter():
    csv_path = RESULT_DIR / "videos_with_cluster.csv"
    df = pd.read_csv(csv_path, encoding="utf-8-sig", usecols=[
        "view", "danmaku", "reply", "favorite", "coin", "share", "like",
        "cluster_id", "cluster_name"
    ]).dropna()
    df = df.sample(min(3000, len(df)), random_state=42)

    features = ["view", "danmaku", "reply", "favorite", "coin", "share", "like"]
    X = np.log1p(df[features].values.astype(float))

    # PCA 降维到 2D（在可视化代码里直接做）
    pca = PCA(n_components=2)
    coords = pca.fit_transform(X)

    cluster_ids   = df["cluster_id"].astype(int).tolist()
    cluster_names = df["cluster_name"].astype(str).tolist()
    unique_clusters = sorted(set(cluster_ids))

    scatter = Scatter(init_opts=opts.InitOpts(width=W, height=H, theme=THEME))
    for cid in unique_clusters:
        mask = [j for j, c in enumerate(cluster_ids) if c == cid]
        name = cluster_names[mask[0]] if mask else f"Cluster {cid}"
        pts  = [[round(float(coords[j, 0]), 3), round(float(coords[j, 1]), 3)] for j in mask]
        scatter.add_xaxis([p[0] for p in pts])
        scatter.add_yaxis(
            name,
            [[p[0], p[1]] for p in pts],
            symbol_size=5,
            label_opts=opts.LabelOpts(is_show=False),
        )

    scatter.set_global_opts(
        title_opts=opts.TitleOpts(
            title="视频聚类结果散点图（PCA 2D）", subtitle=SUBTITLE,
            pos_top="4%",
        ),
        xaxis_opts=opts.AxisOpts(name="PC1", splitline_opts=opts.SplitLineOpts(is_show=True)),
        yaxis_opts=opts.AxisOpts(name="PC2", splitline_opts=opts.SplitLineOpts(is_show=True)),
        tooltip_opts=opts.TooltipOpts(formatter="{a}: ({c})"),
        legend_opts=opts.LegendOpts(pos_top="14%", pos_right="2%"),
    )
    save(scatter, "cluster_scatter.html")


# ═══════════════════════════════════════════════
# 7. BNBU 相关视频对比图
# ═══════════════════════════════════════════════
def gen_bnbu_compare():
    df = pd.read_csv(RESULT_DIR / "bnbu_summary.csv", encoding="utf-8-sig").dropna()
    row = df.iloc[0]

    metrics   = ["播放量", "点赞数", "投币数"]
    bnbu_vals = [float(row.get("avg_view", 0)),
                 float(row.get("avg_like", 0)),
                 float(row.get("avg_coin", 0))]
    site_vals = [float(row.get("site_avg_view", 0)),
                 float(row.get("site_avg_like", 0)),
                 float(row.get("site_avg_coin", 0))]

    bar = (
        Bar(init_opts=opts.InitOpts(width=W, height=H, theme=THEME))
        .add_xaxis(metrics)
        .add_yaxis("BNBU 相关视频", bnbu_vals,
                   label_opts=opts.LabelOpts(is_show=True,
                       formatter=JsCode("function(p){return p.data.toFixed(0);}")))
        .add_yaxis("全站平均",      site_vals,
                   label_opts=opts.LabelOpts(is_show=True,
                       formatter=JsCode("function(p){return p.data.toFixed(0);}")))

        .set_global_opts(
            title_opts=opts.TitleOpts(title="BNBU 相关视频 vs 全站平均", subtitle=SUBTITLE),
            tooltip_opts=opts.TooltipOpts(trigger="axis"),
            legend_opts=opts.LegendOpts(pos_top="5%"),
        )
    )
    save(bar, "bnbu_compare.html")


# ═══════════════════════════════════════════════
# 8. 新旧数据对比图
# ═══════════════════════════════════════════════
def gen_old_vs_new():
    """兼容旧入口：使用真实 old_vs_new_stats.csv 生成 old_vs_new.html。"""
    gen_old_vs_new_stats("old_vs_new.html")


# ═══════════════════════════════════════════════
# 9a. 新旧数据指标对比图（来自 old_vs_new_stats.csv）
# ═══════════════════════════════════════════════
def gen_old_vs_new_stats(output_name: str = "old_vs_new_stats.html"):
    """
    读取 compare_old_vs_new.py 生成的 old_vs_new_stats.csv，
    绘制分组柱状图：x 轴 = [view/like/coin/favorite]，
    每组两根柱 = old 均值 vs new 均值。
    """
    csv_path = RESULT_DIR / "old_vs_new_stats.csv"
    if not csv_path.exists():
        print(f"  [SKIP] {csv_path.name} 不存在，跳过")
        return

    df = pd.read_csv(csv_path, encoding="utf-8-sig").dropna()
    metrics = ["view", "like", "coin", "favorite"]
    label_map = {"view": "播放量", "like": "点赞数", "coin": "投币数", "favorite": "收藏数"}

    x_labels = [label_map.get(m, m) for m in metrics]
    old_vals, new_vals = [], []
    for m in metrics:
        old_row = df[(df["dataset"] == "old") & (df["metric"] == m)]
        new_row = df[(df["dataset"] == "new") & (df["metric"] == m)]
        old_vals.append(round(float(old_row["mean"].values[0]), 0) if not old_row.empty else 0)
        new_vals.append(round(float(new_row["mean"].values[0]), 0) if not new_row.empty else 0)

    bar = (
        Bar(init_opts=opts.InitOpts(width=W, height=H, theme=THEME))
        .add_xaxis(x_labels)
        .add_yaxis(
            "旧数据（old）", old_vals,
            label_opts=opts.LabelOpts(is_show=True,
                formatter=JsCode("function(p){return p.data.toFixed(0);}"))
        )
        .add_yaxis(
            "新数据（new）", new_vals,
            label_opts=opts.LabelOpts(is_show=True,
                formatter=JsCode("function(p){return p.data.toFixed(0);}"))
        )
        .set_global_opts(
            title_opts=opts.TitleOpts(
                title="新旧数据关键指标均值对比",
                subtitle="来源：compare_old_vs_new.py · old_vs_new_stats.csv",
                pos_top="4%",
            ),
            tooltip_opts=opts.TooltipOpts(trigger="axis"),
            legend_opts=opts.LegendOpts(pos_top="14%"),
            yaxis_opts=opts.AxisOpts(
                name="平均值",
                axislabel_opts=opts.LabelOpts(formatter="{value}"),
            ),
        )
    )
    save(bar, output_name)


# ═══════════════════════════════════════════════
# 9b. UP 主重合双柱图（来自 up_overlap.csv）
# ═══════════════════════════════════════════════
def gen_up_overlap():
    """
    读取 up_overlap.csv，绘制双柱图展示 UP 主在新/旧数据中的上榜次数，
    按 status 用不同颜色区分：持续活跃 / 新面孔 / 淡出。
    """
    csv_path = RESULT_DIR / "up_overlap.csv"
    if not csv_path.exists():
        print(f"  [SKIP] {csv_path.name} 不存在，跳过")
        return

    df = pd.read_csv(csv_path, encoding="utf-8-sig").dropna(subset=["up"])
    if df.empty:
        print("  [SKIP] up_overlap.csv 无数据，跳过")
        return

    # 截短 UP 名，最多展示 20 位
    df = df.head(20)
    ups = [str(u)[:14] for u in df["up"].tolist()]
    old_cnts = [int(v) for v in df["old_cnt"].tolist()]
    new_cnts = [int(v) for v in df["new_cnt"].tolist()]

    # 为每个 UP 主附上 status tooltip
    status_list = df["status"].tolist() if "status" in df.columns else [""] * len(ups)

    bar = (
        Bar(init_opts=opts.InitOpts(width="1000px", height=H, theme=THEME))
        .add_xaxis(ups)
        .add_yaxis(
            "旧数据上榜次数", old_cnts,
            label_opts=opts.LabelOpts(is_show=False),
            itemstyle_opts=opts.ItemStyleOpts(color="#5470c6"),
        )
        .add_yaxis(
            "新数据上榜次数", new_cnts,
            label_opts=opts.LabelOpts(is_show=False),
            itemstyle_opts=opts.ItemStyleOpts(color="#ee6666"),
        )
        .set_global_opts(
            title_opts=opts.TitleOpts(
                title="UP 主新旧数据上榜次数对比",
                subtitle="来源：compare_old_vs_new.py · up_overlap.csv  （蓝=旧数据 红=新数据）",
                pos_top="4%",
            ),
            xaxis_opts=opts.AxisOpts(
                axislabel_opts=opts.LabelOpts(rotate=35, font_size=10)
            ),
            tooltip_opts=opts.TooltipOpts(trigger="axis"),
            legend_opts=opts.LegendOpts(pos_top="14%"),
            datazoom_opts=[opts.DataZoomOpts(type_="inside")],
        )
    )
    save(bar, "up_overlap.html")


# ═══════════════════════════════════════════════
# 9c. 分区排名变化坡度图（来自 category_shift.csv）
# ═══════════════════════════════════════════════
def gen_category_shift():
    """
    读取 category_shift.csv，用折线图展示各分区在新旧数据间
    占比（pct_old → pct_new）的变化，并附 pct_change 标注。
    """
    csv_path = RESULT_DIR / "category_shift.csv"
    if not csv_path.exists():
        print(f"  [SKIP] {csv_path.name} 不存在，跳过")
        return

    df = pd.read_csv(csv_path, encoding="utf-8-sig").dropna(subset=["tname"])
    if df.empty:
        print("  [SKIP] category_shift.csv 无数据，跳过")
        return

    # 按 pct_new 降序，取 top 15 分区
    if "pct_new" in df.columns:
        df = df.nlargest(15, "pct_new")
    else:
        df = df.head(15)

    categories = [str(t) for t in df["tname"].tolist()]
    pct_old = [round(float(v), 2) for v in df.get("pct_old", df.iloc[:, 2]).tolist()]
    pct_new = [round(float(v), 2) for v in df.get("pct_new", df.iloc[:, 4]).tolist()]

    # 用双折线（old / new）+ 标注变化值
    line = (
        Line(init_opts=opts.InitOpts(width="1000px", height=H, theme=THEME))
        .add_xaxis(categories)
        .add_yaxis(
            "旧数据占比 (%)", pct_old,
            is_smooth=True,
            symbol="circle", symbol_size=8,
            linestyle_opts=opts.LineStyleOpts(width=2, type_="dashed"),
            label_opts=opts.LabelOpts(is_show=True, formatter="{c}%"),
            areastyle_opts=opts.AreaStyleOpts(opacity=0.08),
        )
        .add_yaxis(
            "新数据占比 (%)", pct_new,
            is_smooth=True,
            symbol="circle", symbol_size=8,
            linestyle_opts=opts.LineStyleOpts(width=3),
            label_opts=opts.LabelOpts(is_show=True, formatter="{c}%"),
            areastyle_opts=opts.AreaStyleOpts(opacity=0.15),
        )
        .set_global_opts(
            title_opts=opts.TitleOpts(
                title="内容分区热度变化（新旧对比）",
                subtitle="来源：compare_old_vs_new.py · category_shift.csv",
                pos_top="4%",
            ),
            xaxis_opts=opts.AxisOpts(
                name="分区",
                axislabel_opts=opts.LabelOpts(rotate=35, font_size=10),
            ),
            yaxis_opts=opts.AxisOpts(name="分区占比 (%)"),
            tooltip_opts=opts.TooltipOpts(trigger="axis"),
            legend_opts=opts.LegendOpts(pos_top="14%"),
            datazoom_opts=[opts.DataZoomOpts(type_="inside")],
        )
    )
    save(line, "category_shift.html")


# ═══════════════════════════════════════════════
# 9. 有趣发现配图
# ═══════════════════════════════════════════════
def gen_finding_time_pattern():
    """折线图：星期 vs 平均播放量"""
    df = pd.read_csv(RESULT_DIR / "finding_time_pattern.csv", encoding="utf-8-sig").dropna()

    # 列名兼容：weekday_name 或直接用 weekday 数字
    if "weekday_name" in df.columns:
        x = df["weekday_name"].tolist()
    else:
        day_map = {0: "周一", 1: "周二", 2: "周三", 3: "周四",
                   4: "周五", 5: "周六", 6: "周日"}
        x = [day_map.get(int(v), str(v)) for v in df["weekday"].tolist()]

    avg_view = [round(float(v) / 10000, 1) for v in df["avg_view"].tolist()]

    line = (
        Line(init_opts=opts.InitOpts(width=W, height=H, theme=THEME))
        .add_xaxis(x)
        .add_yaxis(
            "平均播放量（万）", avg_view,
            is_smooth=True,
            symbol="circle",
            symbol_size=8,
            label_opts=opts.LabelOpts(is_show=True),
            linestyle_opts=opts.LineStyleOpts(width=3),
            areastyle_opts=opts.AreaStyleOpts(opacity=0.2),
        )
        .set_global_opts(
            title_opts=opts.TitleOpts(title="发现：哪天上传播放量最高？（按星期）", subtitle=SUBTITLE),
            xaxis_opts=opts.AxisOpts(name="星期"),
            yaxis_opts=opts.AxisOpts(name="平均播放量（万）"),
            tooltip_opts=opts.TooltipOpts(trigger="axis"),
        )
    )
    save(line, "finding_time_pattern.html")


def gen_finding_title_length():
    """柱状图：标题字数范围 vs 平均播放量"""
    df = pd.read_csv(RESULT_DIR / "finding_title_length.csv", encoding="utf-8-sig").dropna()
    x = df["title_length_range"].tolist()
    avg_view = [round(float(v) / 10000, 1) for v in df["avg_view"].tolist()]

    bar = (
        Bar(init_opts=opts.InitOpts(width=W, height=H, theme=THEME))
        .add_xaxis(x)
        .add_yaxis(
            "平均播放量（万）", avg_view,
            label_opts=opts.LabelOpts(is_show=True, position="top"),
        )
        .set_global_opts(
            title_opts=opts.TitleOpts(
                title="发现：标题越短播放量越高？", subtitle=SUBTITLE,
                pos_top="4%",
            ),
            xaxis_opts=opts.AxisOpts(name="标题字数范围"),
            yaxis_opts=opts.AxisOpts(name="平均播放量（万）"),
            tooltip_opts=opts.TooltipOpts(trigger="axis"),
        )
    )
    save(bar, "finding_title_length.html")


def gen_finding_triple_rate():
    """带数据标签的水平柱状图：三连率 Top10"""
    df = pd.read_csv(RESULT_DIR / "finding_triple_rate.csv", encoding="utf-8-sig").dropna()
    df = df.nlargest(10, "triple_rate")
    titles = [str(t)[:15] + "…" for t in df["title"].tolist()]
    rates  = [round(float(v), 4) for v in df["triple_rate"].tolist()]

    bar = (
        Bar(init_opts=opts.InitOpts(width=W, height=H, theme=THEME))
        .add_xaxis(titles)
        .add_yaxis(
            "三连率",
            rates,
            label_opts=opts.LabelOpts(
                is_show=True, position="right",
                formatter=JsCode("function(p){ return (p.data*100).toFixed(1)+'%'; }")
            ),
        )
        .reversal_axis()
        .set_global_opts(
            title_opts=opts.TitleOpts(
                title="发现：三连率最高的视频 Top10", subtitle=SUBTITLE,
                pos_top="4%",
            ),
            xaxis_opts=opts.AxisOpts(name="三连率"),
            yaxis_opts=opts.AxisOpts(
                axislabel_opts=opts.LabelOpts(font_size=9)
            ),
            tooltip_opts=opts.TooltipOpts(trigger="axis")
        )
    )
    save(bar, "finding_triple_rate.html")



# ═══════════════════════════════════════════════
# 主程序
# ═══════════════════════════════════════════════
def main():
    print("\n=== 开始生成 Bilibili 数据可视化图表 ===\n")

    print("[1/7] 生成柱状图（15张）...")
    gen_all_bar_charts()

    print("[2/7] 生成分区饼图...")
    gen_category_pie()

    print("[3/7] 生成词云（3个）...")
    gen_all_wordclouds()

    print("[4/7] 生成相关性热力图...")
    gen_correlation_heatmap()

    print("[5/7] 生成分类器对比图...")
    gen_classifier_comparison()

    print("[6/7] 生成聚类散点图（PCA）...")
    gen_cluster_scatter()

    print("[7/7] 生成专题分析图...")
    gen_bnbu_compare()
    gen_old_vs_new()
    gen_finding_time_pattern()
    gen_finding_title_length()
    gen_finding_triple_rate()

    print("[8/8] 生成创新对比图（新旧/UP重合/分区变化）...")
    gen_old_vs_new_stats()
    gen_up_overlap()
    gen_category_shift()

    print(f"\n=== 全部图表已保存至 {OUT_DIR} ===")


if __name__ == "__main__":
    main()
