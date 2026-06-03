"""
bnbu_danmaku_crawler.py
=======================
从 latest_snapshot.json 读取所有视频的 cid，调用 B 站公开弹幕接口爬取弹幕数据。

B 站弹幕接口：
    GET https://comment.bilibili.com/{cid}.xml

返回 XML，每条弹幕是一个 <d> 元素：
    <d p="时间,模式,字号,颜色,时间戳,弹幕池,用户hash,rowID">弹幕内容</d>

p 属性各字段（逗号分隔，共 8 个）：
    [0] float  — 弹幕出现在视频中的时间（秒），用于时间轴分析
    [1] int    — 弹幕类型：1=滚动弹幕 / 4=底部固定 / 5=顶部固定 / 6=逆向 / 7=高级
    [2] int    — 字号（通常为 25）
    [3] int    — 颜色（十进制 RGB，如 16777215 = #FFFFFF 白色）
    [4] int    — 发送时间戳（Unix 秒），可还原发送时间
    [5] int    — 弹幕池：0=普通池 / 1=字幕池 / 2=高级池
    [6] str    — 用户 hash（脱敏处理，不是真实 uid）
    [7] str    — 弹幕在数据库中的行 ID（rowID，唯一标识）
"""

import json
import random
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

import requests
from tqdm import tqdm

import config


def fetch_danmaku(cid: int, max_count: int = 1000) -> list[dict]:
    """
    爬取单个视频的弹幕数据。

    参数
    ----
    cid       : B 站视频分 P 的唯一标识（Content ID），每个分 P 对应独立弹幕库。
    max_count : 单视频最多保留的弹幕条数。

    为什么用 ElementTree 而不是 BeautifulSoup？
    -------------------------------------------
    B 站接口返回的是标准 XML（不是 HTML），ElementTree 是 Python 标准库内置的
    XML 原生解析器，解析速度比 BeautifulSoup（底层调用 lxml 或 html.parser）
    快约 2–5 倍，且无需额外依赖。BeautifulSoup 的优势在于容错 HTML，对于格式
    规范的 XML 反而是过度设计。

    为什么要限制 max_count？
    ------------------------
    热门视频的弹幕量可达数万条（如《天空之城》弹幕超 10 万）。不加限制地全量
    加载会导致：① 内存暴涨；② 单次请求时间过长触发超时；③ JSON 文件过大影响
    后续分析性能。1000 条已足够做时间分布、高频词等统计分析。
    """
    url = f'https://comment.bilibili.com/{cid}.xml'
    try:
        resp = requests.get(
            url,
            headers={
                # 模拟正常浏览器请求头，降低被反爬拦截的概率
                'User-Agent': 'Mozilla/5.0 Chrome/120.0',
                'Referer': 'https://www.bilibili.com/'
            },
            timeout=15
        )
        resp.encoding = 'utf-8'

        if resp.status_code != 200:
            return []

        # ElementTree 直接解析 XML 字符串，无需先写文件
        root = ET.fromstring(resp.text)
        danmakus = []

        # [:max_count] 在迭代层面截断，避免将全量数据载入内存后再切片
        for d in root.findall('d')[:max_count]:
            p_attrs = d.get('p', '').split(',')
            if len(p_attrs) < 8:
                # p 属性字段不足 8 个说明数据格式异常，跳过
                continue
            try:
                danmakus.append({
                    # 弹幕出现时间（秒），可用于分析视频哪个时间段弹幕最密集
                    'time_in_video': float(p_attrs[0]),
                    # 弹幕类型：1=滚动 / 4=底部 / 5=顶部，滚动弹幕占主流
                    'type': int(p_attrs[1]),
                    # 字号，通常固定为 25，字段保留供扩展
                    'font_size': int(p_attrs[2]),
                    # 颜色十进制值，16777215=#FFFFFF（白）；255=#0000FF（蓝）
                    'color': int(p_attrs[3]),
                    # Unix 秒级时间戳，可还原为可读日期，分析发送时间规律
                    'timestamp': int(p_attrs[4]),
                    # 弹幕文本内容，是 NLP 分析的核心字段
                    'content': d.text or '',
                })
            except (ValueError, IndexError):
                # 类型转换失败（如字段为空）时静默跳过，不中断整体爬取
                continue

        return danmakus

    except Exception as e:
        print(f"  [WARN] 爬 cid={cid} 失败: {e}")
        return []


def main():
    # ------------------------------------------------------------------ #
    # 1. 读取快照文件，获取待爬视频列表
    # ------------------------------------------------------------------ #
    snapshot_path = Path(config.OUTPUT_DIR) / 'latest_snapshot.json'
    if not snapshot_path.exists():
        print("找不到 latest_snapshot.json，请先运行 bnbu_video_crawler.py")
        return

    with open(snapshot_path, encoding='utf-8') as f:
        videos = json.load(f)

    # ------------------------------------------------------------------ #
    # 2. 准备输出目录
    # ------------------------------------------------------------------ #
    danmaku_dir = Path(config.OUTPUT_DIR) / 'danmaku'
    danmaku_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ #
    # 3. 逐视频爬取弹幕
    # ------------------------------------------------------------------ #
    total_danmaku = 0
    for v in tqdm(videos, desc="爬取弹幕"):
        cid = v.get('cid', 0)
        if not cid:
            # 没有 cid 的视频（数据缺失）直接跳过
            continue

        out_file = danmaku_dir / f"{v['bvid']}.json"

        # ---- 断点续爬：12 小时内已爬过的视频跳过 ----
        # 原因：弹幕数据实时变化不大，短时间内重复爬取浪费带宽和时间；
        # 12 小时是兼顾数据新鲜度与爬取效率的经验值。
        # 若需强制全量刷新，删除 danmaku/ 目录下的文件即可。
        if out_file.exists():
            mtime = out_file.stat().st_mtime
            if (time.time() - mtime) < 12 * 3600:
                continue

        danmakus = fetch_danmaku(cid, config.MAX_DANMAKU_PER_VIDEO)

        data = {
            'bvid': v['bvid'],
            'cid': cid,
            'title': v['title'],
            'crawled_at': datetime.now().isoformat(),
            'count': len(danmakus),
            'danmakus': danmakus,
        }

        with open(out_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        total_danmaku += len(danmakus)

        # 随机延迟 1.5–3 秒，模拟人工浏览节奏，避免触发 B 站频率限制
        time.sleep(random.uniform(1.5, 3.0))

    print(f"\n[OK] 总共爬取 {total_danmaku} 条弹幕")
    print(f"  输出目录：{danmaku_dir}")


if __name__ == '__main__':
    main()
