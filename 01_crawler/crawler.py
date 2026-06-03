# -*- coding: utf-8 -*-
# 强制 stdout/stderr 使用 UTF-8，兼容 Windows GBK 终端
import sys
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

"""
Bilibili 每周必看 爬虫
======================
功能：爬取最新 30 期「每周必看」栏目数据，保存为 JSON 文件。

运行方式：
    python crawler.py

依赖：
    pip install requests fake_useragent retrying tqdm
"""

import json
import random
import time
import datetime
from pathlib import Path

import requests
from fake_useragent import UserAgent
from retrying import retry, RetryError
from tqdm import tqdm

# ─────────────────────────────────────────────
# 常量配置
# ─────────────────────────────────────────────

# B 站首页：用于预热 Session、获取合法 Cookie（绕过 -352 风控）
BILIBILI_HOME = "https://www.bilibili.com"

# B 站「每周必看」系列列表接口（获取最新期号）
API_SERIES_LIST = "https://api.bilibili.com/x/web-interface/popular/series/list"

# B 站「每周必看」单期详情接口，{number} 替换为期号
API_SERIES_ONE = "https://api.bilibili.com/x/web-interface/popular/series/one?number={number}"

# 爬取期数（最新 30 期）
CRAWL_COUNT = 30

# 输出目录（相对于本脚本所在位置）
OUTPUT_DIR = Path(__file__).parent.parent / "02_data_new"

# 请求超时时间（秒）
REQUEST_TIMEOUT = 15

# 初始化 UserAgent 生成器（fake_useragent）
ua = UserAgent()

# 全局 Session（复用 TCP 连接和 Cookie）
SESSION = requests.Session()


# ─────────────────────────────────────────────
# Session 预热（获取合法 Cookie）
# ─────────────────────────────────────────────

