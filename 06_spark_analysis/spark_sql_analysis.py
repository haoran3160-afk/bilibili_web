import argparse
import csv
import os
import shutil
import jieba
import pandas as pd
from pyspark.sql import SparkSession
from pyspark.sql.types import StructType, StructField, StringType, IntegerType
from pyspark.sql import Row

BILIBILI_COLUMNS = [
    "up", "time", "title", "desc", "view", "danmaku", "reply", "favorite",
    "coin", "share", "like", "rcmd_reason", "tname", "his_rank", "bvid", "pic",
]
NUMERIC_COLUMNS = [
    "view", "danmaku", "reply", "favorite", "coin", "share", "like", "his_rank",
]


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


def save_word_counts_from_series(series, output_path):
    stopwords_path = os.path.join("..", "03_preprocess", "chineseStopWords.txt")
    stopwords = set()
    if os.path.exists(stopwords_path):
        with open(stopwords_path, "r", encoding="utf-8") as f:
            stopwords = {line.strip() for line in f}

    counts = {}
    for text in series.fillna("").astype(str):
        for word in pretty_cut(text, stopwords):
            counts[word] = counts.get(word, 0) + 1

    rows = sorted(counts.items(), key=lambda x: x[1], reverse=True)[:300]
    pd.DataFrame(rows, columns=["word", "count"]).to_csv(
        output_path, index=False, encoding="utf-8-sig"
    )


def run_pandas_fallback(input_path, output_dir):
    """
    Produce the same CSV outputs as the Spark SQL path when Java/Spark is absent.
    The project still keeps the Spark implementation above; this fallback makes
    local verification reproducible on machines without a Java runtime.
    """
    print("[WARN] Spark could not start. Running pandas fallback for local verification.")
    df = load_txt_with_pandas(input_path)

    df.sort_values("view", ascending=False).head(10)[["title", "up", "view"]].to_csv(
        os.path.join(output_dir, "top10_video_view.csv"), index=False, encoding="utf-8-sig"
    )
    df.groupby("up").size().reset_index(name="cnt").sort_values(
        "cnt", ascending=False
    ).head(10).to_csv(os.path.join(output_dir, "top10_up_count.csv"), index=False, encoding="utf-8-sig")
    df.groupby("up", as_index=False)["view"].sum().rename(
        columns={"view": "total_view"}
    ).sort_values("total_view", ascending=False).head(10).to_csv(
        os.path.join(output_dir, "top10_up_view.csv"), index=False, encoding="utf-8-sig"
    )

    for metric in ["danmaku", "reply", "favorite", "coin", "share", "like"]:
        df.sort_values(metric, ascending=False).head(10)[["title", "up", metric]].to_csv(
            os.path.join(output_dir, f"top10_video_{metric}.csv"),
            index=False,
            encoding="utf-8-sig",
        )
        df.groupby("up", as_index=False)[metric].sum().rename(
            columns={metric: f"total_{metric}"}
        ).sort_values(f"total_{metric}", ascending=False).head(10).to_csv(
            os.path.join(output_dir, f"top10_up_{metric}.csv"),
            index=False,
            encoding="utf-8-sig",
        )

    df.groupby("tname").size().reset_index(name="cnt").sort_values(
        "cnt", ascending=False
    ).to_csv(os.path.join(output_dir, "category_count.csv"), index=False, encoding="utf-8-sig")

    for field in ["title", "desc", "rcmd_reason"]:
        save_word_counts_from_series(
            df[field], os.path.join(output_dir, f"{field}_wordcount.csv")
        )

