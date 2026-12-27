import { market, equity, spark, colors } from './charts.js';

const $ = (s) => document.querySelector(s);
const icons = {
  grid: 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  test: 'M9 3h6M10 3v7l-6 9q-1 2 2 2h12q3 0 2-2l-6-9V3M8 14h8',
  file: 'M5 2h9l5 5v15H5zM14 2v6h5M9 12h6m-6 4h6',
  calendar: 'M4 5h16v16H4zM8 3v4m8-4v4M4 10h16',
  reload: 'M20 10a8 8 0 1 0-1 7M20 4v6h-6',
  moon: 'M20 15A9 9 0 0 1 9 3a9 9 0 1 0 11 12Z',
  sun: 'M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1',
  wallet: 'M20 8V5H5a2 2 0 0 0-2 2v11a2 2 0 0 0 2 2h15v-5M3 8h17v3m1 0h-6v4h6z',
  activity: 'M2 12h5l3-8 4 16 3-8h5',
  bars: 'M4 20v-7m5 7V5m6 15V9m5 11V2',
  trend: 'M3 17l7-7 4 4 7-8m-6 0h6v6',
  expand: 'M3 9V3h6m6 0h6v6M3 15v6h6m6 0h6v-6',
  close: 'M5 5l14 14M5 19 19 5',
  info: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 11v5m0-9v.5',
  clock: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 6v6l4 2',
  pause: 'M9 5v14m6-14v14',
  external: 'M14 4h6v6M20 4 10 14M9 5H4v15h15v-5',
  waves: 'M2 8q5-5 10 0t10 0M2 16q5-5 10 0t10 0',
  candles: 'M6 3v5m0 8v5M3 8h6v8H3zM18 2v3m0 8v6m-3-14h6v8h-6z',
  down: 'M3 6l7 7 4-4 7 8m-6 0h6v-6',
};
const icon = (name) =>
  `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${name === 'pause' ? 3 : 1.8}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${icons[name]}"/></svg>`;
document.querySelectorAll('[data-icon]').forEach((i) => (i.innerHTML = icon(i.dataset.icon)));
const fmt = (v, d = 2) =>
  v == null ? '—' : v.toLocaleString('vi-VN', { minimumFractionDigits: d, maximumFractionDigits: d });
const pct = (v) => (v == null ? '—' : (v > 0 ? '+' : '') + fmt(v) + '%');
const ratio = (v) => (v == null ? '—' : pct(v * 100));
const date = (s) => s.slice(0, 10).split('-').reverse().join('/');
const sign = (v) => (v == null || v === 0 ? '' : v > 0 ? 'pos' : 'neg');
const text = (sel, v) => ($(sel).textContent = v);
const swatch = (c) => `<span class="swatch" style="--color:${c}"></span>`;
const data = {};
let period = '1h',
  view = 'overview';
const visible = [true, true, true];

function summary() {
  const s = data.summary,
    day = data['1d']?.at(-1);
  const bars = (data['1h'] || []).filter((b) => b.open_time.startsWith(s?.as_of));
  text('#asof', s ? 'Dữ liệu ngày ' + date(s.as_of) + ' · UTC' : 'Chưa có dữ liệu ngày');
  text('#price', fmt(s?.last_price));
  text('#change', pct(s?.change_24h_pct));
  $('#change').className = 'stat ' + sign(s?.change_24h_pct);
  text('#volume', fmt(day?.volume));
  text('#trend', { UPTREND: 'Tăng', DOWNTREND: 'Giảm', SIDEWAYS: 'Đi ngang' }[s?.trend] || '—');
  $('#trend').title =
    day?.indicators.ema_200 == null
      ? 'Chưa đủ 200 nến ngày để xác nhận xu hướng dài hạn.'
      : 'Xu hướng theo EMA50 và EMA200';
  const blue = 'var(--spark)',
    tone = s?.change_24h_pct < 0 ? 'var(--red)' : 'var(--green)';
  $('#price-mini').innerHTML = spark(
    bars.map((r) => r.close),
    blue,
  );
  $('#change-mini').innerHTML = spark(
    bars.map((r) => 100 * (r.close / r.open - 1)),
    tone,
  );
  $('#change-mini').title = 'Biến động từng giờ trong ngày';
  $('#volume-mini').innerHTML = spark(
    bars.map((r) => r.volume),
    'var(--violet)',
    true,
  );
  const trend = s?.trend;
  $('#trend-mini').innerHTML = trend
    ? icon({ UPTREND: 'trend', DOWNTREND: 'down', SIDEWAYS: 'waves' }[trend])
    : '';
  const trendColor = { UPTREND: 'pos', DOWNTREND: 'neg', SIDEWAYS: 'neutral' }[trend] || '';
  $('#trend').className = 'stat ' + trendColor;
  $('#trend-mini').className = 'mini ' + trendColor;
  renderSignal(s?.signal);
  renderLevels(s);
}

