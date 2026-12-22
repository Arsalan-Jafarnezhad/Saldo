/* Dashboard page controller: metric presentation and monthly chart rendering. */
(() => {
  'use strict';

  const namespace = (window.FinanceApp = window.FinanceApp || {});
  namespace.pages = namespace.pages || {};

  function chooseChartStep(maximumMillions) {
    if (!Number.isFinite(maximumMillions) || maximumMillions <= 0) return 0.5;
    const rawStep = maximumMillions / 5;
    const magnitude = 10 ** Math.floor(Math.log10(rawStep));
    const normalized = rawStep / magnitude;
    const preferred = [1, 1.5, 2, 2.5, 3, 4, 5, 10];
    const multiplier = preferred.find((candidate) => candidate >= normalized) || 10;
    return multiplier * magnitude;
  }

  function formatAxisValue(value) {
    const precision = value >= 0.1 ? 2 : value >= 0.01 ? 3 : 5;
    return Number(value.toFixed(precision)).toLocaleString('en-US', {
      maximumFractionDigits: precision,
    });
  }

  function createController({
    $, setText, money, quantity, signedMoney, escapeHtml, renderTransactionTable,
  } = {}) {
    const dependencies = { $, setText, money, quantity, signedMoney, escapeHtml, renderTransactionTable };
    for (const [name, value] of Object.entries(dependencies)) {
      if (typeof value !== 'function') {
        throw new TypeError(`Dashboard controller requires ${name} to be a function.`);
      }
    }

    function renderChart(monthly) {
      const chart = $('#monthly-chart');
      if (!chart) return;
      const rows = Array.isArray(monthly) ? monthly : [];
      const includeUsdt = $('#chart-usdt')?.checked ?? false;
      const includeGold = $('#chart-gold')?.checked ?? false;
      const series = [{ key: 'cash_flow', label: 'Cash flow', className: 'cash' }];
      if (includeUsdt) series.push({ key: 'usdt', label: 'USDT', className: 'usdt' });
      if (includeGold) series.push({ key: 'gold', label: 'Gold', className: 'gold' });

      const values = rows.flatMap((month) => series.map((item) => {
        const value = Number(month?.[item.key] ?? 0);
        return Number.isFinite(value) ? value : 0;
      }));
      const highestMillions = Math.max(0, ...values.map((value) => Math.abs(value) / 1_000_000));
      const stepMillions = chooseChartStep(highestMillions);
      const axisMaximum = stepMillions * 5 * 1_000_000;
      const tickValues = [5, 4, 3, 2, 1].map((row) => row * stepMillions);

      const yAxis = `
        <div class="chart-y-axis" aria-hidden="true">
          <div class="chart-y-ticks">
            ${tickValues.map((value, index) => `
              <span class="chart-y-tick" style="--tick-index:${index}">${formatAxisValue(value)}</span>
            `).join('')}
          </div>
          <span class="chart-axis-unit">Million Toman</span>
        </div>
      `;

      const gridLines = [0, 20, 40, 60, 80].map((position) => (
        `<span class="chart-grid-line" style="top:${position}%"></span>`
      )).join('');

      const columns = rows.map((month) => {
        const bars = series.map((item) => {
          const parsed = Number(month?.[item.key] ?? 0);
          const value = Number.isFinite(parsed) ? parsed : 0;
          const height = value === 0
            ? 0
            : Math.min(100, Math.max(1.5, Math.abs(value) / axisMaximum * 100));
          const signClass = value < 0 ? 'negative' : 'positive';
          return `
            <div class="bar-column">
              <div class="chart-bar ${item.className} ${signClass}"
                   style="height:${height}%"
                   title="${escapeHtml(item.label)}: ${escapeHtml(money(value))}"></div>
            </div>
          `;
        }).join('');
        return `<div class="month-column"><div class="bar-group">${bars}</div></div>`;
      }).join('');

      const monthLabels = rows.map((month) => (
        `<span class="chart-month-label">${escapeHtml(month?.label ?? '')}</span>`
      )).join('');

      chart.innerHTML = `
        ${yAxis}
        <div class="chart-plot-area">
          <div class="chart-plot">
            <div class="chart-grid-lines" aria-hidden="true">${gridLines}</div>
            <div class="chart-columns">${columns}</div>
          </div>
          <div class="chart-month-labels">${monthLabels}</div>
        </div>
      `;
    }

    function renderDashboard(dashboard, overview, prices) {
      if (!dashboard || !overview || !prices) {
        throw new TypeError('Dashboard data, overview data and prices are required.');
      }
      setText('#metric-net-worth', money(dashboard.total_net_worth));
      setText('#metric-net-worth-usdt', `${quantity(dashboard.total_net_worth_usdt, 2)} USDT equivalent`);
      setText('#metric-cash-flow', signedMoney(dashboard.cash_flow));
      setText('#metric-income', money(dashboard.income));
      setText('#metric-expenses', money(dashboard.expenses));
      setText('#holding-usdt', `${quantity(overview.total_usdt)} USDT`);
      setText('#holding-usdt-value', money(overview.total_usdt * prices.usdt_irt));
      setText('#holding-gold', `${quantity(overview.gold_grams)} g`);
      setText('#holding-gold-value', money(overview.gold_value));
      setText('#holding-usdt-price', `${money(prices.usdt_irt)} / USDT`);
      setText('#holding-gold-price', `${money(prices.gold_irt)} / g`);

      const statusLabels = {
        live: 'Live prices',
        cached: 'Cached prices',
        fallback: 'Fallback prices',
      };
      const status = String(prices.status || 'fallback');
      const statusLabel = statusLabels[status] || statusLabels.fallback;
      const statusNode = $('#price-status');
      if (statusNode) {
        statusNode.innerHTML = `<span class="status-dot ${status === 'live' ? 'status-live' : 'status-warning'}"></span><span>${statusLabel}</span>`;
      }
      renderChart(dashboard.monthly);
      renderTransactionTable('#recent-transactions', dashboard.recent_transactions, { compact: true });
    }

    return Object.freeze({ renderDashboard, renderChart });
  }

  namespace.pages.dashboard = Object.freeze({
    createController,
    chooseChartStep,
    formatAxisValue,
  });
})();
