/**
 * bnbu.js
 * -------
 * BNBU 实时热点仪表盘前端逻辑。
 *
 * 职责：
 *   1. 封装统一的 API 请求工具 (api)
 *   2. 加载并渲染 5 个核心指标卡片 (loadOverview)
 *   3. 渲染 5 个 ECharts 图表：热门视频、分区饼图、UP 主排行、词云、时间分布
 *   4. 处理排序维度切换 (topVideoSort)
 *   5. 处理手动刷新按钮 (refreshBtn)
 *   6. 全局 resize 适配所有图表
 *
 * 依赖：
 *   - ECharts 5.x（base.html 已引入）
 *   - echarts-wordcloud 2.1.0（bnbu.html 末尾引入，在本脚本之前）
 *
 * @module bnbu
 */

'use strict';

/* ════════════════════════════════════════════════════════════════
   工具函数
   ════════════════════════════════════════════════════════════════ */

/**
 * 统一 HTTP 请求工具，封装 fetch，统一错误处理。
 * @namespace api
 */
const api = {
  /**
   * GET 请求并解析 JSON。
   * @param {string} path - 请求路径，如 '/api/bnbu/overview'
   * @returns {Promise<any>} 解析后的 JSON 数据
   * @throws {Error} 请求失败时抛出含路径的错误
   */
  async get(path) {
    const res = await fetch(path);
    if (!res.ok) throw new Error(`API ${path} 请求失败 (${res.status})`);
    return res.json();
  },

  /**
   * POST 请求（用于触发爬取任务），不依赖响应体。
   * @param {string} path - 请求路径
   * @returns {Promise<any>} 解析后的 JSON 响应
   */
  async post(path) {
    const res = await fetch(path, { method: 'POST' });
    return res.json();
  },
};

/**
 * 将数字格式化为人类可读的中文单位。
 *
 * 阈值选择依据 B 站惯例：
 *   ≥ 1 亿 → "X.XX 亿"（保留 2 位小数，因为亿级数据精度重要）
 *   ≥ 1 万  → "X.X 万"（保留 1 位小数，快速扫描）
 *   其他    → 原始数字加千位分隔符
 *
 * @param {number|null|undefined} n - 待格式化的数字
 * @returns {string} 格式化后的字符串，输入为空时返回 '-'
 */
function formatNum(n) {
  if (n == null) return '-';
  n = Number(n);
  if (isNaN(n)) return '-';
  if (n >= 1e8) return (n / 1e8).toFixed(2) + ' 亿';
  if (n >= 1e4) return (n / 1e4).toFixed(1) + ' 万';
  return n.toLocaleString('zh-CN');
}

/**
 * 显示骨架屏占位（数据加载前的视觉反馈）。
 * @param {string} id - 图表容器的元素 ID
 */
function showSkeleton(id) {
  const el = document.getElementById(id);
  if (!el) return;
  el.innerHTML = '';
  const sk = document.createElement('div');
  sk.className = 'chart-skeleton';
  sk.style.height = el.style.height || '300px';
  el.appendChild(sk);
}

/**
 * 收集所有已初始化的 ECharts 实例，用于 window resize 时统一调用 resize()。
 * @type {echarts.ECharts[]}
 */
const chartInstances = [];

/**
 * 初始化一个 ECharts 实例并注册到 chartInstances。
 * @param {string} id - 容器元素 ID
 * @returns {echarts.ECharts} ECharts 实例
 */
function initChart(id) {
  const el = document.getElementById(id);
  const chart = echarts.init(el, null, { renderer: 'canvas' });
  chartInstances.push(chart);
  return chart;
}

/* ════════════════════════════════════════════════════════════════
   数据加载函数
   ════════════════════════════════════════════════════════════════ */

/**
 * 加载核心概览指标并填充到 5 个 stat-card 中。
 *
 * 映射关系：
 *   data.video_count → [data-stat="video_count"] .stat-value
 *   data.up_count    → [data-stat="up_count"]    .stat-value
 *   data.total_view  → [data-stat="total_view"]  .stat-value  (formatNum)
 *   data.total_like  → [data-stat="total_like"]  .stat-value  (formatNum)
 *   data.avg_view    → [data-stat="avg_view"]    .stat-value  (formatNum, 取整)
 *
 * @returns {Promise<void>}
 */
