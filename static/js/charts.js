/* Lightweight zero-dependency SVG chart renderer for Neural Nexus Admin Dashboard.
   Works 100% offline without external CDN failures. */

(function () {
  const PALETTE = ['#2563EB', '#7C3AED', '#06B6D4', '#14213D', '#3B82F6', '#8B5CF6', '#0891B2', '#64748B'];

  function esc(str) {
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function renderBarChart(containerId, items, labelKey, valueKey, emptyText) {
    const el = document.getElementById(containerId);
    if (!el) return;
    if (!items || !items.length) {
      el.innerHTML = `<div class="chart-empty">${esc(emptyText || 'No data recorded yet.')}</div>`;
      return;
    }

    const maxVal = Math.max(...items.map((d) => Number(d[valueKey]) || 0), 1);
    const barHeight = 28;
    const gap = 14;
    const labelWidth = 170;
    const chartWidth = 340;
    const totalW = labelWidth + chartWidth + 52;
    const totalH = items.length * (barHeight + gap) + 12;

    const bars = items
      .map((item, i) => {
        const val = Number(item[valueKey]) || 0;
        const w = Math.max(6, Math.round((val / maxVal) * chartWidth));
        const y = i * (barHeight + gap) + 6;
        const rawLabel = String(item[labelKey] || '');
        const label = rawLabel.length > 24 ? rawLabel.slice(0, 22) + '…' : rawLabel;
        const color = PALETTE[i % PALETTE.length];
        return `
          <g>
            <text x="${labelWidth - 10}" y="${y + 18}" text-anchor="end" font-size="12" fill="#334155" font-weight="600">${esc(label)}</text>
            <rect x="${labelWidth}" y="${y + 2}" width="${chartWidth}" height="${barHeight - 4}" rx="8" fill="#F1F5F9"/>
            <rect x="${labelWidth}" y="${y + 2}" width="${w}" height="${barHeight - 4}" rx="8" fill="${color}">
              <title>${esc(rawLabel)}: ${val}</title>
            </rect>
            <text x="${labelWidth + chartWidth + 10}" y="${y + 18}" font-size="12" fill="#14213D" font-weight="700">${val}</text>
          </g>
        `;
      })
      .join('');

    el.innerHTML = `<svg viewBox="0 0 ${totalW} ${totalH}" style="width:100%;height:auto;display:block;" role="img">${bars}</svg>`;
  }

  function renderLineChart(containerId, items, labelKey, valueKey, emptyText, strokeColor) {
    const el = document.getElementById(containerId);
    if (!el) return;
    if (!items || !items.length) {
      el.innerHTML = `<div class="chart-empty">${esc(emptyText || 'No trend data recorded yet.')}</div>`;
      return;
    }

    const w = 540;
    const h = 220;
    const padL = 42;
    const padR = 24;
    const padT = 22;
    const padB = 40;
    const innerW = w - padL - padR;
    const innerH = h - padT - padB;
    const maxVal = Math.max(...items.map((d) => Number(d[valueKey]) || 0), 1);
    const stepX = items.length > 1 ? innerW / (items.length - 1) : innerW / 2;

    const points = items.map((item, i) => {
      const val = Number(item[valueKey]) || 0;
      const x = items.length > 1 ? padL + i * stepX : padL + innerW / 2;
      const y = padT + innerH - (val / maxVal) * innerH;
      return { x, y, val, label: String(item[labelKey] || '') };
    });

    const linePath = points.map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');
    const areaPath =
      points.length > 1
        ? `${linePath} L${points[points.length - 1].x.toFixed(1)},${padT + innerH} L${points[0].x.toFixed(1)},${padT + innerH} Z`
        : '';

    const gridLines = [0, 0.5, 1]
      .map((ratio) => {
        const y = padT + innerH - ratio * innerH;
        const tick = Math.round(ratio * maxVal);
        return `
          <line x1="${padL}" y1="${y}" x2="${w - padR}" y2="${y}" stroke="#E2E8F0" stroke-dasharray="4 4"/>
          <text x="${padL - 8}" y="${y + 4}" text-anchor="end" font-size="11" fill="#64748B">${tick}</text>
        `;
      })
      .join('');

    const dots = points
      .map((p, i) => {
        const showLabel = items.length <= 8 || i === 0 || i === items.length - 1 || i % Math.ceil(items.length / 6) === 0;
        const shortLabel = p.label.length > 7 ? p.label.slice(5) : p.label;
        return `
          <g>
            <circle cx="${p.x}" cy="${p.y}" r="4.5" fill="${strokeColor || '#2563EB'}" stroke="#FFFFFF" stroke-width="2">
              <title>${esc(p.label)}: ${p.val}</title>
            </circle>
            ${showLabel ? `<text x="${p.x}" y="${h - 14}" text-anchor="middle" font-size="10.5" fill="#64748B">${esc(shortLabel)}</text>` : ''}
          </g>
        `;
      })
      .join('');

    el.innerHTML = `
      <svg viewBox="0 0 ${w} ${h}" style="width:100%;height:auto;display:block;" role="img">
        ${gridLines}
        ${areaPath ? `<path d="${areaPath}" fill="${strokeColor || '#2563EB'}" fill-opacity="0.1"/>` : ''}
        ${points.length > 1 ? `<path d="${linePath}" fill="none" stroke="${strokeColor || '#2563EB'}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>` : ''}
        ${dots}
      </svg>
    `;
  }

  window.NNCharts = { renderBarChart, renderLineChart };
})();
