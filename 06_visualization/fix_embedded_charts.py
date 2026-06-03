"""
Polish generated pyecharts HTML files for iframe embedding.

The original pyecharts output uses fixed-size 900x500 charts and default legend
positions. When embedded in the DBMS dashboard iframe, the title, subtitle, and
legend can overlap in the upper-left corner. This script injects a small runtime
normalizer into each chart HTML file.
"""

from __future__ import annotations

import re
from pathlib import Path


HTML_DIR = Path(__file__).parent / "html_result"

BASE_CSS = """
<style id="dbms-chart-polish">
  * { box-sizing: border-box; }
  html, body {
    margin: 0;
    padding: 0;
    width: 100%;
    min-height: 100%;
    background: #fff;
    font-family: Inter, "PingFang SC", "Microsoft YaHei", system-ui, sans-serif;
    color: #1f2937;
    overflow: hidden;
  }
  .chart-container {
    width: 100vw !important;
    height: 650px !important;
    min-height: 650px;
    background: #fff;
  }
</style>
"""

NORMALIZER_JS = r"""
<script id="dbms-chart-normalizer">
function __dbmsPolishChart(chart, option) {
  const file = (location.pathname.split('/').pop() || '').toLowerCase();
  const isPie = option.series && option.series.some(s => s.type === 'pie');
  const isBar = option.series && option.series.some(s => s.type === 'bar');

  option.backgroundColor = '#fff';

  const titles = Array.isArray(option.title) ? option.title : (option.title ? [option.title] : []);
  titles.forEach(t => {
    t.left = 24;
    t.top = 20;
    t.padding = 0;
    t.itemGap = 12;
    t.textStyle = Object.assign({
      color: '#1f2937',
      fontSize: 20,
      fontWeight: 800,
      lineHeight: 28
    }, t.textStyle || {});
    t.subtextStyle = Object.assign({
      color: '#6b7280',
      fontSize: 13,
      fontWeight: 600,
      lineHeight: 20
    }, t.subtextStyle || {});
  });

  const legends = Array.isArray(option.legend) ? option.legend : (option.legend ? [option.legend] : []);
  legends.forEach(l => {
    l.borderWidth = 0;
    l.backgroundColor = 'transparent';
    l.itemWidth = 14;
    l.itemHeight = 10;
    l.textStyle = Object.assign({ color: '#374151', fontSize: 12 }, l.textStyle || {});
  });

  if (isBar) {
    legends.forEach(l => { l.show = false; });
    option.grid = Object.assign({
      top: 106,
      left: 72,
      right: 28,
      bottom: 118,
      containLabel: true
    }, option.grid || {});
    (option.xAxis || []).forEach(axis => {
      axis.axisLabel = Object.assign({
        color: '#4b5563',
        fontSize: 11,
        lineHeight: 15,
        interval: 0,
        hideOverlap: true,
        overflow: 'truncate',
        width: 90
      }, axis.axisLabel || {});
    });
    (option.yAxis || []).forEach(axis => {
      axis.axisLabel = Object.assign({ color: '#4b5563', fontSize: 11 }, axis.axisLabel || {});
      axis.splitLine = Object.assign({ show: true, lineStyle: { color: '#eef0f4' } }, axis.splitLine || {});
    });
    (option.series || []).forEach(s => {
      if (s.type === 'bar') {
        s.barMaxWidth = 42;
        s.itemStyle = Object.assign({ borderRadius: [6, 6, 0, 0] }, s.itemStyle || {});
      }
    });
  }

  if (isPie) {
    legends.forEach(l => {
      l.show = true;
      l.orient = 'vertical';
      l.right = 24;
      l.left = null;
      l.top = 96;
      l.itemGap = 10;
      l.type = 'scroll';
      l.height = 420;
    });
    (option.series || []).forEach(s => {
      if (s.type !== 'pie') return;
      s.roseType = false;
      s.radius = ['44%', '68%'];
      s.center = ['43%', '56%'];
      s.minAngle = 3;
      s.avoidLabelOverlap = true;
      s.label = Object.assign({
        show: true,
        formatter: '{b}\\n{d}%',
        color: '#374151',
        fontSize: 12,
        fontWeight: 600,
        lineHeight: 18
      }, s.label || {});
      s.labelLine = Object.assign({
        show: true,
        length: 16,
        length2: 10,
        smooth: true
      }, s.labelLine || {});
      s.itemStyle = Object.assign({
        borderColor: '#fff',
        borderWidth: 3
      }, s.itemStyle || {});
      s.emphasis = Object.assign({
        scale: true,
        scaleSize: 8,
        label: { fontSize: 14, fontWeight: 800 }
      }, s.emphasis || {});
    });
    option.color = ['#00A1D6', '#FB7299', '#FFB11B', '#7c3aed', '#10b981', '#ef4444', '#64748b', '#8b5cf6', '#14b8a6', '#94a3b8'];
  }

  chart.setOption(option, true);
  setTimeout(() => chart.resize(), 80);
  window.addEventListener('resize', () => chart.resize());
}
</script>
"""


def patch_html(path: Path) -> bool:
    html = path.read_text(encoding="utf-8")
    original = html

    html = re.sub(
        r'<style id="dbms-chart-polish">[\s\S]*?</style>\s*',
        "",
        html,
    )
    html = re.sub(
        r'<script id="dbms-chart-normalizer">[\s\S]*?</script>\s*',
        "",
        html,
    )

    html = html.replace("</head>", BASE_CSS + "\n" + NORMALIZER_JS + "\n</head>", 1)
    html = re.sub(
        r'<div id="([^"]+)" class="chart-container" style="[^"]*"></div>',
        r'<div id="\1" class="chart-container"></div>',
        html,
        count=1,
    )

    match = re.search(r"(chart_[a-f0-9]+)\.setOption\((option_[a-f0-9]+)\);", html)
    if match:
        chart_var, option_var = match.groups()
        html = html.replace(
            f"{chart_var}.setOption({option_var});",
            f"__dbmsPolishChart({chart_var}, {option_var});",
            1,
        )

    if html != original:
        path.write_text(html, encoding="utf-8")
        return True
    return False


def main() -> None:
    changed = 0
    for path in sorted(HTML_DIR.glob("*.html")):
        if path.name == "index.html":
            continue
        if patch_html(path):
            changed += 1
            print(f"[OK] {path.name}")
    print(f"Patched {changed} chart files.")


if __name__ == "__main__":
    main()
