#!/bin/bash

# 使用可选参数控制要上传的文件，方便后续爬取新数据后复用脚本
# 默认上传合并后的完整数据 bilibili_all.txt
# 使用方法: ./upload_to_hdfs.sh [filename]
FILE_NAME=${1:-"bilibili_all.txt"}
DATA_PATH="/data/${FILE_NAME}"

echo "step 1: 在 HDFS 创建 /bilibili 目录..."
docker exec namenode hdfs dfs -mkdir -p /bilibili

echo "step 2: 上传数据集 (${FILE_NAME})..."
docker exec namenode hdfs dfs -put -f ${DATA_PATH} /bilibili/

echo "step 3: 查看文件..."
docker exec namenode hdfs dfs -ls /bilibili/
docker exec namenode hdfs dfs -du -h /bilibili/

echo "step 4: 预览前 5 行..."
docker exec namenode hdfs dfs -cat /bilibili/${FILE_NAME} | head -5
