/* Bosh sahifa grafiklari (Chart.js).
 * Ranglar CSS o'zgaruvchilaridan olinadi (--viz-series-1..3, matn va to'r ranglari),
 * shuning uchun yorug'/qorong'i rejim almashganda grafiklar qayta chiziladi.
 * Ma'lumot <script type="application/json" id="..."> ichida keladi:
 *   {"labels": [...], "series": [{"key", "label", "data": [...]}]}
 */
(function () {
  if (!window.Chart) return;

  function css(name) {
    return getComputedStyle(document.querySelector('.viz-root') || document.documentElement)
      .getPropertyValue(name).trim();
  }

  function palette() {
    return {
      series: [css('--viz-series-1'), css('--viz-series-2'), css('--viz-series-3')],
      text: css('--viz-text'),
      muted: css('--viz-text-muted'),
      grid: css('--viz-grid'),
      surface: css('--viz-surface'),
    };
  }

  function read(id) {
    var el = document.getElementById(id);
    return el ? JSON.parse(el.textContent) : null;
  }

  // Sichqoncha ustida turgan oy bo'yicha vertikal chiziq (crosshair)
  var crosshair = {
    id: 'crosshair',
    afterDatasetsDraw: function (chart) {
      var active = chart.tooltip && chart.tooltip.getActiveElements();
      if (!active || !active.length || chart.config.type !== 'line') return;
      var x = active[0].element.x, area = chart.chartArea, ctx = chart.ctx;
      ctx.save();
      ctx.strokeStyle = palette().muted;
      ctx.globalAlpha = 0.5;
      ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(x, area.top); ctx.lineTo(x, area.bottom); ctx.stroke();
      ctx.restore();
    },
  };

  function baseOptions(p, opts) {
    return Object.assign({
      responsive: true,
      maintainAspectRatio: false,
      animation: { duration: 250 },
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: {
          position: 'top', align: 'start',
          labels: { color: p.text, boxWidth: 10, boxHeight: 10, usePointStyle: true, pointStyle: 'rectRounded',
                    font: { size: 12 } },
        },
        tooltip: {
          backgroundColor: p.surface, titleColor: p.text, bodyColor: p.text, borderColor: p.grid, borderWidth: 1,
          padding: 10, boxPadding: 4, usePointStyle: true,
        },
      },
    }, opts || {});
  }

  function axes(p, yOpts) {
    return {
      x: { grid: { display: false }, border: { color: p.grid }, ticks: { color: p.muted, font: { size: 11 } } },
      y: Object.assign({
        beginAtZero: true, grid: { color: p.grid }, border: { display: false },
        ticks: { color: p.muted, font: { size: 11 }, precision: 0 },
      }, yOpts || {}),
    };
  }

  var charts = [];

  function monthly(canvasId, dataId) {
    var data = read(dataId), canvas = document.getElementById(canvasId);
    if (!data || !canvas) return;
    var p = palette();
    charts.push(new Chart(canvas, {
      type: 'line',
      data: {
        labels: data.labels,
        datasets: data.series.map(function (s, i) {
          return {
            label: s.label, data: s.data, borderColor: p.series[i], backgroundColor: p.series[i],
            borderWidth: 2, tension: 0, spanGaps: false, pointRadius: 4, pointHoverRadius: 6,
            pointBorderColor: p.surface, pointBorderWidth: 2, pointHitRadius: 14,
          };
        }),
      },
      options: baseOptions(p, {
        scales: axes(p),
        plugins: Object.assign(baseOptions(p).plugins, {
          tooltip: Object.assign(baseOptions(p).plugins.tooltip, {
            filter: function (item) { return item.raw !== null; },
          }),
        }),
      }),
      plugins: [crosshair],
    }));
  }

  function groups(canvasId, dataId) {
    var data = read(dataId), canvas = document.getElementById(canvasId);
    if (!data || !canvas) return;
    var p = palette();
    var single = data.series.length === 1;
    charts.push(new Chart(canvas, {
      type: 'bar',
      data: {
        labels: data.labels.map(function (l) { return l.replace(' ishlar', '').replace(/-(?=\S)/, '-\n').split('\n'); }),
        datasets: data.series.map(function (s, i) {
          return {
            label: s.label, data: s.data, backgroundColor: p.series[i], borderRadius: 4, borderSkipped: 'start',
            borderColor: p.surface, borderWidth: { top: 0, right: 2, bottom: 0, left: 2 },
            maxBarThickness: 40, categoryPercentage: 0.7, barPercentage: 0.9,
          };
        }),
      },
      options: baseOptions(p, {
        interaction: { mode: 'index', intersect: false },
        plugins: Object.assign(baseOptions(p).plugins, {
          legend: Object.assign(baseOptions(p).plugins.legend, { display: !single }),
          tooltip: Object.assign(baseOptions(p).plugins.tooltip, {
            callbacks: { label: function (c) { return ' ' + c.dataset.label + ': ' + (c.raw === null ? '—' : c.raw + '%'); } },
          }),
        }),
        scales: Object.assign(axes(p, { max: 100, ticks: { color: p.muted, font: { size: 11 }, stepSize: 25,
                                              callback: function (v) { return v + '%'; } } }), {
          x: { grid: { display: false }, border: { color: p.grid },
               ticks: { color: p.muted, font: { size: 11 }, maxRotation: 0, autoSkip: false } },
        }),
      }),
    }));
  }

  function renderAll() {
    charts.forEach(function (c) { c.destroy(); });
    charts = [];
    monthly('chartMonthly', 'chart-monthly-data');
    groups('chartGroups', 'chart-groups-data');
  }

  renderAll();
  document.addEventListener('kafedra:theme', renderAll);
})();