async function loadOverview() {
  const data = await api.get('/api/bnbu/overview');

  /** @type {Object.<string, string|number>} */
  const mapping = {
    video_count: data.video_count,
    up_count:    data.up_count,
    total_view:  formatNum(data.total_view),
    total_like:  formatNum(data.total_like),
    avg_view:    formatNum(Math.round(data.avg_view || 0)),
  };

  for (const [key, value] of Object.entries(mapping)) {
    const el = document.querySelector(`.stat-card[data-stat="${key}"] .stat-value`);
    if (el) el.textContent = value;
  }

  // 更新最后更新时间标签
  const updEl = document.getElementById('lastUpdated');
  if (updEl) {
    updEl.textContent = `最后更新: ${data.latest_updated || '未知'}`;
  }
}

/**
 * 当前热门视频 Top 10 的 ECharts 实例（需复用以支持切换排序维度）。
 * @type {echarts.ECharts|null}
 */
let topVideosChart = null;

/**
 * 加载热门视频 Top 10 并渲染水平柱状图。
 *
 * 可切换的排序维度（对应 API 参数 sort_by）：
 *   view / likes / coin / favorite
 *
 * 设计要点：
 *   - 渐变色从粉 (#FB7299) 到蓝 (#00A1D6)，方向从左到右，
 *     视觉上呈现"能量流向"，且与 B 站品牌双色一致。
 *   - 标题截断为 15 字符，防止 yAxis 标签溢出。
 *   - data.reverse() 使最高值显示在顶部（ECharts y 轴从下到上）。
 *
 * @param {string} [sortBy='view'] - 排序维度
 * @returns {Promise<void>}
 */
async function loadTopVideos(sortBy = 'view') {
  showSkeleton('chartTopVideos');
  const { items } = await api.get(`/api/bnbu/top_videos?n=10&sort_by=${sortBy}`);

  // 首次初始化；后续调用复用同一实例以避免内存泄漏
  if (!topVideosChart) {
    topVideosChart = initChart('chartTopVideos');
  }

  topVideosChart.setOption({
    tooltip: {
      trigger: 'axis',
      /**
       * 自定义 tooltip，同时展示视频标题、UP 主、播放量和点赞数，
       * 比默认的单维度 tooltip 信息更丰富。
       * @param {Object[]} params - ECharts tooltip 参数数组
       * @returns {string} HTML 字符串
       */
      formatter(params) {
        const item = items[items.length - 1 - params[0].dataIndex]; // 补偿 reverse()
        return `<div style="max-width:220px;word-break:break-all">
          <b>${item.title}</b><br>
          UP: ${item.up_name || item.up}<br>
          播放 ${formatNum(item.view)} · 点赞 ${formatNum(item.likes)}
        </div>`;
      },
    },
    grid: { left: '3%', right: '4%', bottom: '3%', top: '4%', containLabel: true },
    xAxis: {
      type: 'value',
      axisLabel: { formatter: v => formatNum(v), fontSize: 11 },
    },
    yAxis: {
      type: 'category',
      // 截断 15 字符，避免标签溢出；.reverse() 使最大值显示在顶部
      data: [...items].reverse().map(v =>
        v.title.length > 15 ? v.title.slice(0, 15) + '…' : v.title
      ),
      axisLabel: { fontSize: 11 },
    },
    series: [{
      type: 'bar',
      data: [...items].reverse().map(v => v[sortBy] ?? 0),
      itemStyle: {
        // 粉→蓝水平渐变：与 Hero 区渐变方向保持一致，品牌感统一
        color: {
          type: 'linear', x: 0, y: 0, x2: 1, y2: 0,
          colorStops: [
            { offset: 0, color: '#FB7299' },
            { offset: 1, color: '#00A1D6' },
          ],
        },
        borderRadius: [0, 4, 4, 0],
      },
    }],
  });
}

/**
 * 加载分区分布并渲染环形饼图。
 *
 * 选用环形图（donut）而非实心饼图：
 *   环形中空区域可展示总量等汇总信息（当前留空供后续扩展），
 *   且视觉上比实心饼图更现代。
 *
 * API 响应：{ items: [ { name, value }, ... ] }
 *
 * @returns {Promise<void>}
 */
