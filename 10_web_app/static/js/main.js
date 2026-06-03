/**
 * main.js — Bilibili 数据分析平台前端逻辑
 * 包含：API 封装 / 搜索首页 / 详情页 / UP 对比页
 * 所有 SQL 参数均由后端参数化处理，前端只做白名单校验
 */

/* ══════════════════════════════════════════════════
   API 封装模块
   ══════════════════════════════════════════════════ */
const api = {
  /**
   * GET 请求封装
   * @param {string} url  接口路径
   * @param {object} params  查询参数对象（自动编码为 ?key=val&...）
   */
  async get(url, params = {}) {
    // 过滤掉空值参数，避免发送无效查询字符串
    const qs = new URLSearchParams(
      Object.fromEntries(Object.entries(params).filter(([, v]) => v !== '' && v != null))
    ).toString();
    const fullUrl = qs ? `${url}?${qs}` : url;
    const res = await fetch(fullUrl);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
  },

  /**
   * POST 请求封装（JSON body）
   */
  async post(url, body = {}) {
    const res = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
  },
};

/* ══════════════════════════════════════════════════
   Toast 提示工具
   ══════════════════════════════════════════════════ */
function showToast(msg, duration = 2500) {
  const el = document.createElement('div');
  el.className = 'toast';
  el.textContent = msg;
  document.getElementById('toast-container').appendChild(el);
  // 自动移除
  setTimeout(() => el.remove(), duration);
}

/* ══════════════════════════════════════════════════
   数字格式化（播放量等大数字缩写）
   ══════════════════════════════════════════════════ */
function fmtNum(n) {
  if (!n && n !== 0) return '—';
  if (n >= 10000) return (n / 10000).toFixed(1) + '万';
  return n.toLocaleString();
}

/* ══════════════════════════════════════════════════
   封面渲染：优先尝试 CDN 图片，失败则显示数据海报
   ══════════════════════════════════════════════════ */

const COVER_PALETTES = [
  ['#FB7299', '#00A1D6', '#ffe4ec'],
  ['#00A1D6', '#2563eb', '#dff6ff'],
  ['#7c3aed', '#ec4899', '#f1e7ff'],
  ['#f59e0b', '#ef4444', '#fff3d6'],
  ['#10b981', '#0f766e', '#ddfff3'],
  ['#ef4444', '#FB7299', '#ffe2e2'],
  ['#3b82f6', '#06b6d4', '#dbeafe'],
  ['#8b5cf6', '#f97316', '#f3e8ff'],
];

function strHash(str) {
  let h = 0;
  for (let i = 0; i < str.length; i++) {
    h = (Math.imul(31, h) + str.charCodeAt(i)) | 0;
  }
  return Math.abs(h);
}

