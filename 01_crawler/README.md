# 01_crawler — Bilibili 每周必看 爬虫

## 目录结构

```
01_crawler/
├── crawler.py   # 主爬虫脚本
└── README.md    # 本文件
```

输出数据保存至：`../02_data_new/week_{期号}.json`

---

## 运行前准备

### 1. 安装依赖

```bash
pip install requests fake_useragent retrying tqdm
```

> 也可以在项目根目录一次性安装所有依赖：
> ```bash
> pip install -r requirements.txt
> ```

### 2. 确认目录存在

脚本会自动创建 `02_data_new/` 目录，无需手动操作。

---

## 运行方式

在项目根目录（或 `01_crawler/` 目录）执行：

```bash
# 方式 A：在项目根目录运行（推荐）
python 01_crawler/crawler.py

# 方式 B：进入 01_crawler 目录运行
cd 01_crawler
python crawler.py
```

**预期输出示例：**

```
🚀 Bilibili 每周必看 爬虫启动
   将爬取最新 30 期数据，保存至 ..\02_data_new

📡 正在获取最新期号...
✅ 最新期号：第 217 期
📋 爬取范围：第 188 期 → 第 217 期（共 30 期）

爬取进度: 100%|████████████| 30/30 [02:15<00:00,  4.51s/期]
  ✅ 第 188 期 → week_188.json
  ✅ 第 189 期 → week_189.json
  ...

==================================================
📊 爬取统计
==================================================
  总期数    : 30 期
  总视频数  : 300 个
  时间范围  : 2023-12-01  →  2024-06-28
  输出目录  : D:\study\y2s2\dpw2\bilibili-analysis\02_data_new
==================================================
```

---

## 可能遇到的错误及解决方案

### ❌ HTTP 412 — Precondition Failed（触发反爬机制）

**原因：**  
B 站检测到请求不像真实浏览器（缺少 Cookie、请求频率过高、UA 异常等），返回 412。

**解决方案：**

| 方案 | 操作 |
|------|------|
| 增加等待时间 | 修改 `crawler.py` 中 `random.uniform(1, 3)` 为 `random.uniform(3, 6)` |
| 使用代理 IP | 参见下方「Plan B — 方案 1」 |
| 添加 Cookie | 登录 B 站后用 DevTools 复制 Cookie，加入 `build_headers()` 函数 |
| 降低并发 | 本脚本已是串行爬取，如已并发请改回串行 |

---

### ❌ HTTP 429 — Too Many Requests（请求频率超限）

**原因：**  
短时间内请求次数过多，触发 B 站速率限制。

**解决方案：**

| 方案 | 操作 |
|------|------|
| 等待冷却 | 停止运行，等待 10～30 分钟后重试 |
| 增加随机延迟 | 将 `random.uniform(1, 3)` 改为 `random.uniform(5, 10)` |
| 换 IP | 参见下方「Plan B — 方案 1」 |

---

### ❌ `retrying.RetryError` — 超过最大重试次数

**原因：**  
网络持续不稳定，或触发了 412/429 且等待时间不够。

**解决方案：**
1. 检查本机网络连接
2. 查看日志中最后一次失败的 HTTP 状态码
3. 根据状态码参考上方对应方案处理

---

### ❌ `fake_useragent.errors.FakeUserAgentError`

**原因：**  
`fake_useragent` 无法从远程服务器更新 UA 列表（需要访问外网）。

**解决方案：**

```bash
# 方案 A：手动安装备用 UA 列表
pip install fake_useragent --upgrade

# 方案 B：降级为固定 UA（修改 crawler.py）
# 将 build_headers() 中的 ua.random 改为：
# "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 ..."
```

---

### ❌ `json.JSONDecodeError` — 返回非 JSON 内容

**原因：**  
B 站在反爬时可能返回 HTML（风控页面）而非 JSON。

**解决方案：**
1. 在浏览器中打开对应 API 地址确认是否返回 JSON
2. 若返回的是风控页面，等待 30 分钟后重试，或换 IP

---

### ❌ `FileNotFoundError` — 找不到 `02_data_new` 目录

**原因：**  
脚本在异常情况下未能创建输出目录。

**解决方案：**

```bash
mkdir ..\02_data_new   # Windows
mkdir ../02_data_new   # macOS / Linux
```

---

## ⚠️ Plan B — 爬虫彻底失败时的备选方案

### 方案 1：使用 VPN / 代理换 IP 重试

```python
# 在 fetch_json() 函数中添加代理配置：
proxies = {
    "http":  "http://127.0.0.1:7890",   # 替换为你的代理端口
    "https": "http://127.0.0.1:7890",
}
resp = requests.get(url, headers=headers, proxies=proxies, timeout=REQUEST_TIMEOUT)
```

常用代理工具：Clash for Windows、v2rayN、Shadowsocks。  
确保代理软件已启动且端口号与上方配置一致。

---

### 方案 2：从 Kaggle 下载开源数据集

搜索关键词：`bilibili weekly must watch` 或 `bilibili popular video`

推荐数据集：
- [Bilibili Video Dataset](https://www.kaggle.com/search?q=bilibili)（在 Kaggle 搜索最新结果）

下载后将 CSV/JSON 文件放入 `02_data_new/`，并在 `02_preprocess/preprocess.py` 中调整读取逻辑。

> ⚠️ 在报告中注明数据来源为第三方开源数据集，并说明原始爬取受限的原因。

---

### 方案 3：只爬 5～10 期（最小可行对比）

修改 `crawler.py` 顶部常量：

```python
CRAWL_COUNT = 5   # 从 30 改为 5
```

在项目报告中诚实说明：

> "受 B 站反爬机制限制，本次新增数据仅采集最新 N 期（共 N 个视频），
> 不足以做全面统计，但已验证爬虫流程的可行性，
> 后续分析主要依赖老师提供的历史数据集（2023 年 5 月前）。"

---

## 技术说明

| 项目 | 说明 |
|------|------|
| 反爬应对 | 随机 UA + Referer + Origin + 随机延迟 |
| 重试策略 | 最多 5 次，每次间隔 3 秒（retrying 库） |
| 输出格式 | UTF-8 JSON，`indent=2` 人类可读 |
| 爬取范围 | 最新 30 期（可通过 `CRAWL_COUNT` 调整） |
| 进度显示 | tqdm 进度条，实时显示当前期号 |