async function loadCategories() {
  showSkeleton('chartCategories');
  const { items } = await api.get('/api/bnbu/categories');

  const chart = initChart('chartCategories');
  chart.setOption({
    tooltip: { trigger: 'item', formatter: '{b}: {c} 个 ({d}%)' },
    legend: { type: 'scroll', orient: 'vertical', right: 10, top: 20, textStyle: { fontSize: 12 } },
    series: [{
      type: 'pie',
      // radius 40%~70%：内径 40% 留出中空区域，外径 70% 保持视觉分量
      radius: ['40%', '70%'],
      center: ['40%', '50%'],
      data: items,
      itemStyle: { borderRadius: 6, borderColor: '#fff', borderWidth: 2 },
      // 8 色调色板：使用 B 站品牌双色 + 常见数据可视化辅助色，
      // 保证相邻扇区有足够色差，色盲友好（避免红绿相邻）
      color: ['#FB7299', '#00A1D6', '#FFB11B', '#8E44AD', '#2ECC71', '#E67E22', '#3498DB', '#95A5A6'],
      label: { fontSize: 12 },
    }],
  });
}

/**
 * 加载 UP 主排行 Top 10 并渲染水平柱状图。
 *
 * 使用纯蓝色 (#00A1D6) 与热门视频图的渐变色形成视觉区分，
 * 避免两个相邻柱状图外观相同导致用户混淆。
 *
 * @returns {Promise<void>}
 */
async function loadTopUps() {
  showSkeleton('chartTopUps');
  const { items } = await api.get('/api/bnbu/top_ups?n=10');

  const chart = initChart('chartTopUps');
  chart.setOption({
    tooltip: { trigger: 'axis', formatter: p => `${p[0].name}<br>总播放: ${formatNum(p[0].value)}` },
    grid: { left: '3%', right: '8%', bottom: '3%', top: '4%', containLabel: true },
    xAxis: {
      type: 'value',
      axisLabel: { formatter: v => formatNum(v), fontSize: 11 },
    },
    yAxis: {
      type: 'category',
      data: [...items].reverse().map(u => u.up_name || u.up),
      axisLabel: { fontSize: 11 },
    },
    series: [{
      type: 'bar',
      data: [...items].reverse().map(u => u.total_view ?? 0),
      // 纯蓝：与热门视频图的粉→蓝渐变形成视觉区分
      itemStyle: { color: '#00A1D6', borderRadius: [0, 4, 4, 0] },
    }],
  });
}

/**
 * 加载弹幕热词并渲染 ECharts 词云图。
 *
 * 依赖 echarts-wordcloud 插件（在 bnbu.html 中引入）。
 * 颜色从 6 色调色板随机选取，保证词云视觉活泼而有品牌感。
 *
 * sizeRange [14, 52]：
 *   最小 14px 保证可读性；最大 52px 避免单词过大遮挡其他词。
 * rotationRange [-45, 45]：
 *   轻微旋转增加词云动感，但避免 ±90° 造成垂直文字难读。
 *
 * @returns {Promise<void>}
 */
async function loadWordcloud() {
  showSkeleton('chartWordcloud');
  const { words } = await api.get('/api/bnbu/wordcloud?n=80');

  const chart = initChart('chartWordcloud');

  /** B 站品牌色 + 辅助色调色板 */
  const WC_COLORS = ['#FB7299', '#00A1D6', '#FFB11B', '#8E44AD', '#2ECC71', '#E74C3C'];

  chart.setOption({
    tooltip: { show: true, formatter: p => `${p.name}: ${p.value}` },
    series: [{
      type: 'wordCloud',
      shape: 'circle',
      sizeRange: [14, 52],
      rotationRange: [-45, 45],
      gridSize: 6,
      drawOutOfBound: false,
      textStyle: {
        /**
         * 随机颜色函数 — 每次渲染词时调用，
         * 从调色板中随机取色保证词云颜色丰富而有品牌感。
         * @returns {string} 颜色字符串
         */
        color() {
          return WC_COLORS[Math.floor(Math.random() * WC_COLORS.length)];
        },
      },
      emphasis: {
        textStyle: { fontWeight: 'bold' },
      },
      data: words,
    }],
  });
}

/**
 * 加载视频发布时间分布并渲染柱+线组合图。
 *
 * 双 Y 轴设计：
 *   左轴（视频数）量级小 → 柱状图，绿 → 粉色渐变
 *   右轴（总播放量）量级大 → 折线图，蓝色；axisLabel 用 formatNum 避免科学计数法
 * xAxis 标签旋转 45° 防止月份标签重叠（一般有 12~24 个月份点）。
 *
 * @returns {Promise<void>}
 */