function escapeHtml(value) {
  return String(value || '').replace(/[&<>"']/g, ch => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  }[ch]));
}

function coverPalette(title, tname = '') {
  return COVER_PALETTES[strHash(`${tname}|${title}`) % COVER_PALETTES.length];
}

function shortCoverTitle(title, max = 26) {
  const compact = String(title || 'Bilibili Video').replace(/\s+/g, ' ').trim();
  return compact.length > max ? `${compact.slice(0, max)}…` : compact;
}

function coverPosterHtml(title, tname = '', compact = false) {
  const palette = coverPalette(title, tname);
  const safeTitle = escapeHtml(shortCoverTitle(title, compact ? 12 : 30));
  const safeTname = escapeHtml(tname || '每周必看');
  const seed = strHash(title || tname || 'bili') % 7;
  const compactClass = compact ? ' cover-fallback-compact' : '';
  return `
    <div class="cover-fallback${compactClass} cover-pattern-${seed}"
         style="--fb-c1:${palette[0]};--fb-c2:${palette[1]};--fb-soft:${palette[2]}">
      <div class="cover-ribbon">${safeTname}</div>
      <div class="cover-fallback-content">
        <i class="bi bi-play-circle-fill cover-fallback-icon"></i>
        <span class="cover-fallback-title">${safeTitle}</span>
      </div>
      <div class="cover-watermark">BiliAnalytics</div>
    </div>`;
}

window._coverErr = function(imgEl, title, tname) {
  const tpl = document.createElement('template');
  tpl.innerHTML = coverPosterHtml(title, tname).trim();
  imgEl.replaceWith(tpl.content.firstElementChild);
};

window._thumbErr = function(imgEl, title, tname) {
  const tpl = document.createElement('template');
  tpl.innerHTML = coverPosterHtml(title, tname, true).trim();
  imgEl.replaceWith(tpl.content.firstElementChild);
};

function coverHtml(pic, title, tname = '') {
  if (!pic) return coverPosterHtml(title, tname);
  const safeTitle = escapeHtml(title);
  const safeTname = escapeHtml(tname);
  const safePic = escapeHtml(pic);
  return `<img src="${safePic}" alt="${safeTitle}"
    data-title="${safeTitle}"
    data-tname="${safeTname}"
    loading="lazy"
    onerror="_coverErr(this, this.dataset.title, this.dataset.tname)" />`;
}

function sourceVideoUrl(v) {
  return (v && v.video_url) || (v && v.bvid ? `https://www.bilibili.com/video/${v.bvid}` : '');
}

function thumbHtml(pic, title, tname = '') {
  if (!pic) return coverPosterHtml(title, tname, true);
  const safeTitle = escapeHtml(title);
  const safeTname = escapeHtml(tname);
  const safePic = escapeHtml(pic);
  return `<img class="similar-thumb" src="${safePic}" alt="${safeTitle}" loading="lazy"
    data-title="${safeTitle}" data-tname="${safeTname}"
    onerror="_thumbErr(this, this.dataset.title, this.dataset.tname)" />`;
}

function applyCoverVars(el, title, tname = '') {
  const palette = coverPalette(title, tname);
  el.style.setProperty('--fb-c1', palette[0]);
  el.style.setProperty('--fb-c2', palette[1]);
  el.style.setProperty('--fb-soft', palette[2]);
}

/*
 * Backward-compatible helper for any old inline detail markup still present.
 */
function createFallbackCover(title, tname = '') {
  const tpl = document.createElement('template');
  tpl.innerHTML = coverPosterHtml(title, tname).trim();
  const fb = document.createElement('div');
  return tpl.content.firstElementChild || fb;
}



/* ══════════════════════════════════════════════════
   骨架屏渲染工具
   ══════════════════════════════════════════════════ */
function renderSkeletons(container, count = 8) {
  container.innerHTML = Array(count).fill(`
    <div class="skeleton-card">
      <div class="skeleton-cover"><div class="skeleton"></div></div>
      <div class="skeleton-body">
        <div class="skeleton skeleton-line w-full"></div>
        <div class="skeleton skeleton-line w-3-4"></div>
        <div class="skeleton skeleton-line w-1-2"></div>
      </div>
    </div>`).join('');
}

/* ══════════════════════════════════════════════════
   搜索首页模块 (IndexPage)
   ══════════════════════════════════════════════════ */
const IndexPage = (() => {
  // 当前查询状态
  let state = {
    keyword: '', tname: '', sort_by: 'view', order: 'desc',
    min_view: '', max_view: '', min_like: '', max_like: '',
    page: 1, per_page: 20, total: 0, pages: 0,
  };

  /* 初始化：加载分区列表 + 首次搜索 */
  async function init() {
    await loadCategories();
    await search();
    // 搜索框回车触发搜索
    document.getElementById('searchInput')
      .addEventListener('keydown', e => { if (e.key === 'Enter') triggerSearch(); });
  }

  /* 从 /api/categories 拉取分区列表填充下拉框 */
  async function loadCategories() {
    try {
      const data = await api.get('/api/categories');
      const sel = document.getElementById('filterTname');
      data.forEach(row => {
        const opt = document.createElement('option');
        opt.value = row.tname;
        opt.textContent = `${row.tname} (${row.count})`;
        sel.appendChild(opt);
      });
    } catch { /* 静默失败，分区筛选留空 */ }
  }

  /* 读取表单，更新 state，重置到第1页后搜索 */
  function triggerSearch() {
    state.keyword  = document.getElementById('searchInput').value.trim();
    state.page     = 1;
    search();
  }

  /* 应用筛选器 */
  window.applyFilter = function () {
    state.tname    = document.getElementById('filterTname').value;
    state.min_view = document.getElementById('filterMinView').value;
    state.max_view = document.getElementById('filterMaxView').value;
    state.min_like = document.getElementById('filterMinLike').value;
    state.max_like = document.getElementById('filterMaxLike').value;
    state.sort_by  = document.getElementById('filterSort').value;
    state.order    = document.getElementById('filterOrder').value;
    state.page     = 1;
    search();
  };

  /* 重置筛选器 */
  window.resetFilter = function () {
    ['filterTname','filterMinView','filterMaxView','filterMinLike','filterMaxLike'].forEach(id => {
      const el = document.getElementById(id);
      if (el) el.value = '';
    });
    document.getElementById('filterSort').value  = 'view';
    document.getElementById('filterOrder').value = 'desc';
    Object.assign(state, { tname:'', min_view:'', max_view:'', min_like:'', max_like:'', sort_by:'view', order:'desc', page:1 });
    search();
  };

  /* 切换筛选面板展开/收起 */
  window.toggleFilter = function () {
    const body    = document.getElementById('filterBody');
    const chevron = document.getElementById('filterChevron');
    body.classList.toggle('open');
    chevron.className = body.classList.contains('open')
      ? 'bi bi-chevron-up' : 'bi bi-chevron-down';
  };

  /* 每页条数变化 */
  window.changePerPage = function (val) {
    state.per_page = parseInt(val);
    state.page = 1;
    search();
  };

  /* 执行搜索请求并渲染结果 */
  async function search() {
    const grid = document.getElementById('videoGrid');
    renderSkeletons(grid, 8);                         // 展示骨架屏
    document.getElementById('emptyState').style.display = 'none';
    document.getElementById('paginationWrap').style.display = 'none';
    document.getElementById('resultBar').style.removeProperty('display');

    try {
      const data = await api.get('/api/videos', {
        keyword:  state.keyword,
        tname:    state.tname,
        min_view: state.min_view,
        max_view: state.max_view,
        min_like: state.min_like,
        max_like: state.max_like,
        sort_by:  state.sort_by,
        order:    state.order,
        page:     state.page,
        per_page: state.per_page,
      });

      state.total = data.total;
      state.pages = data.pages;

      // 更新结果统计行
      document.getElementById('resultCount').textContent =
        `共 ${data.total.toLocaleString()} 条结果，第 ${data.page}/${data.pages} 页`;

      if (!data.items.length) {
        grid.innerHTML = '';
        document.getElementById('emptyState').style.display = '';
        return;
      }

      // 渲染视频卡片（使用 coverHtml 自动处理封面加载失败的情况）
      grid.innerHTML = data.items.map(v => `
        <a class="video-card" href="/video/${v.bvid}" id="vc-${v.bvid}">
          <div class="video-card-cover">
            ${coverHtml(v.pic, v.title, v.tname)}
          </div>
          <div class="video-card-body">
            <div class="video-card-title">${v.title}</div>
            <div class="video-card-up"><i class="bi bi-person-circle"></i> ${v.up || '—'}</div>
            <div class="video-card-stats">
              <span><i class="bi bi-play-fill"></i> ${fmtNum(v.view)}</span>
              <span><i class="bi bi-hand-thumbs-up"></i> ${fmtNum(v.like)}</span>
            </div>
            ${v.tname ? `<span class="video-card-tag">${v.tname}</span>` : ''}
          </div>
        </a>`).join('');

      // 渲染分页器
      renderPagination(data.page, data.pages);

    } catch (err) {
      grid.innerHTML = `<div style="grid-column:1/-1" class="empty-state">
        <div class="empty-icon"><i class="bi bi-wifi-off"></i></div>
        <p>请求失败，请检查后端是否已启动<br><small>${err.message}</small></p>
      </div>`;
    }
  }

  /* 渲染分页器 */
  function renderPagination(cur, total) {
    if (total <= 1) return;
    const wrap = document.getElementById('paginationWrap');
    wrap.style.display = 'flex';

    // 生成页码数组（首/末 + 当前页前后2页）
    const pages = new Set([1, total, cur - 1, cur, cur + 1, cur - 2, cur + 2]
      .filter(p => p >= 1 && p <= total));
    const sorted = [...pages].sort((a, b) => a - b);

    let html = `<button class="page-btn" ${cur===1?'disabled':''} onclick="IndexPage._go(${cur-1})">
      <i class="bi bi-chevron-left"></i></button>`;

    let prev = 0;
    sorted.forEach(p => {
      if (p - prev > 1) html += `<span class="page-btn" style="cursor:default">…</span>`;
      html += `<button class="page-btn ${p===cur?'active':''}" onclick="IndexPage._go(${p})">${p}</button>`;
      prev = p;
    });

    html += `<button class="page-btn" ${cur===total?'disabled':''} onclick="IndexPage._go(${cur+1})">
      <i class="bi bi-chevron-right"></i></button>`;

    wrap.innerHTML = html;
  }

  // 外部可调用的跳页方法
  function goPage(p) {
    state.page = p;
    search();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  // 绑定搜索按钮
  window.IndexPage = { init, _go: goPage };
  document.addEventListener('DOMContentLoaded', () => {
    const btn = document.getElementById('searchBtn');
    if (btn) btn.addEventListener('click', triggerSearch);
  });

  return { init, _go: goPage };
})();

/* ══════════════════════════════════════════════════
   视频详情页模块 (DetailPage)
   ══════════════════════════════════════════════════ */
const DetailPage = (() => {
  // 雷达图 7 维指标定义
  const DIMS = [
    { key: 'view',     label: '播放量' },
    { key: 'like',     label: '点赞'   },
    { key: 'coin',     label: '投币'   },
    { key: 'favorite', label: '收藏'   },
    { key: 'danmaku',  label: '弹幕'   },
    { key: 'reply',    label: '评论'   },
    { key: 'share',    label: '分享'   },
  ];

  async function init(bvid) {
    try {
      const data = await api.get(`/api/video/${bvid}`);
      render(data.video, data.similar || []);
    } catch {
      document.getElementById('detailLoading').style.display = 'none';
      document.getElementById('detailNotFound').style.display = '';
    }
  }

  function render(v, similar) {
    document.getElementById('detailLoading').style.display = 'none';
    document.getElementById('detailMain').style.display = '';

    // 封面：真实 CDN 不可访问时显示正式的数据海报
    const coverWrap = document.querySelector('.detail-cover-wrap');
    coverWrap.innerHTML = coverHtml(v.pic, v.title, v.tname);
    applyCoverVars(coverWrap, v.title, v.tname);
    const sourceUrl = sourceVideoUrl(v);
    if (sourceUrl) {
      coverWrap.classList.add('detail-cover-link');
      coverWrap.setAttribute('role', 'link');
      coverWrap.setAttribute('tabindex', '0');
      coverWrap.setAttribute('title', '前往 Bilibili 播放');
      coverWrap.insertAdjacentHTML('beforeend', `
        <div class="detail-play-overlay" aria-hidden="true">
          <span class="detail-play-button"><i class="bi bi-play-fill"></i></span>
          <span class="detail-play-text">前往 Bilibili 播放</span>
        </div>
      `);
      const openSource = () => window.open(sourceUrl, '_blank', 'noopener,noreferrer');
      coverWrap.onclick = openSource;
      coverWrap.onkeydown = (event) => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          openSource();
        }
      };
    } else {
      coverWrap.classList.remove('detail-cover-link');
      coverWrap.removeAttribute('role');
      coverWrap.removeAttribute('tabindex');
      coverWrap.removeAttribute('title');
      coverWrap.onclick = null;
      coverWrap.onkeydown = null;
    }
    document.getElementById('detailTitle').textContent = v.title || '—';
    document.getElementById('detailUp').textContent    = v.up || '—';
    document.getElementById('detailTime').textContent  = v.time ? `📅 ${v.time}` : '';
    document.getElementById('detailTname').textContent = v.tname || '';

    // BV号标签（点击复制）
    const bvidEl = document.getElementById('detailBvid');
    bvidEl.textContent = v.bvid;
    bvidEl.onclick = () => {
      navigator.clipboard.writeText(v.bvid).then(() => showToast('BV 号已复制！'));
    };

    // 简介
    document.getElementById('detailDesc').textContent = v.desc || '暂无简介';

    // 推荐理由（若有）
    if (v.reason) {
      document.getElementById('detailReasonWrap').style.display = '';
      document.getElementById('detailReason').textContent = v.reason;
    }

    // 指标数值表
    const tbody = document.querySelector('#metricsTable tbody');
    tbody.innerHTML = DIMS.map(d =>
      `<tr><td>${d.label}</td><td>${fmtNum(v[d.key])}</td></tr>`
    ).join('') + `<tr><td>发布时间</td><td>${v.time || '—'}</td></tr>`;

    // 雷达图
    renderRadar(v);

    // 相似视频
    renderSimilar(similar);
    setupFavoriteButton(v.bvid);
  }

  async function setupFavoriteButton(bvid) {
    const btn = document.getElementById('favoriteBtn');
    if (!btn) return;
    try {
      const sessionData = await api.get('/api/session');
      if (!sessionData.user) {
        btn.style.display = '';
        btn.innerHTML = '<i class="bi bi-box-arrow-in-right"></i> 登录后收藏';
        btn.onclick = () => { location.href = `/login?next=${encodeURIComponent(location.pathname)}`; };
        return;
      }
      const status = await api.get(`/api/favorites/${bvid}`);
      let favorited = !!status.favorited;
      const renderBtn = () => {
        btn.style.display = '';
        btn.innerHTML = favorited
          ? '<i class="bi bi-star-fill"></i> 已收藏'
          : '<i class="bi bi-star"></i> 收藏';
      };
      renderBtn();
      btn.onclick = async () => {
        if (favorited) {
          const res = await fetch(`/api/favorites/${bvid}`, { method: 'DELETE' });
          if (!res.ok) throw new Error(`HTTP ${res.status}`);
          favorited = false;
          showToast('已取消收藏');
        } else {
          await api.post(`/api/favorites/${bvid}`, {});
          favorited = true;
          showToast('已加入收藏');
        }
        renderBtn();
      };
    } catch {
      btn.style.display = 'none';
    }
  }

  /* 绘制 ECharts 雷达图（7 维）
   * 修复：之前每个维度的 max = logVals[i] * 1.15，
   * 导致每个点总在 max 的 1/1.15 处，形成正七边形，看不出差异。
   * 正确做法：用全局统计（各维度的全站 max）作为各轴基准，
   * 这样不同视频的雷达形状才会不同，有意义。
   * 仍用 log10 归一化让量级悬殊的维度可以显示在同一图上。
   */
  function renderRadar(v) {
    const el = document.getElementById('radarChart');
    if (!el) return;

    // 若已初始化则销毁重建（切换视频时防止复用旧实例导致尺寸错误）
    const existing = echarts.getInstanceByDom(el);
    if (existing) existing.dispose();
    const chart = echarts.init(el, null, { renderer: 'canvas' });

    const rawVals = DIMS.map(d => v[d.key] || 0);
    // log10 归一化：压缩量级，避免播放量亿级压扁其他维度
    const logVals = rawVals.map(x => Math.log10(x + 1));

    // 全局参考 max（各维度典型顶尖值的 log，对应约 1000 万播放 / 100万点赞 等量级）
    // 这些值作为雷达图各轴的统一基准，确保形状反映视频的真实数据特征
    const GLOBAL_LOG_MAX = [
      Math.log10(10_000_000 + 1),  // view     ~1千万播放
      Math.log10(500_000 + 1),     // like     ~50万点赞
      Math.log10(200_000 + 1),     // coin     ~20万投币
      Math.log10(300_000 + 1),     // favorite ~30万收藏
      Math.log10(100_000 + 1),     // danmaku  ~10万弹幕
      Math.log10(100_000 + 1),     // reply    ~10万评论
      Math.log10(50_000 + 1),      // share    ~5万分享
    ];

    // 如果当前视频某维度数据超出全局基准，动态扩展以免数据超出雷达范围
    const indicators = DIMS.map((d, i) => ({
      name: d.label,
      max: Math.max(GLOBAL_LOG_MAX[i], logVals[i] * 1.05),
    }));

    chart.setOption({
      tooltip: {
        trigger: 'item',
        // tooltip 显示原始数值而非 log 值
        formatter: () => DIMS.map((d, i) =>
          `${d.label}：${fmtNum(rawVals[i])}`
        ).join('<br/>'),
      },
      radar: {
        indicator: indicators,
        axisName:  { color: '#6b7280', fontSize: 12 },
        splitArea: { areaStyle: { color: ['rgba(251,114,153,.04)', 'rgba(0,161,214,.04)'] } },
        axisLine:  { lineStyle: { color: 'rgba(0,0,0,.08)' } },
        splitLine: { lineStyle: { color: 'rgba(0,0,0,.08)' } },
      },
      series: [{
        type: 'radar',
        data: [{
          value: logVals,   // 绘图用 log 值
          name: v.title,
          areaStyle: { color: 'rgba(251,114,153,.15)' },
          lineStyle: { color: '#FB7299', width: 2 },
          itemStyle: { color: '#FB7299' },
        }],
      }],
    });
    window.addEventListener('resize', () => chart.resize());
  }

  function renderSimilar(items) {
    const el = document.getElementById('similarList');
    if (!items.length) { el.innerHTML = '<p class="text-muted" style="font-size:.85rem;">暂无相似视频</p>'; return; }
    el.innerHTML = items.map(s => {
      return `
        <a class="similar-item" href="/video/${s.bvid}">
          ${thumbHtml(s.pic, s.title, s.tname)}
          <div>
            <div class="similar-title">${s.title}</div>
            <div class="similar-up"><i class="bi bi-person-circle"></i> ${s.up || '—'}</div>
          </div>
        </a>`;
    }).join('');
  }

  window.DetailPage = { init };
  return { init };
})();

/* ══════════════════════════════════════════════════
   UP 主对比页模块 (ComparePage)
   ══════════════════════════════════════════════════ */
const ComparePage = (() => {
  const MAX_UP = 5;  // 最多对比 5 个 UP 主
  let upList = [];   // 当前已添加的 UP 主列表
  let radarChart = null;
  let barChart   = null;

  function init() {
    updateUI();
  }

  /* 添加 UP 主（防重复、限制数量） */
  function addUp() {
    const input = document.getElementById('upInput');
    const name  = input.value.trim();
    input.value = '';

    if (!name) { showToast('请输入 UP 主昵称'); return; }
    if (upList.includes(name)) { showToast('已添加过该 UP 主'); return; }
    if (upList.length >= MAX_UP) { showToast(`最多添加 ${MAX_UP} 个 UP 主`); return; }

    upList.push(name);
    updateUI();
  }

  /* 移除某个 UP 主 */
  function removeUp(name) {
    upList = upList.filter(u => u !== name);
    updateUI();
  }

  /* 清空所有 */
  function clearAll() {
    upList = [];
    updateUI();
    document.getElementById('compareResults').style.display = 'none';
    document.getElementById('compareHint').style.display    = '';
  }

  /* 更新 Chip 列表 & 按钮可见性 */
  function updateUI() {
    const chips = document.getElementById('upChips');
    chips.innerHTML = upList.map(u => `
      <span class="up-chip">
        <i class="bi bi-person-fill"></i> ${u}
        <span class="rm" onclick="ComparePage.removeUp('${u}')">✕</span>
      </span>`).join('');

    const btn   = document.getElementById('compareBtn');
    const hint  = document.getElementById('upCountHint');
    btn.style.display  = upList.length >= 1 ? '' : 'none';
    hint.textContent   = upList.length ? `已添加 ${upList.length}/${MAX_UP} 位` : '';
  }

  /* 请求 /api/compare 并绘图 */
  async function runCompare() {
    if (!upList.length) { showToast('请至少添加一位 UP 主'); return; }

    document.getElementById('compareHint').style.display    = 'none';
    document.getElementById('compareResults').style.display = '';
    document.getElementById('compareLoading').style.display = '';
    document.getElementById('compareCharts').style.display  = 'none';

    try {
      // 后端白名单校验 UP 主名，参数化查询防 SQL 注入（见 app.py api_compare）
      const data = await api.get('/api/compare', { ups: upList.join(',') });

      document.getElementById('compareLoading').style.display = 'none';
      document.getElementById('compareCharts').style.display  = '';

      drawRadar(data);
      drawBar(data);
      drawSummaryCards(data);
    } catch (err) {
      document.getElementById('compareLoading').style.display = 'none';
      showToast('请求失败：' + err.message);
    }
  }

  /* ECharts 多系列雷达图 */
  function drawRadar(data) {
    // 雷达 5 维：avg_view / avg_like / avg_coin / avg_fav / video_cnt
    const DIMS = ['avg_view','avg_like','avg_coin','avg_fav','video_cnt'];
    const LABELS = ['平均播放','平均点赞','平均投币','平均收藏','上榜视频'];
    const maxVals = DIMS.map(d => Math.max(...data.map(u => u[d] || 0)) || 1);

    const COLORS = ['#FB7299','#00A1D6','#FFB11B','#7c3aed','#10b981'];

    if (!radarChart) radarChart = echarts.init(document.getElementById('radarCompare'));

    radarChart.setOption({
      tooltip: { trigger: 'item' },
      legend: { data: data.map(u => u.up_name), bottom: 0, textStyle: { fontSize: 12 } },
      radar: {
        indicator: DIMS.map((d, i) => ({ name: LABELS[i], max: maxVals[i] })),
        axisName: { color: '#6b7280', fontSize: 11 },
        splitLine: { lineStyle: { color: 'rgba(0,0,0,.07)' } },
      },
      series: [{
        type: 'radar',
        data: data.map((u, i) => ({
          name:  u.up_name,
          value: DIMS.map(d => u[d] || 0),
          areaStyle: { color: COLORS[i % COLORS.length] + '22' },
          lineStyle: { color: COLORS[i % COLORS.length], width: 2 },
          itemStyle: { color: COLORS[i % COLORS.length] },
        })),
      }],
    });
    window.addEventListener('resize', () => radarChart.resize());
  }

  /* ECharts 分组柱状图（4 指标均值） */
  function drawBar(data) {
    const METRICS = [
      { key: 'avg_view', label: '平均播放' },
      { key: 'avg_like', label: '平均点赞' },
      { key: 'avg_coin', label: '平均投币' },
      { key: 'avg_fav',  label: '平均收藏' },
    ];
    const COLORS = ['#FB7299','#00A1D6','#FFB11B','#7c3aed','#10b981'];

    if (!barChart) barChart = echarts.init(document.getElementById('barCompare'));

    barChart.setOption({
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      legend: { data: data.map(u => u.up_name), bottom: 0, textStyle: { fontSize: 11 } },
      grid: { left: 60, right: 20, top: 20, bottom: 60 },
      xAxis: { type: 'category', data: METRICS.map(m => m.label), axisLabel: { fontSize: 11 } },
      yAxis: { type: 'value', axisLabel: { formatter: v => fmtNum(v) } },
      series: data.map((u, i) => ({
        name:      u.up_name,
        type:      'bar',
        barGap:    '5%',
        data:      METRICS.map(m => u[m.key] || 0),
        itemStyle: { color: COLORS[i % COLORS.length], borderRadius: [4, 4, 0, 0] },
      })),
    });
    window.addEventListener('resize', () => barChart.resize());
  }

  /* UP 汇总卡片 */
  function drawSummaryCards(data) {
    const COLORS = ['#FB7299','#00A1D6','#FFB11B','#7c3aed','#10b981'];
    document.getElementById('upSummaryCards').innerHTML = data.map((u, i) => `
      <div class="card" style="flex:1;min-width:180px;border-top:3px solid ${COLORS[i % COLORS.length]}">
        <p style="font-weight:700;margin-bottom:10px;color:${COLORS[i % COLORS.length]}">
          <i class="bi bi-person-fill"></i> ${u.up_name}
        </p>
        <table class="metrics-table">
          <tr><td>上榜视频</td><td>${u.video_cnt}</td></tr>
          <tr><td>平均播放</td><td>${fmtNum(u.avg_view)}</td></tr>
          <tr><td>平均点赞</td><td>${fmtNum(u.avg_like)}</td></tr>
          <tr><td>平均投币</td><td>${fmtNum(u.avg_coin)}</td></tr>
          <tr><td>平均收藏</td><td>${fmtNum(u.avg_fav)}</td></tr>
        </table>
      </div>`).join('');
  }

  // 暴露给 HTML onclick
  window.ComparePage = { init, addUp, removeUp, clearAll, runCompare };
  return { init, addUp, removeUp, clearAll, runCompare };
})();

/* ══════════════════════════════════════════════════
   每周榜单页
   ══════════════════════════════════════════════════ */
const RankingPage = (() => {
  let latestItems = [];

  async function init() {
    const [weeks, categories] = await Promise.all([
      api.get('/api/weeks'),
      api.get('/api/categories'),
    ]);
    const weekSelect = document.getElementById('weekSelect');
    weekSelect.innerHTML = weeks.map(w =>
      `<option value="${w.week_id}">${w.year} 第 ${w.week_number} 期 · ${w.subject || ''}</option>`
    ).join('');
    const cat = document.getElementById('rankCategory');
    categories.forEach(row => {
      const opt = document.createElement('option');
      opt.value = row.tname;
      opt.textContent = `${row.tname} (${row.count})`;
      cat.appendChild(opt);
    });
    document.getElementById('rankKeyword').addEventListener('keydown', e => {
      if (e.key === 'Enter') loadRanking();
    });
    document.getElementById('rankSort').addEventListener('change', () => {
      const order = document.getElementById('rankOrder');
      order.value = document.getElementById('rankSort').value === 'rank' ? 'asc' : 'desc';
    });
    await loadRanking();
  }

  async function loadRanking() {
    const week_id = document.getElementById('weekSelect').value;
    const tname = document.getElementById('rankCategory').value;
    const keyword = document.getElementById('rankKeyword').value.trim();
    const sort_by = document.getElementById('rankSort').value;
    const order = document.getElementById('rankOrder').value;
    document.getElementById('rankingStatus').textContent = 'Loading';
    const data = await api.get('/api/ranking', { week_id, tname, keyword, sort_by, order });
    latestItems = data.items || [];
    const meta = document.getElementById('rankingMeta');
    meta.textContent = data.week
      ? `${data.week.year} 第 ${data.week.week_number} 期 · ${data.week.start_date} 至 ${data.week.end_date}`
      : '暂无榜单数据';
    const summary = data.summary || {};
    document.getElementById('rankKpiWeek').textContent = data.week ? `${data.week.year} / ${data.week.week_number}` : '—';
    document.getElementById('rankKpiCount').textContent = (summary.count || 0).toLocaleString();
    document.getElementById('rankKpiView').textContent = fmtNum(summary.total_view || 0);
    document.getElementById('rankKpiLike').textContent = fmtNum(summary.total_like || 0);
    document.getElementById('rankKpiCategory').textContent = summary.categories || 0;
    document.getElementById('rankingStatus').textContent = `${latestItems.length} rows`;

    const empty = document.getElementById('rankingEmpty');
    if (!latestItems.length) {
      document.getElementById('rankingRows').innerHTML = '';
      document.getElementById('rankingTopList').innerHTML = '';
      document.getElementById('rankingCategoryList').innerHTML = '';
      empty.style.display = '';
      return;
    }
    empty.style.display = 'none';

    document.getElementById('rankingRows').innerHTML = latestItems.map(v => `
      <tr>
        <td><span class="rank-badge">${v.rank_position}</span></td>
        <td>
          <div class="title-cell">${v.title}</div>
          <small class="text-muted">${v.bvid}${v.weekly_reason ? ` · ${v.weekly_reason}` : ''}</small>
        </td>
        <td>${v.up || '—'}</td>
        <td>${v.tname || '—'}</td>
        <td>${fmtNum(v.view)}</td>
        <td>${fmtNum(v.like)}</td>
        <td>${fmtNum(v.favorite)}</td>
        <td><a class="btn btn-secondary" href="/video/${v.bvid}"><i class="bi bi-eye"></i> 查看</a></td>
      </tr>`).join('');

    renderSidePanels(latestItems);
  }

  function renderSidePanels(items) {
    const top3 = [...items].sort((a, b) => (a.rank_position || 999) - (b.rank_position || 999)).slice(0, 3);
    document.getElementById('rankingTopList').innerHTML = top3.map(v => `
      <a class="compact-item" href="/video/${v.bvid}">
        <strong>#${v.rank_position} ${v.title}</strong>
        <span>${v.up || '—'} · ${fmtNum(v.view)} 播放</span>
      </a>`).join('');

    const counts = {};
    items.forEach(v => { counts[v.tname || 'Unknown'] = (counts[v.tname || 'Unknown'] || 0) + 1; });
    const rows = Object.entries(counts).sort((a, b) => b[1] - a[1]).slice(0, 8);
    const max = Math.max(...rows.map(([, value]) => value), 1);
    document.getElementById('rankingCategoryList').innerHTML = rows.map(([name, value]) => `
      <div class="category-bar-row">
        <span class="category-bar-name" title="${name}">${name}</span>
        <span class="category-bar-track"><span class="category-bar-fill" style="width:${(value / max) * 100}%"></span></span>
        <span class="category-bar-value">${value}</span>
      </div>`).join('');
  }

  window.RankingPage = { init, loadRanking };
  return { init, loadRanking };
})();

/* ══════════════════════════════════════════════════
   统计看板页
   ══════════════════════════════════════════════════ */
const StatsPage = (() => {
  async function init() {
    await loadSummary();
  }

  async function loadSummary() {
    try {
      const data = await api.get('/api/stats/summary');
      const overview = data.overview || {};
      const users = data.users || {};
      const workload = data.workload || {};
      document.getElementById('statsVideoCount').textContent = fmtNum(overview.video_count || 0);
      document.getElementById('statsUploaderCount').textContent = fmtNum(overview.uploader_count || 0);
      document.getElementById('statsUserCount').textContent = fmtNum(users.user_count || 0);
      document.getElementById('statsFavoriteCount').textContent = fmtNum(workload.favorite_count || 0);
      document.getElementById('statsCommentCount').textContent = fmtNum(workload.comment_count || 0);

      const workloadRows = [
        ['周榜关系', workload.ranking_count],
        ['统计快照', workload.stat_count],
        ['标签关系', workload.video_tag_count],
        ['用户收藏', workload.favorite_count],
        ['用户评论', workload.comment_count],
      ];
      document.getElementById('statsWorkloadRows').innerHTML = workloadRows.map(([label, value]) =>
        `<tr><td>${label}</td><td>${fmtNum(value || 0)}</td></tr>`
      ).join('');

      const categories = data.categories || [];
      const max = Math.max(...categories.map(row => row.value), 1);
      document.getElementById('statsCategoryBars').innerHTML = categories.map(row => `
        <div class="category-bar-row">
          <span class="category-bar-name" title="${row.name}">${row.name}</span>
          <span class="category-bar-track"><span class="category-bar-fill" style="width:${(row.value / max) * 100}%"></span></span>
          <span class="category-bar-value">${row.value}</span>
        </div>`).join('');
    } catch (err) {
      showToast('统计摘要加载失败：' + err.message);
    }
  }

  function openChart(file, title, btn) {
    document.querySelectorAll('.chart-link').forEach(el => el.classList.remove('active'));
    if (btn) btn.classList.add('active');
    const src = `/viz/${file}.html`;
    const loading = document.getElementById('chartLoading');
    const frame = document.getElementById('chartFrame');
    document.getElementById('chartTitle').textContent = title;
    document.getElementById('chartOpenNew').href = src;
    loading.style.display = 'flex';
    frame.src = src;
  }

  function frameLoaded() {
    const loading = document.getElementById('chartLoading');
    if (loading) loading.style.display = 'none';
    const frame = document.getElementById('chartFrame');
    setTimeout(() => {
      try { frame.contentWindow.dispatchEvent(new Event('resize')); } catch(e) {}
    }, 120);
  }

  function filterCharts() {
    const keyword = document.getElementById('chartSearch').value.trim().toLowerCase();
    document.querySelectorAll('.chart-group').forEach(group => {
      let visibleCount = 0;
      group.querySelectorAll('.chart-link').forEach(btn => {
        const title = (btn.dataset.title || '').toLowerCase();
        const file = (btn.dataset.file || '').toLowerCase();
        const visible = !keyword || title.includes(keyword) || file.includes(keyword);
        btn.style.display = visible ? '' : 'none';
        if (visible) visibleCount += 1;
      });
      group.style.display = visibleCount ? '' : 'none';
    });
  }

  window.StatsPage = { init, openChart, frameLoaded, filterCharts };
  return { init, openChart, frameLoaded, filterCharts };
})();

/* ══════════════════════════════════════════════════
   收藏页
   ══════════════════════════════════════════════════ */
const FavoritesPage = (() => {
  async function init() {
    await load();
  }

  async function removeFavorite(bvid) {
    const res = await fetch(`/api/favorites/${bvid}`, { method: 'DELETE' });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    showToast('已取消收藏');
    await load();
  }

  async function load() {
    const grid = document.getElementById('favoriteGrid');
    const empty = document.getElementById('favoriteEmpty');
    renderSkeletons(grid, 4);
    const rows = await api.get('/api/favorites');
    if (!rows.length) {
      grid.innerHTML = '';
      empty.style.display = '';
      return;
    }
    empty.style.display = 'none';
    grid.innerHTML = rows.map(v => `
      <div class="video-card">
        <a href="/video/${v.bvid}" style="text-decoration:none;color:inherit">
          <div class="video-card-cover">${coverHtml(v.pic, v.title, v.tname)}</div>
          <div class="video-card-body">
            <div class="video-card-title">${v.title}</div>
            <div class="video-card-up"><i class="bi bi-person-circle"></i> ${v.up || '—'}</div>
            <div class="video-card-stats">
              <span><i class="bi bi-play-fill"></i> ${fmtNum(v.view)}</span>
              <span><i class="bi bi-clock"></i> ${v.favorite_time}</span>
            </div>
          </div>
        </a>
        <div style="padding:0 14px 14px">
          <button class="btn btn-secondary" onclick="FavoritesPage.removeFavorite('${v.bvid}')">
            <i class="bi bi-trash"></i> 移除
          </button>
        </div>
      </div>`).join('');
  }

  window.FavoritesPage = { init, removeFavorite };
  return { init, removeFavorite };
})();

/* ══════════════════════════════════════════════════
   管理员视频管理
   ══════════════════════════════════════════════════ */
const AdminVideosPage = (() => {
  let rows = [];

  function formData() {
    return {
      bvid: document.getElementById('adminBvid').value.trim(),
      title: document.getElementById('adminTitle').value.trim(),
      up: document.getElementById('adminUp').value.trim(),
      tname: document.getElementById('adminTname').value.trim(),
      desc: document.getElementById('adminDesc').value.trim(),
      pic: document.getElementById('adminPic').value.trim(),
      view: document.getElementById('adminView').value,
      like: document.getElementById('adminLike').value,
      coin: document.getElementById('adminCoin').value,
      favorite: document.getElementById('adminFavorite').value,
      share: document.getElementById('adminShare').value,
      reply: document.getElementById('adminReply').value,
      danmaku: document.getElementById('adminDanmaku').value,
    };
  }

  function resetForm() {
    ['adminOriginalBvid','adminBvid','adminTitle','adminUp','adminTname','adminDesc','adminPic'].forEach(id => {
      document.getElementById(id).value = '';
    });
    ['adminView','adminLike','adminCoin','adminFavorite','adminShare','adminReply','adminDanmaku'].forEach(id => {
      document.getElementById(id).value = 0;
    });
    document.getElementById('adminBvid').disabled = false;
  }

  async function save() {
    const original = document.getElementById('adminOriginalBvid').value;
    const body = formData();
    const url = original ? `/api/admin/videos/${original}` : '/api/admin/videos';
    const method = original ? 'PUT' : 'POST';
    const res = await fetch(url, {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (!res.ok) {
      showToast(data.error || '保存失败');
      return;
    }
    showToast('保存成功');
    resetForm();
    await load();
  }

  function edit(bvid) {
    const v = rows.find(item => item.bvid === bvid);
    if (!v) return;
    document.getElementById('adminOriginalBvid').value = v.bvid;
    document.getElementById('adminBvid').value = v.bvid;
    document.getElementById('adminBvid').disabled = true;
    document.getElementById('adminTitle').value = v.title || '';
    document.getElementById('adminUp').value = v.up || '';
    document.getElementById('adminTname').value = v.tname || '';
    document.getElementById('adminDesc').value = v.desc || '';
    document.getElementById('adminPic').value = v.pic || '';
    document.getElementById('adminView').value = v.view || 0;
    document.getElementById('adminLike').value = v.like || 0;
    document.getElementById('adminCoin').value = v.coin || 0;
    document.getElementById('adminFavorite').value = v.favorite || 0;
    document.getElementById('adminShare').value = v.share || 0;
    document.getElementById('adminReply').value = v.reply || 0;
    document.getElementById('adminDanmaku').value = v.danmaku || 0;
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  async function remove(bvid) {
    if (!confirm(`确认删除 ${bvid} 吗？`)) return;
    const res = await fetch(`/api/admin/videos/${bvid}`, { method: 'DELETE' });
    const data = await res.json();
    if (!res.ok) {
      showToast(data.error || '删除失败');
      return;
    }
    showToast('删除成功');
    await load();
  }

  async function load() {
    const keyword = document.getElementById('adminKeyword').value.trim();
    const data = await api.get('/api/admin/videos', { keyword, per_page: 30 });
    rows = data.items;
    document.getElementById('adminVideoRows').innerHTML = rows.map(v => `
      <tr>
        <td><code>${v.bvid}</code></td>
        <td><div class="title-cell">${v.title}</div></td>
        <td>${v.up || '—'}</td>
        <td>${v.tname || '—'}</td>
        <td>${fmtNum(v.view)}</td>
        <td>
          <button class="btn btn-secondary" onclick="AdminVideosPage.edit('${v.bvid}')"><i class="bi bi-pencil"></i> 编辑</button>
          <button class="btn btn-outline" onclick="AdminVideosPage.remove('${v.bvid}')"><i class="bi bi-trash"></i> 删除</button>
        </td>
      </tr>`).join('');
  }

  async function init() {
    await load();
  }

  window.AdminVideosPage = { init, load, save, edit, remove, resetForm };
  return { init, load, save, edit, remove, resetForm };
})();

/* ══════════════════════════════════════════════════
   管理员日志
   ══════════════════════════════════════════════════ */
const AdminLogsPage = (() => {
  async function init() {
    const rows = await api.get('/api/admin/logs');
    document.getElementById('logRows').innerHTML = rows.map(r => `
      <tr>
        <td>${r.log_id}</td>
        <td>${r.admin_name}</td>
        <td><span class="badge badge-pink">${r.action_type}</span></td>
        <td>${r.target_table}</td>
        <td>${r.target_id || '—'}</td>
        <td>${r.action_time}</td>
      </tr>`).join('');
  }
  window.AdminLogsPage = { init };
  return { init };
})();
