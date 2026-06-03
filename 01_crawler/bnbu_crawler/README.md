# BNBU 专项爬虫

## 运行前准备
1. 编辑 config.py，把 OFFICIAL_UIDS 填上（去 B 站搜索关键词找官方号）
2. 确保 requirements.txt 里的依赖都装了

## 运行命令
```bash
cd 01_crawler/bnbu_crawler
python run_once.py
```

## 预期耗时
5-15 分钟（视频数 × 弹幕爬取平均 3 秒/个）

## 常见错误
- **-412 错误**：WBI 签名失败
  → 删除 session 里的 cookie，重新运行
  → 检查 MIXIN_KEY_ENC_TAB 是否需要更新

- **-403 错误**：Cookie/UA 问题
  → 让 WbiSigner 先访问主页再请求 API

- **搜索结果为空**
  → 检查 SEARCH_KEYWORDS 是否合适
  → 检查网络能否访问 api.bilibili.com

## 输出
```
02_data_bnbu/
├── videos_YYYYMMDD.json    # 当次快照
├── latest_snapshot.json    # 最新快照软链
└── danmaku/
    └── {bvid}.json         # 每个视频的弹幕
```
