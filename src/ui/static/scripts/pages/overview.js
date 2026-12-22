/* Overview page controller: portfolio and monthly summary presentation. */
(() => {
  'use strict';

  const namespace = (window.FinanceApp = window.FinanceApp || {});
  namespace.pages = namespace.pages || {};

  function createController({ $, setText, money, quantity, escapeHtml } = {}) {
    const dependencies = { $, setText, money, quantity, escapeHtml };
    for (const [name, value] of Object.entries(dependencies)) {
      if (typeof value !== 'function') {
        throw new TypeError(`Overview controller requires ${name} to be a function.`);
      }
    }

    function renderOverview(overview, dashboard, prices) {
      if (!overview || !dashboard || !prices) {
        throw new TypeError('Overview data, dashboard data and prices are required.');
      }
      setText('#overview-total-irt', money(overview.total_net_worth));
      setText('#overview-total-usdt', `${quantity(overview.total_net_worth_usdt, 2)} USDT`);
      setText('#overview-average', money(dashboard.average_monthly_cash_flow));

      const holdings = [
        ['USD cash held', `${quantity(overview.usd_cash)} USD`],
        ['Starting USDT', `${quantity(overview.starting_usdt)} USDT`],
        ['Tracked USDT', `${quantity(overview.tracked_usdt)} USDT`],
        ['Total USDT (USD counted 1:1)', `${quantity(overview.total_usdt)} USDT`],
        ['Gold held', `${quantity(overview.gold_grams)} g`],
        ['1 USDT price', money(prices.usdt_irt)],
        ['18K gold / gram', money(prices.gold_irt)],
      ];
      const holdingsNode = $('#overview-holdings');
      if (holdingsNode) {
        holdingsNode.innerHTML = holdings.map(([label, value]) => (
          `<div class="breakdown-row"><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong></div>`
        )).join('');
      }

      const breakdown = [
        ['Starting balance', overview.starting_balance],
        ['USD & starting USDT value', overview.usd_and_starting_usdt_value],
        ['Tracked USDT holdings value', overview.tracked_usdt_value],
        ['Gold holdings value', overview.gold_value],
        ['Cash flow this year', overview.cash_flow],
        ['Total net worth', overview.total_net_worth],
      ];
      const breakdownNode = $('#overview-breakdown');
      if (breakdownNode) {
        breakdownNode.innerHTML = breakdown.map(([label, value], index) => (
          `<div class="breakdown-row ${index === breakdown.length - 1 ? 'breakdown-total' : ''}"><span>${index === breakdown.length - 1 ? '= ' : ''}${escapeHtml(label)}</span><strong>${escapeHtml(money(value))}</strong></div>`
        )).join('');
      }

      const tableRows = Array.isArray(overview.monthly_table) ? overview.monthly_table : [];
      const tableNode = $('#monthly-overview-table');
      if (tableNode) {
        tableNode.innerHTML = tableRows.length
          ? `<table class="table data-table"><thead><tr><th>Month</th><th class="numeric">Cash flow (T)</th><th class="numeric">Cash flow (USDT)</th></tr></thead><tbody>${tableRows.map((row) => `<tr><td>${escapeHtml(row.month)}</td><td class="numeric">${escapeHtml(money(row.irt))}</td><td class="numeric">${escapeHtml(quantity(row.usdt, 2))} USDT</td></tr>`).join('')}</tbody></table>`
          : '<div class="table-empty">No monthly cash-flow data for this year.</div>';
      }
    }

    return Object.freeze({ renderOverview });
  }

  namespace.pages.overview = Object.freeze({ createController });
})();
