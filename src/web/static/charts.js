const green = 'var(--green)',
  red = 'var(--red)',
  blue = 'var(--blue)';
export const colors = ['var(--amber)', 'var(--violet)', 'var(--azure)'];
const num = (value, d = 2) =>
  value == null
    ? '—'
    : value.toLocaleString('vi-VN', { minimumFractionDigits: d, maximumFractionDigits: d });
const time = (value) => {
  const d = new Date(value);
  return d.toISOString().slice(8, 10) + '/' + d.toISOString().slice(5, 7);
};
const zone = (value) => time(value) + ' ' + value.slice(11, 16);
const line = (x, y, x2, y2, attrs = 'class="grid"') =>
  `<line x1="${x}" x2="${x2}" y1="${y}" y2="${y2}" ${attrs}/>`;
const label = (x, y, text, anchor = 'start', attrs = '') =>
  `<text x="${x}" y="${y}" text-anchor="${anchor}" ${attrs}>${text}</text>`;
function path(values, x, y, color, thickness = 1.8) {
  let d = '';
  values.forEach((v, i) => {
    if (v != null) d += (values[i - 1] == null ? 'M' : 'L') + x(i) + ',' + y(v);
  });
  return `<path d="${d}" fill="none" stroke="${color}" stroke-linejoin="round" stroke-linecap="round" stroke-width="${thickness}"/>`;
}

export function spark(values, color, bars = false) {
  if (!values.length) return '';
  const low = bars ? 0 : Math.min(...values),
    high = Math.max(...values);
  const x = (i) => 2 + (i * 96) / Math.max(1, values.length - 1),
    y = (v) => 35 - (30 * (v - low)) / (high - low || 1);
  const area = values.map((v, i) => x(i) + ',' + y(v)).join(' ');
  const content = bars
    ? values
        .map((v, i) =>
          line(
            x(i),
            y(v),
            x(i),
            37,
            `stroke="${color}" stroke-width="2.6" stroke-linecap="round" opacity="${0.45 + (0.55 * v) / (high || 1)}"`,
          ),
        )
        .join('')
    : `<polygon points="2,40 ${area} 98,40" fill="${color}" opacity=".08"/>` +
      path(values, x, y, color, 2);
  return `<svg aria-hidden="true" viewBox="0 0 100 40">${content}</svg>`;
}

function axes(el, low, high, rows, labels = false, scale = 4, lastPrice = null) {
  const w = el.clientWidth,
    h = el.clientHeight,
    left = 15,
    right = w - (w < 500 ? 62 : 82),
    top = 14,
    bottom = h - (labels ? 32 : 14);
  const step = (right - left) / rows.length,
    x = (i) => left + (i + 0.5) * step;
  const y = (v) => top + ((high - v) * (bottom - top)) / (high - low);
  let grid = '';
  for (let i = 0; i <= scale; i++) {
    const v = low + ((high - low) * i) / scale;
    grid += line(left, y(v), right, y(v));
    if (lastPrice === null || Math.abs(y(v) - y(lastPrice)) > 18)
      grid += label(right + 8, y(v) + 4, num(v, high - low < 10 ? 2 : 0));
  }
  const ticks = Math.min(rows.length, w < 340 ? 3 : w < 500 ? 4 : w < 600 ? 5 : 7);
  for (let j = 0; j < ticks; j++) {
    const index = Math.round((j * (rows.length - 1)) / Math.max(1, ticks - 1)),
      t = rows[index].open_time;
    grid += line(x(index), top, x(index), bottom);
    if (labels)
      grid += label(
        x(index),
        h - 8,
        time(t) + (t.length > 10 && t.slice(11, 16) !== '00:00' ? ' ' + t.slice(11, 13) + 'h' : ''),
        j === 0 ? 'start' : j === ticks - 1 ? 'end' : 'middle',
      );
  }
  return { x, y, left, right, step, grid, top, bottom };
}

function range(values) {
  const v = values.filter(Number.isFinite),
    min = Math.min(...v),
    max = Math.max(...v);
  const pad = Math.max((max - min) * 0.1, Math.abs(max) * 0.0001, 0.01);
  return [min - pad, max + pad];
}

