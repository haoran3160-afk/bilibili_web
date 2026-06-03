#!/bin/bash

echo "step 1: 启动 Hadoop 容器..."
cd .. && docker-compose up -d

echo "step 2: 等待 30 秒让服务就绪..."
sleep 30

echo "step 3: 验证 namenode 是否启动..."
docker exec namenode hdfs dfsadmin -report
