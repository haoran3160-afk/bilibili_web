# -*- coding: utf-8 -*-
import sys, io
# Windows cmd 默认 GBK 编码，强制改为 UTF-8 以支持中文打印
if sys.stdout.encoding != 'utf-8':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
"""
spark_mllib_analysis.py
=======================
阶段 6 - Spark MLlib 分类分析
目标：预测视频的历史最高排名能否进入 Top10（二分类任务）

使用方法:
    python spark_mllib_analysis.py --input ../04_cleaned/bilibili_all.txt --output ../08_static_result/
"""

import argparse
import csv
import os
import sys

import numpy as np
import pandas as pd

from pyspark.sql import SparkSession, Row
from pyspark.sql.types import (
    StructType, StructField, StringType, IntegerType
)
from pyspark.sql.functions import when, col

from pyspark.ml.feature import VectorAssembler
from pyspark.ml.stat import Correlation
from pyspark.ml.classification import (
    LogisticRegression,
    DecisionTreeClassifier,
    RandomForestClassifier,
    GBTClassifier,
)
from pyspark.ml.evaluation import (
    MulticlassClassificationEvaluator,
    BinaryClassificationEvaluator,
)

BILIBILI_COLUMNS = [
    "up", "time", "title", "desc", "view", "danmaku", "reply", "favorite",
    "coin", "share", "like", "rcmd_reason", "tname", "his_rank", "bvid", "pic",
]
NUMERIC_COLUMNS = [
    "view", "danmaku", "reply", "favorite", "coin", "share", "like", "his_rank",
]

# ---------------------------------------------------------------------------
# 1. 复用阶段 4 的 init_spark 函数（原样搬过来，保持一致性）
# ---------------------------------------------------------------------------

def init_spark(txt_path, output_dir):
    """
    创建 SparkSession 并读取数据（HDFS 路径或本地路径均可），
    构造带 schema 的 DataFrame 并注册临时视图。

    参数:
        txt_path   : 数据文件路径，例如 ../04_cleaned/bilibili_all.txt
                     或 hdfs://localhost:9000/bilibili/bilibili_all.txt
        output_dir : 结果输出目录（此处仅做预留，与 SQL 阶段保持接口一致）
    返回:
        spark, df
    """
    # SparkSession 是 Spark SQL / ML 的统一入口
    spark = SparkSession.builder \
        .appName('bilibili_mllib') \
        .master('local[*]') \
        .config("spark.sql.shuffle.partitions", "4") \
        .getOrCreate()

    # 只保留 WARN 级别日志，避免 INFO 刷屏
    spark.sparkContext.setLogLevel('WARN')

    sc = spark.sparkContext
    rdd = sc.textFile(txt_path)

    def parse_line(line):
        parts = line.split('\t')
        if len(parts) != 16:
            return None
        def to_int(s):
            try:
                return int(s)
            except ValueError:
                return 0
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

    row_rdd = rdd.map(parse_line).filter(lambda x: x is not None)

    schema = StructType([
        StructField("up",            StringType(),  True),
        StructField("time",          StringType(),  True),
        StructField("title",         StringType(),  True),
        StructField("desc",          StringType(),  True),
        StructField("view",          IntegerType(), True),
        StructField("danmaku",       IntegerType(), True),
        StructField("reply",         IntegerType(), True),
        StructField("favorite",      IntegerType(), True),
        StructField("coin",          IntegerType(), True),
        StructField("share",         IntegerType(), True),
        StructField("like",          IntegerType(), True),
        StructField("rcmd_reason",   StringType(),  True),
        StructField("tname",         StringType(),  True),
        StructField("his_rank",      IntegerType(), True),
        StructField("bvid",          StringType(),  True),
        StructField("pic",           StringType(),  True),
    ])

    df = spark.createDataFrame(row_rdd, schema)
    df.createOrReplaceTempView("data")
    return spark, df


# ---------------------------------------------------------------------------
# 2. 构造标签
# ---------------------------------------------------------------------------