export function market(root, rows, signals, period, visible) {
  if (!rows.length) {
    root.innerHTML = '<p class="empty">Chưa có dữ liệu nến.</p>';
    return;
  }
  const last = rows.at(-1),
    ind = last.indicators;
  root.innerHTML = `<div class="plots"><div role="slider" tabindex="0" aria-label="Nến Bitcoin theo ${period === '1h' ? 'giờ' : 'ngày'}" aria-describedby="inspect-hint" aria-valuemin="1" aria-valuemax="${rows.length}">
    <svg class="plot" id="price-chart" aria-hidden="true"></svg></div>
    <div class="panel"><div class="legend"><strong>RSI (14)</strong><span style="color:${colors[1]}">${num(ind.rsi_14)}</span></div>
    <svg class="plot" id="rsi" aria-label="RSI"></svg></div>
    <div class="panel"><div class="legend"><strong>MACD (12, 26, 9)</strong><span style="color:${colors[2]}">${num(ind.macd)}</span>
    <span style="color:${colors[0]}">${num(ind.macd_signal)}</span><span class="${ind.macd_hist >= 0 ? 'pos' : 'neg'}">${num(ind.macd_hist)}</span></div>
    <svg class="plot" id="macd" aria-label="MACD"></svg></div></div><div class="tip" aria-hidden="true" hidden></div>`;
  const [price, rsi, macd] = root.querySelectorAll('svg');
  const series = (key) => rows.map((r) => r.indicators[key]);
  const lines = [20, 50, 200].map((n) => series('ema_' + n));
  const domain = rows.flatMap((r) => [r.high, r.low]).concat(...lines.filter((_, i) => visible[i]));
  const { x, y, step, grid, left, right } = axes(price, ...range(domain), rows, false, 5, last.close);
  let candles = grid;
  const width = Math.min(step * 0.7, 22);
  rows.forEach((r, i) => {
    const color = r.close >= r.open ? green : red;
    candles += line(x(i), y(r.high), x(i), y(r.low), `stroke="${color}" stroke-width="1.25"`);
    const hollow = r.close > r.open && width >= 4;
    candles += `<rect x="${x(i) - width / 2}" y="${y(Math.max(r.open, r.close))}" width="${width}" height="${Math.max(1.2, Math.abs(y(r.open) - y(r.close)))}" fill="${hollow ? 'var(--paper)' : color}" stroke="${hollow ? color : 'none'}" stroke-width="1.4" rx=".65"/>`;
  });
  lines.forEach((v, i) => {
    if (visible[i]) candles += path(v, x, y, colors[i]);
  });
  const current = y(last.close),
    tone = last.close >= last.open ? green : red;
  candles +=
    line(left, current, right, current, `stroke="${tone}" stroke-dasharray="4 3"`) +
    `<rect x="${right}" y="${current - 10}" width="80" height="20" rx="3" fill="${tone}"/>` +
    label(
      right + 5,
      current + 4,
      num(last.close, price.clientWidth < 500 ? 0 : 2),
      'start',
      'style="fill:var(--paper);font-weight:600"',
    );
  // Daily decisions are known only at the closing hour, never at the first hour.
  const dates = new Map(
    signals.filter((s) => s.signal !== 'HOLD').map((s) => [s.open_time.slice(0, 10), s.signal]),
  );
  const markers = [];
  rows.forEach((r, i) => {
    const signal = dates.get(r.open_time.slice(0, 10));
    if (!signal || (period === '1h' && r.open_time.slice(11, 13) !== '23')) return;
    const buy = signal === 'BUY',
      direction = buy ? 1 : -1;
    const cx = x(i);
    let cy = y(buy ? r.low : r.high) + direction * 9;
    // Keep consecutive signals at their exact time and stagger only their height.
    const near = markers.filter((m) => cx - m.cx < 10);
    while (near.some((m) => Math.abs(m.cy - cy) < 10)) {
      cy += direction * 10;
      if (cy < 6 || cy > price.clientHeight - 6) {
        cy = y(buy ? r.low : r.high) - direction * 9;
        while (near.some((m) => Math.abs(m.cy - cy) < 10)) cy -= direction * 10;
        break;
      }
    }
    markers.push({ cx, cy });
    candles += `<g transform="translate(${cx} ${cy})"><title>${signal} · ${time(r.open_time)}</title><path transform="scale(1 ${direction})" d="M0 -5L5 4H-5Z" fill="${buy ? green : red}" stroke="var(--paper)" stroke-linejoin="round"/></g>`;
  });
  price.innerHTML = candles;
  document.querySelector('#markers').textContent = markers.length
    ? '▲ Mua / ▼ Bán'
    : 'Không có lệnh mua/bán';
  const a = axes(rsi, 0, 100, rows, false, 2);
  const noData = (el) =>
    label(el.clientWidth / 2, el.clientHeight / 2, 'Chưa đủ nến để tính chỉ báo', 'middle');
  rsi.innerHTML =
    a.grid +
    `<rect x="${left}" y="${a.y(70)}" width="${right - left}" height="${a.y(30) - a.y(70)}" fill="${colors[1]}" opacity=".06"/>` +
    [30, 70]
      .map((v) =>
        line(left, a.y(v), right, a.y(v), 'stroke="#a98adc" stroke-dasharray="4 4" opacity=".7"'),
      )
      .join('') +
    (series('rsi_14').some(Number.isFinite) ? path(series('rsi_14'), x, a.y, colors[1]) : noData(rsi));
  const m = axes(
    macd,
    ...range([0, ...series('macd'), ...series('macd_signal'), ...series('macd_hist')]),
    rows,
    true,
    2,
  );
  macd.innerHTML =
    m.grid +
    series('macd_hist')
      .map((v, i) =>
        v == null
          ? ''
          : line(
              x(i),
              m.y(0),
              x(i),
              m.y(v),
              `stroke="${v < 0 ? red : green}" stroke-width="${width}" opacity=".7"`,
            ),
      )
      .join('') +
    (series('macd').some(Number.isFinite)
      ? path(series('macd'), x, m.y, colors[2]) + path(series('macd_signal'), x, m.y, colors[0])
      : noData(macd));
  for (const el of [price, rsi, macd])
    el.insertAdjacentHTML('beforeend', line(0, 0, 0, el.clientHeight, 'class="cross"'));
  inspectCandles(root, rows, x, left, step);
}