def init_spark(txt_hdfs_path, output_dir):
    """
    创建 SparkSession 并读取 HDFS 数据，构造 DataFrame 并注册临时视图。
    
    参数:
        txt_hdfs_path: 数据文件路径，例如 ../04_cleaned/bilibili_all.txt
        output_dir: 结果 CSV 输出目录，例如 ../08_static_result
    
    返回: spark, df
    """
    # 1. 创建 SparkSession，appName='bilibili_sql'，master='local[*]'
    #    设置 spark.sql.shuffle.partitions=4（本地跑不需要太多分区）
    # SparkSession 是 Spark SQL 的入口，负责连接 Spark 集群或本地环境
    spark = SparkSession.builder \
        .appName('bilibili_sql') \
        .master('local[*]') \
        .config("spark.sql.shuffle.partitions", "4") \
        .getOrCreate()
        
    # 2. sparkContext.setLogLevel('WARN')
    # 减少日志输出，避免 INFO 级别的信息刷屏
    spark.sparkContext.setLogLevel('WARN')
    
    # 3. 用 sc.textFile 读 HDFS 文件（路径由参数传入，不要写死）
    # RDD 是 Spark 最基础的分布式数据集合，每一行数据平均分布在多个 worker 上
    sc = spark.sparkContext
    rdd = sc.textFile(txt_hdfs_path)
    
    # 4. 用 map 函数切分 \t、把数值字段转 int、构造 Row 对象
    # map 是一个转换算子，这里用于将每一行文本结构化为 Row 对象，以便转换为 DataFrame
    def parse_line(line):
        parts = line.split('\t')
        if len(parts) != 16:
            return None
        return Row(
            up=parts[0],
            time=parts[1],
            title=parts[2],
            desc=parts[3],
            view=int(parts[4]) if parts[4].isdigit() else 0,
            danmaku=int(parts[5]) if parts[5].isdigit() else 0,
            reply=int(parts[6]) if parts[6].isdigit() else 0,
            favorite=int(parts[7]) if parts[7].isdigit() else 0,
            coin=int(parts[8]) if parts[8].isdigit() else 0,
            share=int(parts[9]) if parts[9].isdigit() else 0,
            like=int(parts[10]) if parts[10].isdigit() else 0,
            rcmd_reason=parts[11],
            tname=parts[12],
            his_rank=int(parts[13]) if parts[13].isdigit() else 0,
            bvid=parts[14],
            pic=parts[15]
        )
    row_rdd = rdd.map(parse_line).filter(lambda x: x is not None)
    
    # 5. 定义 schema（StructType），16 个字段类型要对
    # Schema 定义了数据的表结构，方便 SQL 进行强类型查询
    schema = StructType([
        StructField("up", StringType(), True),
        StructField("time", StringType(), True),
        StructField("title", StringType(), True),
        StructField("desc", StringType(), True),
        StructField("view", IntegerType(), True),
        StructField("danmaku", IntegerType(), True),
        StructField("reply", IntegerType(), True),
        StructField("favorite", IntegerType(), True),
        StructField("coin", IntegerType(), True),
        StructField("share", IntegerType(), True),
        StructField("like", IntegerType(), True),
        StructField("rcmd_reason", StringType(), True),
        StructField("tname", StringType(), True),
        StructField("his_rank", IntegerType(), True),
        StructField("bvid", StringType(), True),
        StructField("pic", StringType(), True)
    ])
    
    # 6. 用 spark.createDataFrame(rdd, schema) 构造 DataFrame
    # DataFrame 是建立在 RDD 之上的带有结构信息的数据集，支持丰富的关系型操作
    df = spark.createDataFrame(row_rdd, schema)
    
    # 7. 用 df.createOrReplaceTempView("data") 注册视图
    # 注册为临时视图后，我们可以用 SQL 查询它，本质上 SQL 会被 Spark 优化器翻译成 RDD 操作
    df.createOrReplaceTempView("data")
    
    # 8. 返回 spark, df
    return spark, df

def save_single_csv(df, output_path):
    """辅助函数：将 DataFrame 保存为单个 CSV 文件"""
    # 在 Windows 本地运行 Spark 时，直接 write.csv 会因为缺少 winutils.exe 报错。
    # 因为我们的结果集非常小（Top 10 / Top 300），转为 Pandas 后再保存，完美避开 Hadoop 原生依赖问题！
    pdf = df.toPandas()
    pdf.to_csv(output_path, index=False, encoding='utf-8-sig')

def top10_video_by_view(spark, output_dir):
    print("=" * 60)
    print("# 正在执行：top10_video_by_view")
    print("=" * 60)
    # 按照播放量（view）降序排列，取前10个
    sql = "SELECT title, up, view FROM data ORDER BY view DESC LIMIT 10"
    df = spark.sql(sql)
    save_single_csv(df, os.path.join(output_dir, "top10_video_view.csv"))

def top10_up_by_inclusion(spark, output_dir):
    print("=" * 60)
    print("# 正在执行：top10_up_by_inclusion")
    print("=" * 60)
    # GROUP BY up 是因为我们要按 UP 主分组统计他们包含的视频总数，COUNT(*) 代表条数
    sql = "SELECT up, COUNT(*) AS cnt FROM data GROUP BY up ORDER BY cnt DESC LIMIT 10"
    df = spark.sql(sql)
    save_single_csv(df, os.path.join(output_dir, "top10_up_count.csv"))

def top10_up_by_total_view(spark, output_dir):
    print("=" * 60)
    print("# 正在执行：top10_up_by_total_view")
    print("=" * 60)
    # GROUP BY up 而不是 GROUP BY up, title，是因为我们要聚合每个 UP 的所有视频播放量
    # 而不是把同一个 UP 的不同视频分开算
    sql = "SELECT up, SUM(view) AS total_view FROM data GROUP BY up ORDER BY total_view DESC LIMIT 10"
    df = spark.sql(sql)
    save_single_csv(df, os.path.join(output_dir, "top10_up_view.csv"))