def add_label(df):
    """
    给 DataFrame 添加二分类标签列 'label'。

    规则：his_rank BETWEEN 1 AND 10 → label=1（历史最高排名 Top10）
          his_rank 为 0 或大于 10     → label=0（其余）

    为什么选 Top10 作为分界？
    his_rank 是 B 站 API 返回的历史最高排名，比按文件行号模拟排名更可靠。
    预测视频能否进入 Top10，具有直接的业务价值（流量分配、内容推荐）。
    若阈值选得过大（如 Top50），正负样本差异会模糊，标签意义减弱。
    """
    print("\n" + "=" * 60)
    print("# 步骤 2：构造标签（his_rank 1-10 → label=1）")
    print("=" * 60)

    df = df.withColumn(
        "label",
        when((col("his_rank") >= 1) & (col("his_rank") <= 10), 1).otherwise(0)
    )

    # 打印正例 / 负例数量，检验数据分布
    pos = df.filter(col("label") == 1).count()
    neg = df.filter(col("label") == 0).count()
    total = pos + neg
    print(f"  正例（label=1, Top10）: {pos}  ({100*pos/total:.1f}%)")
    print(f"  负例（label=0, 其余）: {neg}  ({100*neg/total:.1f}%)")
    print(f"  总样本数            : {total}")

    # 注意：正负样本极不平衡时（如 10 vs 990），AUC 比 Accuracy 更能反映模型真实能力。
    # 这也是后续评估中我们同时报告 AUC 的原因。

    return df


# ---------------------------------------------------------------------------
# 3. 特征工程
# ---------------------------------------------------------------------------

FEATURE_COLS = ["view", "danmaku", "reply", "favorite", "coin", "share", "like"]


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


def run_sklearn_fallback(input_path, output_dir):
    """
    Generate classifier and correlation outputs without Spark when Java is absent.
    The Spark MLlib implementation remains the primary path above.
    """
    from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
    from sklearn.linear_model import LogisticRegression as SkLogisticRegression
    from sklearn.metrics import accuracy_score, roc_auc_score
    from sklearn.model_selection import train_test_split
    from sklearn.tree import DecisionTreeClassifier as SkDecisionTreeClassifier

    print("[WARN] Spark MLlib could not start. Running sklearn fallback.")
    df = load_txt_with_pandas(input_path)
    df["label"] = df["his_rank"].between(1, 10).astype(int)

    corr = df[FEATURE_COLS].corr(method="spearman").round(4)
    corr_rows = [
        {"feature_a": a, "feature_b": b, "correlation": float(corr.loc[a, b])}
        for a in FEATURE_COLS for b in FEATURE_COLS
    ]
    pd.DataFrame(corr_rows).to_csv(
        os.path.join(output_dir, "correlation.csv"), index=False, encoding="utf-8-sig"
    )

    X = np.log1p(df[FEATURE_COLS].values.astype(float))
    y = df["label"].values.astype(int)
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    models = [
        ("LogisticRegression", SkLogisticRegression(max_iter=1000, C=1.0)),
        ("DecisionTree", SkDecisionTreeClassifier(max_depth=5, random_state=42)),
        ("RandomForest", RandomForestClassifier(n_estimators=80, max_depth=5, random_state=42)),
        ("GBT", GradientBoostingClassifier(n_estimators=80, max_depth=3, random_state=42)),
    ]

    results = []
    for name, model in models:
        model.fit(X_train, y_train)
        pred = model.predict(X_test)
        if hasattr(model, "predict_proba"):
            score = model.predict_proba(X_test)[:, 1]
        else:
            score = pred
        results.append({
            "classifier": name,
            "accuracy": accuracy_score(y_test, pred),
            "auc": roc_auc_score(y_test, score),
        })

    pd.DataFrame(results)[["classifier", "accuracy", "auc"]].to_csv(
        os.path.join(output_dir, "classifier_performance.csv"),
        index=False,
        encoding="utf-8-sig",
    )
    print("  sklearn fallback results saved.")

