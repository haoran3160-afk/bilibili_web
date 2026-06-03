#!/bin/bash

# ====================================================================
# 用来提交 Spark 作业的通用脚本
# 
# 注意：
# 当前环境由于我们直接使用了通过 pip 安装的 PySpark，并且大部分任务
# 是跑在 Local 模式下，因此其实直接运行 Python 脚本就可以了，不需要
# 必须走 spark-submit 流程。
# 
# 直接运行命令:
# python xxx.py
# 
# --------------------------------------------------------------------
# 
# 如果未来需要将任务正式提交到 YARN 集群执行（比如数据量非常大时），
# 那么标准的提交命令应该是：
# docker exec namenode spark-submit --master yarn xxx.py
# ====================================================================

SCRIPT_NAME=${1}

if [ -z "$SCRIPT_NAME" ]; then
  echo "请提供要运行的 Python 脚本名字！"
  echo "用法: ./run_spark.sh <your_script.py>"
  echo "示例: ./run_spark.sh analysis.py"
  exit 1
fi

echo "正在以 Local 模式启动 PySpark 脚本: ${SCRIPT_NAME}"
python "${SCRIPT_NAME}"