async function loadTimeDistribution() {
  showSkeleton('chartTimeDistribution');
  const { items } = await api.get('/api/bnbu/time_distribution');

  const chart = initChart('chartTimeDistribution');
  chart.setOption({
    tooltip: {
      trigger: 'axis',
      /**
       * @param {Object[]} params - ECharts tooltip 参数数组
       * @returns {string}
       */
      formatter(params) {
        const month = params[0]?.axisValue ?? '';
        const cnt   = params[0]?.value ?? 0;
        const view  = params[1]?.value ?? 0;
        return `${month}<br>视频数: ${cnt}<br>总播放: ${formatNum(view)}`;
      },
    },
    legend: { data: ['视频数', '总播放量'], right: 10, top: 0 },
    grid: { left: '3%', right: '6%', bottom: '14%', top: '8%', containLabel: true },
    xAxis: {
      type: 'category',
      data: items.map(i => i.month),
      axisLabel: { rotate: 45, fontSize: 11 },  // 旋转 45° 防月份标签重叠
    },
    yAxis: [
      { type: 'value', name: '视频数', position: 'left', nameTextStyle: { fontSize: 11 } },
      {
        type: 'value', name: '总播放', position: 'right',
        nameTextStyle: { fontSize: 11 },
        axisLabel: { formatter: v => formatNum(v), fontSize: 10 },
      },
    ],
    series: [
      {
        name: '视频数',
        type: 'bar',
        data: items.map(i => i.count),
        itemStyle: { color: '#FB7299', borderRadius: [3, 3, 0, 0] },
      },
      {
        name: '总播放量',
        type: 'line',
        yAxisIndex: 1,
        data: items.map(i => i.total_view ?? 0),
        itemStyle: { color: '#00A1D6' },
        lineStyle: { width: 2 },
        smooth: true,  // 平滑曲线使趋势更易读
        symbol: 'circle',
        symbolSize: 5,
      },
    ],
  });
}

/* ════════════════════════════════════════════════════════════════
   事件绑定
   ════════════════════════════════════════════════════════════════ */

/**
 * 排序维度下拉框变更时，重新加载热门视频图表（复用已有实例）。
 */
document.getElementById('topVideoSort').addEventListener('change', e => {
  loadTopVideos(e.target.value);
});

/**
 * 手动刷新按钮：触发后端爬取任务，并在 5 秒后恢复按钮状态。
 *
 * 按钮状态管理：
 *   1. 禁用按钮防止重复点击
 *   2. 更换图标为沙漏提示用户任务已启动
 *   3. 5 秒后自动恢复，不依赖后端回调（爬取是异步长任务）
 */
document.getElementById('refreshBtn').addEventListener('click', async () => {
  const btn = document.getElementById('refreshBtn');
  btn.disabled = true;
  btn.classList.add('loading');
  btn.innerHTML = '<i class="bi bi-hourglass-split"></i> 任务已启动...';

  try {
    await api.post('/api/bnbu/refresh');
    alert('✅ 爬取任务已在后台启动，约 5~15 分钟后刷新页面可见最新数据。');
  } catch (err) {
    alert('❌ 启动失败：' + err.message);
  } finally {
    // 5 秒后恢复按钮，允许用户再次点击
    setTimeout(() => {
      btn.disabled = false;
      btn.classList.remove('loading');
      btn.innerHTML = '<i class="bi bi-arrow-clockwise"></i> 手动刷新';
    }, 5000);
  }
});

/**
 * 窗口大小变化时，统一调用所有图表的 resize() 方法，
 * 防止图表在容器宽度变化后尺寸错位（ECharts 不会自动响应 CSS 尺寸变化）。
 */
window.addEventListener('resize', () => {
  chartInstances.forEach(c => c && c.resize());
});

/* ════════════════════════════════════════════════════════════════
   页面初始化：并行加载所有数据
   ════════════════════════════════════════════════════════════════ */

/**
 * 自执行异步函数：同时发起所有 API 请求（Promise.all 并行），
 * 减少总等待时间（串行约 1.5~3s → 并行约 0.5~1s）。
 * 任一请求失败时捕获错误并打印，不影响其他图表的正常渲染。
 *
 * @returns {Promise<void>}
 */
(async () => {
  try {
    await Promise.all([
      loadOverview(),
      loadTopVideos(),
      loadCategories(),
      loadTopUps(),
      loadWordcloud(),
      loadTimeDistribution(),
    ]);
  } catch (err) {
    console.error('[BNBU] 初始化加载失败:', err);
  }
})();