function renderSignal(sig) {
  $('#decision').className = 'badge ' + (sig?.signal || '');
  $('#decision').innerHTML = sig
    ? `<i>${icon({ HOLD: 'pause', BUY: 'trend', SELL: 'down' }[sig.signal])}</i>${sig.signal}`
    : '—';
  text('#agree', sig ? `${sig.agree_count}/${sig.total_rules} chỉ báo đồng thuận` : 'Chưa có tín hiệu');
  text('#score', sig ? 'Điểm ' + sig.score : '');
  $('#meter').innerHTML = Array.from(
    { length: sig?.total_rules || 0 },
    (_, i) => `<span class="${i < sig.agree_count ? 'active' : ''}"></span>`,
  ).join('');
  const names = ['EMA 20/50', 'EMA 200', 'RSI (14)', 'MACD', 'Bollinger Bands', 'Khối lượng'];
  const pending = $('#pending ul');
  pending.replaceChildren();
  $('#reasons').replaceChildren();
  sig?.reasons.forEach((reason, i) => {
    const item = document.createElement('li');
    if (reason.endsWith(': chưa đủ dữ liệu.')) {
      item.textContent = reason.split(':')[0];
      pending.append(item);
      return;
    }
    item.innerHTML = `<i>${icon(['trend', 'candles', 'activity', 'bars', 'waves', 'bars'][i] || 'info')}</i><div><strong></strong><span></span></div>`;
    item.querySelector('strong').textContent = names[i] || 'Nhận định';
    item.querySelector('span').textContent = reason;
    $('#reasons').append(item);
  });
  $('#pending').hidden = !pending.childElementCount;
  $('.signal-note').hidden = !sig;
}

function renderLevels(s) {
  text('#level-period', s ? (s.levels.interval === '1h' ? '1 giờ' : '1 ngày') + ' · USDT' : '');
  text('#distance', s ? 'Chênh lệch so với giá đóng cửa' : 'Chưa có dữ liệu vùng giá');
  $('#level-data').innerHTML = s
    ? [
        ['resistance', 'Kháng cự', 'neg'],
        ['support', 'Hỗ trợ', 'pos'],
      ]
        .map(([k, n, c]) => {
          const prices = s.levels[k].map(
            (p) =>
              `<div class="level-row"><span>${fmt(p)}</span><small>${pct((p / s.last_price - 1) * 100)}</small></div>`,
          );
          return `<div class="level-group"><b class="${c}">${n}</b><div>${prices.join('') || 'Chưa xác nhận'}</div></div>`;
        })
        .join('')
    : '';
}

function draw() {
  if (view === 'backtest' && data.backtest) equity($('#equity'), data.backtest.equity_curve);
  if (view !== 'overview') return;
  const rows = data[period] || [];
  document
    .querySelectorAll('[data-period]')
    .forEach((b) => b.setAttribute('aria-pressed', b.dataset.period === period));
  $('#ema').innerHTML = [20, 50, 200]
    .map((n, i) => {
      const v = rows.at(-1)?.indicators['ema_' + n];
      return `<button aria-pressed="${visible[i]}" data-i="${i}" title="${v == null ? 'Chưa đủ ' + n + ' nến' : 'Ẩn hoặc hiện đường EMA'}">${swatch(colors[i])}EMA${n} <span>${fmt(v)}</span></button>`;
    })
    .join('');
  text('#candle-count', rows.length + ' nến');
  $('.chart-foot').hidden = !rows.length;
  text('#markers', '');
  market($('#panels'), rows, data.signals || [], period, visible);
  if (!data.signals) text('#markers', 'Thiếu dữ liệu tín hiệu');
}

function backtest() {
  const b = data.backtest,
    box = $('#performance');
  if (!b) {
    text('#period', '');
    box.innerHTML = '<article>Chưa có kết quả kiểm thử.</article>';
    return;
  }
  const m = b.metrics;
  text('#period', date(m.period_start) + ' – ' + date(m.period_end) + ' · ' + m.days + ' ngày');
  const metrics = [
    ['Lợi nhuận chiến lược', ratio(m.total_return)],
    ['Mua và nắm giữ', ratio(m.buy_hold_return)],
    ['Sụt giảm tối đa', fmt(m.max_drawdown * 100) + '%'],
    ['Tỷ lệ thắng', m.win_rate == null ? '—' : fmt(m.win_rate * 100) + '%'],
    ['Lợi nhuận năm', ratio(m.annualized_return)],
    ['Trung bình mỗi lệnh', ratio(m.average_trade_return)],
    ['Hệ số lợi nhuận', fmt(m.profit_factor)],
    ['Số giao dịch', m.trade_count],
  ];
  box.innerHTML = `<div class="stats">${metrics.map(([label, value]) => `<article><div class="label">${label}</div><div class="stat">${value}</div></article>`).join('')}</div>
  <article><h2>Giá trị danh mục · USDT</h2><div class="legend"><span class="pill">${swatch('var(--blue)')}Chiến lược</span><span class="pill">${swatch(colors[0])}Mua và nắm giữ</span></div>
  <svg id="equity" class="plot" role="img" aria-label="Đường vốn so với mua và nắm giữ"></svg>
  <p class="muted">Vốn đầu kỳ ${fmt(m.capital)} USDT · Phí mỗi chiều ${fmt(m.fee * 100)}% · Trễ ${m.delay_days} ngày</p>
  ${m.total_return < m.buy_hold_return ? '<p class="empty">Chiến lược có lợi nhuận thấp hơn mua và nắm giữ sau phí.</p>' : ''}</article>
  <article><h2>Lịch sử giao dịch</h2><div class="scroll"><table><thead><tr><th>Ngày vào</th><th>Giá mua</th><th>Ngày ra</th><th>Giá bán</th><th>Lãi/lỗ (USDT)</th><th>Lợi nhuận</th></tr></thead>
  <tbody>${b.trades.map((t) => `<tr><td>${date(t.entry_date)}</td><td>${fmt(t.entry_price)}</td><td>${date(t.exit_date)}</td><td>${fmt(t.exit_price)}</td><td class="${sign(t.pnl)}">${fmt(t.pnl)}</td><td>${ratio(t.trade_return)}</td></tr>`).join('')}</tbody></table></div>
  ${!b.trades.length ? '<p class="empty">Không có giao dịch trong kỳ. Chưa đủ dữ liệu để đánh giá chiến lược.</p>' : ''}</article>`;
}

