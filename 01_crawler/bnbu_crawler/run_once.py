#!/usr/bin/env python
"""
一键跑完 BNBU 所有爬虫。
Flask scheduler 也会调用这个脚本。
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

import bnbu_video_crawler
import bnbu_danmaku_crawler


def run_all():
    print("=" * 60)
    print("第一步：爬取视频基础信息")
    print("=" * 60)
    bnbu_video_crawler.main()
    
    print("\n" + "=" * 60)
    print("第二步：爬取弹幕")
    print("=" * 60)
    bnbu_danmaku_crawler.main()
    
    print("\n[OK] BNBU 数据爬取完成")


if __name__ == '__main__':
    run_all()