def build_features(df):
    """
    用 VectorAssembler 将 7 个数值特征合并为向量列 'features'。

    为什么 Spark ML 需要把特征合成向量而不能用多列？
    Spark ML 的 Estimator / Transformer API 遵循统一接口约定：
    所有模型（LR、树、SVM …）只接受一个 featuresCol（默认名 'features'），
    输出一个 predictionCol。这样设计的好处是：
      1. Pipeline 可以无缝串联任意 Estimator，无需修改下游代码；
      2. Vector 内部用稀疏/稠密格式存储，比多列更省内存且运算高效；
      3. 一致的接口使超参调优（CrossValidator）可以统一处理所有模型。
    """
    print("\n" + "=" * 60)
    print("# 步骤 3：特征工程（VectorAssembler）")
    print("=" * 60)
    print(f"  特征列: {FEATURE_COLS}")

    assembler = VectorAssembler(inputCols=FEATURE_COLS, outputCol="features")
    df = assembler.transform(df)

    print("  已生成 'features' 向量列 [OK]")
    return df


# ---------------------------------------------------------------------------
# 4. 相关性分析（Spearman）
# ---------------------------------------------------------------------------

def correlation_analysis(df, output_dir):
    """
    计算 7 个特征之间的 Spearman 相关系数矩阵，保存为长格式 CSV。

    为什么选 Spearman 而不是 Pearson？
    播放量（view）、投币（coin）等指标严重右偏：
    少数爆款视频的数值极高，而绝大多数视频处于低位。
    Pearson 相关系数假设数据服从正态分布，对极端异常值非常敏感，
    一旦存在几个超高播放量样本，相关系数会被显著拉偏。
    Spearman 基于变量的秩次（排名）而非原始值，
    对单调关系的刻画更稳健，不受极端值影响。
    """
    print("\n" + "=" * 60)
    print("# 步骤 4：Spearman 相关性分析")
    print("=" * 60)

    corr_matrix = Correlation.corr(df, "features", "spearman").head()[0]
    # corr_matrix 是 DenseMatrix，转为 numpy 数组便于处理
    arr = np.array(corr_matrix.toArray())

    n = len(FEATURE_COLS)
    rows = []
    for i in range(n):
        for j in range(n):
            rows.append({
                "feature_a":   FEATURE_COLS[i],
                "feature_b":   FEATURE_COLS[j],
                "correlation": round(float(arr[i, j]), 4),
            })

    corr_df = pd.DataFrame(rows)
    out_path = os.path.join(output_dir, "correlation.csv")
    corr_df.to_csv(out_path, index=False, encoding="utf-8-sig")
    print(f"  相关矩阵已保存 → {out_path}")

    # 打印高相关对（|r| > 0.8），方便快速定位共线性问题
    high_corr = corr_df[
        (corr_df["feature_a"] < corr_df["feature_b"]) &
        (corr_df["correlation"].abs() > 0.8)
    ].sort_values("correlation", ascending=False)
    if not high_corr.empty:
        print("  高相关特征对（|r|>0.8）:")
        for _, row in high_corr.iterrows():
            print(f"    {row['feature_a']:10s} <-> {row['feature_b']:10s} : {row['correlation']:.4f}")


# ---------------------------------------------------------------------------
# 5. 训练集 / 验证集切分
# ---------------------------------------------------------------------------

def split_data(df):
    """
    随机切分 8:2 训练集与验证集。

    为什么选 8:2？
    这是机器学习中的经验比例：
    - 80% 训练集保证模型有足够的样本学习规律；
    - 20% 测试集在数据量不大（数百至数千条）时已足够评估泛化能力；
    - 若数据量极少（<200条），可考虑 K 折交叉验证替代固定切分。
    seed=42 保证每次切分结果一致，便于实验复现。
    """
    print("\n" + "=" * 60)
    print("# 步骤 5：训练集 / 验证集切分（8:2, seed=42）")
    print("=" * 60)

    train, test = df.randomSplit([0.8, 0.2], seed=42)
    print(f"  训练集: {train.count()} 条")
    print(f"  测试集: {test.count()} 条")
    return train, test


# ---------------------------------------------------------------------------
# 6. 训练 4 个分类器
# ---------------------------------------------------------------------------

def _evaluate(model, test_df, name):
    """通用评估函数：计算 accuracy 和 AUC"""
    predictions = model.transform(test_df)

    acc_eval = MulticlassClassificationEvaluator(
        labelCol="label", predictionCol="prediction", metricName="accuracy"
    )
    auc_eval = BinaryClassificationEvaluator(
        labelCol="label", rawPredictionCol="rawPrediction", metricName="areaUnderROC"
    )

    accuracy = acc_eval.evaluate(predictions)
    auc      = auc_eval.evaluate(predictions)
    return {"classifier": name, "accuracy": accuracy, "auc": auc}