def top10_metrics_loop(spark, output_dir):
    metrics = ["danmaku", "reply", "favorite", "coin", "share", "like"]
    for metric in metrics:
        print("=" * 60)
        print(f"# 正在执行：top10 loop for metric: {metric}")
        print("=" * 60)
        # 单个视频指标Top10：直接查指定字段降序排列
        sql_video = f"SELECT title, up, {metric} FROM data ORDER BY {metric} DESC LIMIT 10"
        df_video = spark.sql(sql_video)
        save_single_csv(df_video, os.path.join(output_dir, f"top10_video_{metric}.csv"))
        
        # UP主指标总和Top10：按UP主分组并使用SUM聚合
        sql_up = f"SELECT up, SUM({metric}) AS total_{metric} FROM data GROUP BY up ORDER BY total_{metric} DESC LIMIT 10"
        df_up = spark.sql(sql_up)
        save_single_csv(df_up, os.path.join(output_dir, f"top10_up_{metric}.csv"))

def category_distribution(spark, output_dir):
    print("=" * 60)
    print("# 正在执行：category_distribution")
    print("=" * 60)
    # GROUP BY tname 按视频分区统计总数，观察各个板块的内容体量
    sql = "SELECT tname, COUNT(*) AS cnt FROM data GROUP BY tname ORDER BY cnt DESC"
    df = spark.sql(sql)
    save_single_csv(df, os.path.join(output_dir, "category_count.csv"))

def pretty_cut(text, stopwords):
    """
    使用 jieba 分词并过滤停用词和单字。
    这里的停用词机制是在分词后过滤掉常见的无实际意义的词汇，比如介词、连词等。
    """
    if not text:
        return []
    words = jieba.lcut(str(text))
    return [w for w in words if w not in stopwords and len(w) >= 2]

def word_frequency_analysis(spark, field_name, output_dir):
    print("=" * 60)
    print(f"# 正在执行：word_frequency_analysis on {field_name}")
    print("=" * 60)
    
    stopwords_path = os.path.join("..", "03_preprocess", "chineseStopWords.txt")
    stopwords = set()
    if os.path.exists(stopwords_path):
        with open(stopwords_path, "r", encoding="utf-8") as f:
            stopwords = set([line.strip() for line in f])
            
    sql = f"SELECT {field_name} FROM data WHERE {field_name} IS NOT NULL AND {field_name} != ''"
    df = spark.sql(sql)
    
    # 1. 取出文本字段并转为 RDD
    rdd = df.rdd.map(lambda row: row[0])
    
    # 2. flatMap 应用 pretty_cut 并将所有的词展平为单一的 RDD 集合
    words_rdd = rdd.flatMap(lambda text: pretty_cut(text, stopwords))
    
    # 3. map 转换为 (word, 1) 对，便于后续统计
    # 4. reduceByKey 相同词频相加（MapReduce经典逻辑）
    # 5. sortBy 按出现次数降序排列
    word_counts = words_rdd.map(lambda word: (word, 1)) \
                           .reduceByKey(lambda a, b: a + b) \
                           .sortBy(lambda x: x[1], ascending=False)
                           
    top_words = word_counts.take(300)
    
    schema = StructType([
        StructField("word", StringType(), True),
        StructField("count", IntegerType(), True)
    ])
    result_df = spark.createDataFrame(top_words, schema)
    save_single_csv(result_df, os.path.join(output_dir, f"{field_name}_wordcount.csv"))

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="../04_cleaned/bilibili_all.txt", help="本地或 HDFS 数据文件路径")
    parser.add_argument("--output", default="../08_static_result", help="CSV 输出目录")
    args = parser.parse_args()
    
    input_path = args.input
    output_dir = args.output
    
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
        
    spark = None
    try:
        spark, df = init_spark(input_path, output_dir)

        top10_video_by_view(spark, output_dir)
        top10_up_by_inclusion(spark, output_dir)
        top10_up_by_total_view(spark, output_dir)
        top10_metrics_loop(spark, output_dir)
        category_distribution(spark, output_dir)

        for field in ["title", "desc", "rcmd_reason"]:
            word_frequency_analysis(spark, field, output_dir)
    except Exception as exc:
        print(f"[WARN] Spark path failed: {exc}")
        run_pandas_fallback(input_path, output_dir)
        
    print("=" * 60)
    print("# 所有分析执行完毕，输出文件统计：")
    print("=" * 60)
    
    csv_files = [f for f in os.listdir(output_dir) if f.endswith(".csv")]
    total_size = 0
    for f in csv_files:
        path = os.path.join(output_dir, f)
        size = os.path.getsize(path)
        total_size += size
        print(f"{f:30s} : {size/1024:.2f} KB")
        
    print(f"\n总计 {len(csv_files)} 个 CSV 文件，大小 {total_size/1024:.2f} KB")
    
    if spark is not None:
        spark.stop()

if __name__ == "__main__":
    main()
