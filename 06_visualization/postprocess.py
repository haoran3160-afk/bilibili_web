"""
postprocess.py
对 html_result/ 下所有 pyecharts 生成的 HTML 进行后处理：
  1. 将 CDN JS (echarts.min.js + macarons.js) 缓存到本地并内嵌
  2. 让图表容器宽度自适应（100% 宽，保持 520px 高）
  3. 注入统一美化 CSS（背景、字体、内边距）
  4. 跳过 index.html
"""
import os
import re
import ssl
import urllib.request
from pathlib import Path

# 绕过 SSL 证书验证（assets.pyecharts.org 证书可能过期）
ssl_ctx = ssl.create_default_context()
ssl_ctx.check_hostname = False
ssl_ctx.verify_mode = ssl.CERT_NONE

HTML_DIR = Path(__file__).parent / "html_result"
CACHE_DIR = Path(__file__).parent / "_js_cache"
CACHE_DIR.mkdir(exist_ok=True)

# 需要内嵌的远程 JS
JS_URLS = {
    "echarts.min.js":  "https://assets.pyecharts.org/assets/v5/echarts.min.js",
    "macarons.js":     "https://assets.pyecharts.org/assets/v5/themes/macarons.js",
}

EXTRA_CSS = """
<style>
  * { box-sizing: border-box; }
  html, body {
    margin: 0; padding: 0;
    background: #f8f9fb;
    font-family: 'Microsoft YaHei', 'PingFang SC', sans-serif;
  }
  .chart-wrapper {
    max-width: 960px;
    margin: 0 auto;
    padding: 24px 16px 32px;
  }
  .chart-container {
    width: 100% !important;
    height: 520px !important;
    background: #fff;
    border-radius: 12px;
    box-shadow: 0 4px 20px rgba(0,0,0,0.08);
  }
</style>
"""


def get_js(name: str, url: str) -> str:
    cache_file = CACHE_DIR / name
    if cache_file.exists():
        print(f"  [cache] {name}")
        return cache_file.read_text(encoding="utf-8")
    print(f"  [download] {name} ...")
    try:
        with urllib.request.urlopen(url, timeout=20, context=ssl_ctx) as r:
            content = r.read().decode("utf-8")
        cache_file.write_text(content, encoding="utf-8")
        return content
    except Exception as e:
        print(f"  [WARN] download failed: {e}")
        return None


def process_html(path: Path, js_map: dict):
    html = path.read_text(encoding="utf-8")

    # 1. 替换每个 <script src="..."> 为内联 <script>
    def replace_script(m):
        src = m.group(1)
        for name, url in JS_URLS.items():
            if name in src:
                js = js_map.get(name)
                if js:
                    return f"<script>{js}</script>"
        return m.group(0)  # 无法替换，保留原样

    html = re.sub(r'<script[^>]+src=["\']([^"\']+)["\'][^>]*>\s*</script>',
                  replace_script, html)

    # 2. 让图表 div 宽度 100%，固定高度 520px
    html = re.sub(
        r'(style=")(width:\d+px;\s*height:)\d+px(;\s*")',
        r'\1width:100%; height:520px\3',
        html
    )

    # 3. 在 </head> 前插入额外 CSS
    html = html.replace("</head>", EXTRA_CSS + "</head>", 1)

    # 4. 把 <body> 内的 chart-container div 用 wrapper 包裹
    html = re.sub(
        r'(<body[^>]*>)\s*(<div id="[^"]+" class="chart-container")',
        r'\1\n<div class="chart-wrapper">\n\2',
        html
    )
    html = re.sub(
        r'(</script>\s*)(</body>)',
        r'\1</div>\n\2',
        html
    )

    # 5. 修正 echarts.init 尺寸（让它跟随容器）
    html = re.sub(
        r"(echarts\.init\([^,]+,\s*'[^']+',\s*\{renderer:\s*'canvas'\}\))",
        lambda m: m.group(0),  # 不改 init，让 CSS 控制
        html
    )

    # 5. 注入 grid 配置修正边距（pyecharts 不暴露 grid_opts）
    #    在 option 对象末尾追加 grid 属性
    def inject_grid(match):
        fname = path.name
        if "triple_rate" in fname:
            grid = '{"top":"22%","bottom":"10%","left":"38%","right":"12%"}'
        elif "cluster_scatter" in fname:
            grid = '{"top":"26%","bottom":"10%","left":"12%","right":"18%"}'
        elif "heatmap" in fname:
            grid = '{"top":"20%","bottom":"10%","left":"10%","right":"15%"}'
        elif any(k in fname for k in ["top10_video", "top10_up"]):
            grid = '{"top":"22%","bottom":"18%","left":"12%","right":"5%"}'
        else:
            grid = '{"top":"22%","bottom":"12%","left":"14%","right":"5%"}'
        inner = match.group(1)
        return f'var option_{match.group(2)} = {{{inner[1:-1]}, "grid": {grid}}};'

    html = re.sub(
        r'var (option_[a-f0-9]+) = (\{[\s\S]+?\});(?=\s*\n\s*var chart_)',
        lambda m: m.group(0),  # keep as-is; inject below
        html
    )
    # Simpler: just append grid to every option object before the closing };
    html = re.sub(
        r'(var option_[a-f0-9]+ = \{)([\s\S]+?)(\};)',
        lambda m: _inject_grid(m, path.name),
        html,
        count=1
    )

    path.write_text(html, encoding="utf-8")
    print(f"  [OK] {path.name}")


def _inject_grid(m, fname):
    if "triple_rate" in fname:
        grid = '"grid":{"top":"22%","bottom":"10%","left":"38%","right":"12%"}'
    elif "cluster_scatter" in fname:
        grid = '"grid":{"top":"26%","bottom":"10%","left":"12%","right":"18%"}'
    elif "heatmap" in fname:
        grid = '"grid":{"top":"20%","bottom":"10%","left":"10%","right":"15%"}'
    elif any(k in fname for k in ["top10_video", "top10_up", "bnbu", "old_vs_new",
                                   "classifier", "finding"]):
        grid = '"grid":{"top":"22%","bottom":"15%","left":"14%","right":"5%"}'
    else:
        return m.group(0)
    return f"{m.group(1)}{m.group(2)}, {grid}{m.group(3)}"


def main():
    print("\n=== 后处理 HTML 图表文件 ===\n")

    # 下载/读取 JS
    print("[1/3] 准备 ECharts JS 资源...")
    js_map = {}
    for name, url in JS_URLS.items():
        content = get_js(name, url)
        if content:
            js_map[name] = content

    if len(js_map) < 2:
        print("[WARN] JS 资源获取不完整，请检查网络。将只做样式修复。")

    # 处理所有 HTML（跳过 index.html）
    print("\n[2/3] 处理图表 HTML...")
    html_files = [f for f in HTML_DIR.glob("*.html") if f.name != "index.html"]
    for f in sorted(html_files):
        process_html(f, js_map)

    print(f"\n[3/3] 完成！共处理 {len(html_files)} 个文件。")
    print(f"      输出目录：{HTML_DIR}\n")


if __name__ == "__main__":
    main()