function inspectCandles(root, rows, x, left, step) {
  const plots = root.querySelector('.plots');
  const slider = plots.querySelector('[role="slider"]');
  const tip = root.querySelector('.tip');
  const crosses = plots.querySelectorAll('.cross');
  let index = rows.length - 1;
  function select(i) {
    index = Math.max(0, Math.min(rows.length - 1, i));
    const r = rows[index];
    const fields = [
      ['Mở', r.open],
      ['Cao', r.high],
      ['Thấp', r.low],
      ['Đóng', r.close],
      ['Khối lượng', r.volume],
      ['RSI', r.indicators.rsi_14],
      ['MACD', r.indicators.macd],
    ].map(([name, value]) => [name, num(value)]);
    const stamp = zone(r.open_time) + ' UTC';
    slider.setAttribute('aria-valuenow', index + 1);
    slider.setAttribute('aria-valuetext', [stamp, ...fields.map((pair) => pair.join(' '))].join(', '));
    tip.innerHTML =
      `<strong>${stamp}</strong>` +
      fields.map(([k, v]) => `<div class="row"><span>${k}</span>${v}</div>`).join('');
  }
  select(index);
  function show(i, top = 14) {
    if (i !== index) select(i);
    const box = root.getBoundingClientRect();
    const center = x(index);
    crosses.forEach((el) => {
      el.style.visibility = 'visible';
      el.setAttribute('x1', center);
      el.setAttribute('x2', center);
    });
    tip.hidden = false;
    tip.style.left =
      Math.max(
        2,
        Math.min(
          box.width - tip.offsetWidth - 2,
          center + tip.offsetWidth + 20 > box.width ? center - tip.offsetWidth - 12 : center + 12,
        ),
      ) + 'px';
    tip.style.top = Math.max(0, Math.min(box.height - tip.offsetHeight, top)) + 'px';
  }
  function hide() {
    tip.hidden = true;
    crosses.forEach((el) => (el.style.visibility = 'hidden'));
  }
  function point(e) {
    const box = plots.getBoundingClientRect();
    show(Math.floor((e.clientX - box.left - left) / step), e.clientY - box.top - 55);
  }
  plots.onpointermove = (e) => {
    if (e.pointerType !== 'touch') point(e);
  };
  plots.onpointerleave = (e) => {
    if (e.pointerType !== 'touch') hide();
  };
  plots.onclick = (e) => {
    slider.focus({ preventScroll: true });
    point(e);
  };
  slider.onfocus = () => show(index);
  slider.onblur = hide;
  slider.onkeydown = (e) => {
    if (e.key === 'Escape') return hide();
    const keys = {
      ArrowLeft: index - 1,
      ArrowRight: index + 1,
      ArrowUp: index + 1,
      ArrowDown: index - 1,
      Home: 0,
      End: rows.length - 1,
    };
    if (!Object.hasOwn(keys, e.key)) return;
    e.preventDefault();
    show(keys[e.key]);
  };
}

export function equity(el, points) {
  if (!points.length) return;
  const rows = points.map((p) => ({ ...p, open_time: p.date }));
  const { grid, x, y } = axes(el, ...range(points.flatMap((p) => [p.equity, p.buy_hold])), rows, true);
  el.innerHTML =
    grid +
    ['equity', 'buy_hold']
      .map((key, j) => {
        const color = j ? colors[0] : blue;
        return (
          path(
            points.map((p) => p[key]),
            x,
            y,
            color,
            2.5,
          ) +
          points
            .map(
              (p, i) =>
                `<circle cx="${x(i)}" cy="${y(p[key])}" r="${points.length < 32 ? 4 : 1.5}" fill="${color}"><title>${p.date} · ${num(p[key])} USDT</title></circle>`,
            )
            .join('')
        );
      })
      .join('');
}