def warm_up_session() -> None:
    """
    访问 B 站首页，让 Session 自动保存 B 站下发的 Cookie。
    这些 Cookie（尤其是 buvid3、b_nut 等）是通过 -352 风控检查的关键。
    不需要登录，匿名访问即可获得足够权限访问公开 API。
    """
    print("[INIT] 正在预热 Session（访问 B 站首页获取 Cookie）...")
    try:
        headers = build_headers()
        resp = SESSION.get(BILIBILI_HOME, headers=headers, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        # 打印获取到的 Cookie 名称（不打印值，避免泄露）
        cookie_keys = list(SESSION.cookies.keys())
        print(f"[INIT] Cookie 获取成功，共 {len(cookie_keys)} 个字段：{cookie_keys}")
        # 短暂等待，模拟人类行为
        time.sleep(random.uniform(1.0, 2.0))
    except Exception as e:
        print(f"[WARN] 预热失败（将继续尝试，但可能触发反爬）：{e}")


# ─────────────────────────────────────────────
# 工具函数
# ─────────────────────────────────────────────

def build_headers() -> dict:
    """
    每次调用生成一组随机 headers，模拟真实浏览器请求。
    - User-Agent  : 随机桌面浏览器 UA（fake_useragent 生成）
    - Referer     : 必填，否则 B 站返回 -403 / 412
    - Origin      : 跨域标识
    """
    return {
        "User-Agent": ua.random,
        "Referer": "https://www.bilibili.com",
        "Origin": "https://www.bilibili.com",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Connection": "keep-alive",
    }


def should_retry_on_exception(exc: Exception) -> bool:
    """
    retrying 库的异常判断钩子：
    - requests 网络异常（连接超时、读超时等）-> 重试
    - 其他异常 -> 不重试，直接抛出
    """
    return isinstance(exc, (requests.ConnectionError, requests.Timeout))


def should_retry_on_result(result) -> bool:
    """
    retrying 库的返回值判断钩子：
    - 返回 None 表示请求失败 -> 重试
    - 返回正常数据 -> 不重试
    """
    return result is None


# ─────────────────────────────────────────────
# 核心请求函数（带重试装饰器）
# ─────────────────────────────────────────────

@retry(
    stop_max_attempt_number=5,          # 最多重试 5 次
    wait_fixed=3000,                    # 每次等待 3 秒（毫秒单位）
    retry_on_exception=should_retry_on_exception,
    retry_on_result=should_retry_on_result,
)
def fetch_json(url: str) -> dict | None:
    """
    用全局 Session 发送 GET 请求并返回 JSON 数据。
    Session 会自动携带预热时获得的 Cookie，绕过 -352 风控。

    - 成功且业务码为 0 -> 返回完整 JSON dict
    - HTTP 异常 / 业务码非 0 -> 返回 None（触发重试）
    - 网络异常 -> 由 retrying 自动重试

    Args:
        url: 目标 URL

    Returns:
        dict 或 None
    """
    headers = build_headers()
    try:
        resp = SESSION.get(url, headers=headers, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()  # 4xx / 5xx 抛出 HTTPError

        data = resp.json()

        # B 站业务码：0 = 成功，其他值表示错误
        if data.get("code") != 0:
            code = data.get("code")
            msg  = data.get("message", "")
            print(f"\n  [WARN] 业务错误 code={code} msg={msg} -> {url}")
            # -352 表示风控，多等一下再重试
            if code == -352:
                print("  [WARN] 触发 -352 风控，等待 5 秒 ...")
                time.sleep(5)
            return None  # 触发重试

        return data

    except requests.HTTPError as e:
        status = e.response.status_code if e.response else "?"
        print(f"\n  [FAIL] HTTP {status} 错误 -> {url}")
        # 412/429 通常是触发了反爬，增加等待
        if status in (412, 429):
            print(f"  [FAIL] 触发限流 HTTP {status}，等待 10 秒...")
            time.sleep(10)
        return None  # 触发重试

    except requests.JSONDecodeError:
        print(f"\n  [FAIL] 响应不是合法 JSON -> {url}")
        return None  # 触发重试


# ─────────────────────────────────────────────
# 业务逻辑
# ─────────────────────────────────────────────

def get_latest_series_number() -> int:
    """
    从「每周必看」系列列表接口获取最新期号。

    Returns:
        int: 最新期号

    Raises:
        RuntimeError: 接口请求失败或数据格式异常
    """
    print("[*] 正在获取最新期号...")
    try:
        data = fetch_json(API_SERIES_LIST)
    except RetryError:
        raise RuntimeError(
            "获取系列列表失败（已超过最大重试次数）。\n"
            "请检查网络连接或参考 README.md 中的 Plan B 方案。"
        )

    if data is None:
        raise RuntimeError(
            "获取系列列表失败。\n"
            "请检查网络连接或参考 README.md 中的 Plan B 方案。"
        )

    try:
        # 接口返回示例：{"data": {"list": [{"number": 217, ...}, ...]}}
        # list[0] 是最新一期
        series_list = data["data"]["list"]
        latest_number = series_list[0]["number"]
        print(f"[OK] 最新期号：第 {latest_number} 期")
        return int(latest_number)
    except (KeyError, IndexError, TypeError) as e:
        raise RuntimeError(f"解析期号失败，接口数据格式可能已变更：{e}\n原始数据：{data}")


def crawl_one_episode(number: int) -> dict | None:
    """
    爬取单期「每周必看」数据。
    捕获 RetryError（超过最大重试次数）并返回 None，避免程序崩溃。

    Args:
        number: 期号

    Returns:
        dict（原始 API 响应）或 None（失败）
    """
    url = API_SERIES_ONE.format(number=number)
    try:
        data = fetch_json(url)
    except RetryError:
        # 超过最大重试次数，视为本期爬取失败
        data = None

    # 请求完成后随机休眠 1~3 秒，降低被封概率
    time.sleep(random.uniform(1, 3))

    return data


def save_episode(number: int, data: dict) -> Path:
    """
    将单期数据保存为 JSON 文件。

    Args:
        number: 期号
        data:   API 返回的完整 JSON 数据

    Returns:
        保存的文件路径
    """
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    file_path = OUTPUT_DIR / f"week_{number}.json"

    with open(file_path, "w", encoding="utf-8") as f:
        # ensure_ascii=False：中文直接写入，不转义
        # indent=2：人类可读格式
        json.dump(data, f, ensure_ascii=False, indent=2)

    return file_path


# ─────────────────────────────────────────────
# 统计与汇总
# ─────────────────────────────────────────────

def compute_statistics(results: list[dict]) -> None:
    """
    计算并打印爬取统计信息：
    - 总期数
    - 总视频数
    - 数据时间范围（最早 ~ 最晚发布时间）

    Args:
        results: 每期成功爬取的 API 响应列表
    """
    total_episodes = len(results)
    total_videos   = 0
    all_pub_dates  = []

    for ep_data in results:
        try:
            # B 站 API 字段名为 "list"（非 "archives"）
            archives = ep_data["data"].get("archives") or ep_data["data"].get("list", [])
            total_videos += len(archives)

            # 收集发布时间（Unix 时间戳）
            for video in archives:
                pub_ts = video.get("pubdate") or video.get("pub_date")
                if pub_ts:
                    all_pub_dates.append(int(pub_ts))
        except (KeyError, TypeError):
            # 数据格式异常时跳过该期，不中断统计
            continue

    print("\n" + "=" * 50)
    print("[统计] 爬取统计")
    print("=" * 50)
    print(f"  总期数    : {total_episodes} 期")
    print(f"  总视频数  : {total_videos} 个")

    if all_pub_dates:
        earliest = datetime.datetime.fromtimestamp(min(all_pub_dates)).strftime("%Y-%m-%d")
        latest   = datetime.datetime.fromtimestamp(max(all_pub_dates)).strftime("%Y-%m-%d")
        print(f"  时间范围  : {earliest}  ->  {latest}")
    else:
        print("  时间范围  : 无法获取（发布时间字段缺失）")

    print(f"  输出目录  : {OUTPUT_DIR.resolve()}")
    print("=" * 50)


# ─────────────────────────────────────────────
# 主入口
# ─────────────────────────────────────────────

def main() -> None:
    """
    爬虫主流程：
    1. Session 预热（访问首页获取 Cookie，绕过 -352 风控）
    2. 获取最新期号
    3. 计算起始期号（最新期号 - 29）
    4. 循环爬取 30 期，用 tqdm 显示进度
    5. 每期成功后立即保存 JSON
    6. 最后打印统计信息
    """
    print("[START] Bilibili 每周必看 爬虫启动")
    print(f"  将爬取最新 {CRAWL_COUNT} 期数据，保存至 {OUTPUT_DIR}\n")

    # ── 第一步：Session 预热（获取 Cookie）────────
    warm_up_session()

    # ── 第二步：获取最新期号 ──────────────────────
    try:
        latest_number = get_latest_series_number()
    except RuntimeError as e:
        print(f"\n[ERROR] 致命错误：{e}")
        return

    # ── 第三步：计算期号范围 ──────────────────────
    start_number     = max(1, latest_number - CRAWL_COUNT + 1)
    numbers_to_crawl = list(range(start_number, latest_number + 1))
    print(f"[INFO] 爬取范围：第 {start_number} 期 -> 第 {latest_number} 期（共 {len(numbers_to_crawl)} 期）\n")

    # ── 第四步：逐期爬取 ──────────────────────────
    successful_results = []   # 存储成功获取的数据，用于统计
    failed_numbers     = []   # 记录失败的期号

    # tqdm 进度条：显示当前进度、期号、耗时
    with tqdm(numbers_to_crawl, desc="爬取进度", unit="期", dynamic_ncols=True) as pbar:
        for number in pbar:
            pbar.set_postfix({"当前": f"第{number}期"})

            data = crawl_one_episode(number)

            if data is not None:
                # 保存 JSON 文件
                saved_path = save_episode(number, data)
                successful_results.append(data)
                pbar.write(f"  [OK] 第 {number:>3d} 期 -> {saved_path.name}")
            else:
                # 超过最大重试次数仍失败
                failed_numbers.append(number)
                pbar.write(f"  [FAIL] 第 {number:>3d} 期 -> 爬取失败，已跳过")

    # ── 第五步：失败汇总 ─────────────────────────
    if failed_numbers:
        print(f"\n[WARN] 以下 {len(failed_numbers)} 期爬取失败：{failed_numbers}")
        print("  请参考 README.md 中的 Plan B 方案处理失败数据。")

    # ── 第六步：统计信息 ─────────────────────────
    if successful_results:
        compute_statistics(successful_results)
    else:
        print("\n[ERROR] 全部期数爬取失败，请检查网络或参考 README.md 的 Plan B。")


if __name__ == "__main__":
    main()