function reports() {
  const items = data.reports || [];
  text('#report-count', items.length + ' báo cáo');
  $('#documents').innerHTML =
    items
      .map(
        (r) =>
          `<a class="doc" target="_blank" rel="noopener" href="${r.url}"><span><i>${icon('file')}</i>Bitcoin · ${date(r.date)}</span><span>Đọc báo cáo <i>${icon('external')}</i></span></a>`,
      )
      .join('') || '<p class="empty">Chưa có báo cáo HTML.</p>';
}

function navigate() {
  if ($('#fullscreen').open) expand();
  view = ['overview', 'backtest', 'reports'].find((k) => '#' + k === location.hash) || 'overview';
  document.querySelectorAll('main > section').forEach((s) => (s.hidden = s.id !== view));
  document.querySelectorAll('nav a').forEach((a) => {
    if (a.hash === '#' + view) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  });
  draw();
  window.scrollTo(0, 0);
}
async function load() {
  $('#reload').disabled = true;
  text('#status', 'Đang tải');
  const endpoints = {
    summary: 'summary',
    '1h': 'candles?interval=1h',
    '1d': 'candles?interval=1d',
    signals: 'signals',
    backtest: 'backtest',
    reports: 'reports',
    health: 'health',
  };
  const errors = [];
  await Promise.all(
    Object.entries(endpoints).map(async ([name, path]) => {
      try {
        const r = await fetch('/api/' + path, { cache: 'no-store', signal: AbortSignal.timeout(15000) });
        const result = await r.json();
        if (!r.ok) throw new Error(result.detail || 'Lỗi dữ liệu');
        data[name] = result;
      } catch (err) {
        data[name] = null;
        errors.push(err.message);
      }
    }),
  );
  $('#errors').hidden = !errors.length;
  text('#errors', [...new Set(errors)].join(' '));
  text('#status', errors.length ? 'Thiếu dữ liệu' : 'Đã kết nối');
  $('#status').className = errors.length ? 'neg' : 'ok';
  $('#reload').disabled = false;
  summary();
  backtest();
  reports();
  draw();
}

function theme(dark) {
  document.documentElement.classList.toggle('dark', dark);
  $('#theme i').innerHTML = icon(dark ? 'sun' : 'moon');
  $('#theme').title = dark ? 'Chuyển sang giao diện sáng' : 'Chuyển sang giao diện tối';
  $('#theme').setAttribute('aria-label', $('#theme').title);
  localStorage.setItem('bitscope-mode', dark ? 'dark' : 'light');
}
const dialog = $('#fullscreen');
function expand() {
  const open = !dialog.open;
  if (open) {
    dialog.append($('#market'));
    dialog.showModal();
  } else {
    dialog.close();
    $('.columns').prepend($('#market'));
  }
  $('#expand i').innerHTML = icon(open ? 'close' : 'expand');
  $('#expand').title = open ? 'Thu nhỏ' : 'Phóng to biểu đồ';
  $('#expand').setAttribute('aria-label', $('#expand').title);
  $('#expand').focus({ preventScroll: true });
  draw();
}
theme(localStorage.getItem('bitscope-mode') === 'dark');
$('.skip').onclick = (e) => {
  e.preventDefault();
  $('#content').focus();
};
$('#theme').onclick = () => theme(!document.documentElement.classList.contains('dark'));
$('#reload').onclick = load;
$('#expand').onclick = expand;
dialog.oncancel = (e) => {
  e.preventDefault();
  expand();
};
$('.switch').onclick = (e) => {
  if (e.target.dataset.period) {
    period = e.target.dataset.period;
    draw();
  }
};
$('#ema').onclick = (e) => {
  const b = e.target.closest('button');
  if (b) {
    const i = b.dataset.i;
    visible[i] = !visible[i];
    draw();
    $('#ema').children[i].focus();
  }
};
window.addEventListener('hashchange', navigate);
let resize;
window.addEventListener('resize', () => {
  clearTimeout(resize);
  resize = setTimeout(draw, 90);
});
navigate();
load();