def train_lr(train_df, test_df):
    """
    逻辑回归（Logistic Regression）
    原理：
      线性模型，计算各特征的加权和 z = w·x + b，
      再用 Sigmoid 函数 σ(z) = 1/(1+e^-z) 将 z 映射到 [0,1] 概率。
      训练目标是最小化交叉熵损失（对数似然）。
      优点：可解释性强，权重直接反映特征重要性；适合线性可分场景。
      缺点：无法捕捉特征间的非线性交互关系。
    """
    print("\n  [LR] 正在训练 LogisticRegression ...")
    lr = LogisticRegression(
        featuresCol="features", labelCol="label",
        maxIter=100, regParam=0.01
    )
    model = lr.fit(train_df)
    result = _evaluate(model, test_df, "LogisticRegression")
    print(f"  [LR] accuracy={result['accuracy']:.4f}, AUC={result['auc']:.4f}")
    return result


def train_dt(train_df, test_df):
    """
    决策树（Decision Tree）
    原理：
      递归地在每个节点选择信息增益（或基尼系数）最大的特征进行切分，
      直到达到最大深度或节点纯度满足条件为止，构造一棵树形决策结构。
      优点：可视化强，无需特征缩放，能处理非线性关系。
      缺点：单棵树对训练集容易过拟合，泛化能力较弱（高方差）。
    """
    print("\n  [DT] 正在训练 DecisionTreeClassifier ...")
    dt = DecisionTreeClassifier(
        featuresCol="features", labelCol="label",
        maxDepth=5, seed=42
    )
    model = dt.fit(train_df)
    result = _evaluate(model, test_df, "DecisionTree")
    print(f"  [DT] accuracy={result['accuracy']:.4f}, AUC={result['auc']:.4f}")
    return result


def train_rf(train_df, test_df):
    """
    随机森林（Random Forest）
    原理：
      Bagging 思想：并行训练多棵决策树，每棵树使用随机抽样的训练子集
      以及随机选取的特征子集（Feature Subsampling）进行构建，
      最终以多数投票（分类）或平均（回归）汇总各树预测结果。
      优点：大幅降低过拟合风险，对噪声和缺失值更鲁棒，特征重要性可量化。
      缺点：可解释性不如单棵决策树，训练时间随树的数量线性增加。
    """
    print("\n  [RF] 正在训练 RandomForestClassifier ...")
    rf = RandomForestClassifier(
        featuresCol="features", labelCol="label",
        numTrees=50, maxDepth=5, seed=42
    )
    model = rf.fit(train_df)
    result = _evaluate(model, test_df, "RandomForest")
    print(f"  [RF] accuracy={result['accuracy']:.4f}, AUC={result['auc']:.4f}")
    return result


def train_gbt(train_df, test_df):
    """
    梯度提升树（Gradient Boosted Trees）
    原理：
      Boosting 思想：串行训练多棵决策树，每一棵新树专门拟合前序模型的残差
      （即损失函数的负梯度），通过累加所有树的预测逐步逼近真实标签。
      学习率（stepSize）控制每棵树的贡献权重，防止单棵树过度主导。
      优点：在结构化数据上通常取得最高精度，对复杂非线性关系建模能力强。
      缺点：串行训练无法并行化，训练速度慢；超参数较多，调参成本高。
    """
    print("\n  [GBT] 正在训练 GBTClassifier ...")
    gbt = GBTClassifier(
        featuresCol="features", labelCol="label",
        maxIter=30, maxDepth=5, stepSize=0.1, seed=42
    )
    model = gbt.fit(train_df)
    result = _evaluate(model, test_df, "GBT")
    print(f"  [GBT] accuracy={result['accuracy']:.4f}, AUC={result['auc']:.4f}")
    return result


# ---------------------------------------------------------------------------
# 7. 保存结果 + 8. 打印对比
# ---------------------------------------------------------------------------

def save_and_print_results(results, output_dir):
    """
    将 4 个分类器的结果保存为 CSV 并在控制台打印对比表格。

    分析注释：
    - 通常 GBT / RandomForest 效果优于 LR / DT，
      因为集成方法能捕捉播放量等特征与热榜之间的非线性关系。
    - 若 GBT 准确率最高，说明播放量等指标对热榜有强非线性影响，
      Boosting 的残差修正机制能逐步精细化决策边界。
    - AUC vs Accuracy：
      当正负样本极不平衡时（如 Top10 只占总样本 ~10%），
      模型可以通过把所有样本预测为负例达到 90% Accuracy，
      但 AUC 会接近 0.5（随机），说明模型毫无区分能力。
      因此类别不平衡场景下 AUC 更可信，应优先参考。
    """
    print("\n" + "=" * 60)
    print("# 步骤 7-8：分类器性能对比")
    print("=" * 60)

    # 控制台打印
    header = f"{'分类器':<22} {'Accuracy':>10} {'AUC':>10}"
    print(header)
    print("-" * len(header))
    for r in results:
        print(f"{r['classifier']:<22} {r['accuracy']:>10.4f} {r['auc']:>10.4f}")

    # 找出最优
    best_acc = max(results, key=lambda x: x["accuracy"])
    best_auc = max(results, key=lambda x: x["auc"])
    print("-" * len(header))
    print(f"\n  [*] Accuracy 最高: {best_acc['classifier']} ({best_acc['accuracy']:.4f})")
    print(f"  [*] AUC     最高: {best_auc['classifier']} ({best_auc['auc']:.4f})")

    if best_acc["classifier"] != best_auc["classifier"]:
        print("\n  [!] Accuracy 与 AUC 最优模型不一致！")
        print("    → 在本任务中（正负样本不平衡），优先信任 AUC 更高的模型。")
    else:
        print(f"\n  → {best_auc['classifier']} 在 Accuracy 和 AUC 上均领先，为综合最优模型。")

    # 保存 CSV
    df_out = pd.DataFrame(results)[["classifier", "accuracy", "auc"]]
    out_path = os.path.join(output_dir, "classifier_performance.csv")
    df_out.to_csv(out_path, index=False, encoding="utf-8-sig")
    print(f"\n  结果已保存 → {out_path}")


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Bilibili MLlib 分类分析")
    parser.add_argument(
        "--input",
        default="../04_cleaned/bilibili_all.txt",
        help="数据文件路径（本地或 HDFS），默认读本地 bilibili_all.txt"
    )
    parser.add_argument(
        "--output",
        default="../08_static_result",
        help="CSV 输出目录，默认 ../08_static_result"
    )
    args = parser.parse_args()

    input_path = args.input
    output_dir = args.output

    os.makedirs(output_dir, exist_ok=True)

    print("\n" + "=" * 60)
    print("# Bilibili Spark MLlib 分类分析 启动")
    print(f"  输入路径: {input_path}")
    print(f"  输出目录: {output_dir}")
    print("=" * 60)

    spark = None
    try:
        # 步骤 1：读取数据
        print("\n" + "=" * 60)
        print("# 步骤 1：读取数据，构造 DataFrame")
        print("=" * 60)
        spark, df = init_spark(input_path, output_dir)
        print(f"  原始数据行数: {df.count()}")

        # 步骤 2：构造标签
        df = add_label(df)

        # 步骤 3：特征工程
        df = build_features(df)

        # 缓存，后续多次使用
        df.cache()

        # 步骤 4：相关性分析
        correlation_analysis(df, output_dir)

        # 步骤 5：切分数据集
        train_df, test_df = split_data(df)
        train_df.cache()
        test_df.cache()

        # 步骤 6：训练 4 个分类器
        print("\n" + "=" * 60)
        print("# 步骤 6：训练 4 个分类器")
        print("=" * 60)
        results = [
            train_lr(train_df, test_df),
            train_dt(train_df, test_df),
            train_rf(train_df, test_df),
            train_gbt(train_df, test_df),
        ]

        # 步骤 7-8：保存 + 打印
        save_and_print_results(results, output_dir)
    except Exception as exc:
        print(f"[WARN] Spark MLlib path failed: {exc}")
        run_sklearn_fallback(input_path, output_dir)
    finally:
        if spark is not None:
            spark.stop()

    print("\n# 全部完成 [OK]")


if __name__ == "__main__":
    main()
