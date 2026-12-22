const test = require('node:test');
const assert = require('node:assert/strict');

global.window = { FinanceApp: {} };
require('../../src/ui/static/scripts/pages/dashboard.js');
require('../../src/ui/static/scripts/pages/overview.js');

function createDom(elements = {}) {
  const map = new Map(Object.entries(elements));
  return { $: (selector) => map.get(selector) || null, map };
}

const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (char) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
})[char]);

const money = (value) => `${Number(value || 0).toLocaleString('en-US')} T`;
const quantity = (value, decimals = 4) => Number(value || 0).toLocaleString('en-US', { maximumFractionDigits: decimals });

const dashboardModule = window.FinanceApp.pages.dashboard;
const overviewModule = window.FinanceApp.pages.overview;

test('dashboard chart step chooses readable intervals and handles invalid input', () => {
  assert.equal(dashboardModule.chooseChartStep(0), 0.5);
  assert.equal(dashboardModule.chooseChartStep(Number.NaN), 0.5);
  assert.equal(dashboardModule.chooseChartStep(-1), 0.5);
  assert.equal(dashboardModule.chooseChartStep(2), 0.4);
  assert.equal(dashboardModule.chooseChartStep(10), 2);
});

test('dashboard controller renders metrics, price status and recent transactions', () => {
  const texts = new Map();
  const status = { innerHTML: '' };
  const chart = { innerHTML: '' };
  const recent = { innerHTML: '' };
  const { $ } = createDom({
    '#price-status': status,
    '#monthly-chart': chart,
    '#recent-transactions': recent,
    '#chart-usdt': { checked: false },
    '#chart-gold': { checked: false },
  });
  const calls = [];
  const controller = dashboardModule.createController({
    $, setText: (key, value) => texts.set(key, value), money,
    quantity, signedMoney: (value) => `${Number(value) > 0 ? '+' : ''}${money(value)}`,
    escapeHtml, renderTransactionTable: (...args) => calls.push(args),
  });

  controller.renderDashboard(
    { total_net_worth: 250, total_net_worth_usdt: 2.5, cash_flow: 15, income: 20, expenses: 5,
      monthly: [{ label: 'Jan', cash_flow: 15, usdt: 0, gold: 0 }], recent_transactions: [{ id: 1 }] },
    { total_usdt: 2, gold_grams: 1, gold_value: 100 },
    { usdt_irt: 50, gold_irt: 100, status: 'live' },
  );

  assert.equal(texts.get('#metric-net-worth'), '250 T');
  assert.equal(texts.get('#metric-cash-flow'), '+15 T');
  assert.match(status.innerHTML, /Live prices/);
  assert.equal(calls.length, 1);
  assert.equal(calls[0][0], '#recent-transactions');
  assert.equal(calls[0][2].compact, true);
  assert.match(chart.innerHTML, /Jan/);
});

test('dashboard chart escapes month labels and ignores non-finite amounts', () => {
  const chart = { innerHTML: '' };
  const { $ } = createDom({ '#monthly-chart': chart, '#chart-usdt': { checked: true }, '#chart-gold': { checked: true } });
  const controller = dashboardModule.createController({
    $, setText() {}, money, quantity, signedMoney: money, escapeHtml,
    renderTransactionTable() {},
  });
  controller.renderChart([
    { label: '<img src=x>', cash_flow: Number.POSITIVE_INFINITY, usdt: 10, gold: -5 },
  ]);
  assert.match(chart.innerHTML, /&lt;img src=x&gt;/);
  assert.doesNotMatch(chart.innerHTML, /<img/);
  assert.match(chart.innerHTML, /class="chart-bar usdt positive"/);
  assert.match(chart.innerHTML, /class="chart-bar gold negative"/);
  assert.doesNotMatch(chart.innerHTML, /Infinity/);
});

test('dashboard controller validates required dependencies and payloads', () => {
  assert.throws(() => dashboardModule.createController({}), /requires \$ to be a function/);
  const controller = dashboardModule.createController({
    $: () => null, setText() {}, money, quantity, signedMoney: money, escapeHtml,
    renderTransactionTable() {},
  });
  assert.throws(() => controller.renderDashboard(null, {}, {}), /required/);
});

test('overview controller escapes dynamic values and renders an empty monthly state', () => {
  const texts = new Map();
  const holdings = { innerHTML: '' };
  const breakdown = { innerHTML: '' };
  const monthly = { innerHTML: '' };
  const { $ } = createDom({
    '#overview-holdings': holdings,
    '#overview-breakdown': breakdown,
    '#monthly-overview-table': monthly,
  });
  const controller = overviewModule.createController({ $, setText: (key, value) => texts.set(key, value), money, quantity, escapeHtml });
  controller.renderOverview(
    { total_net_worth: 10, total_net_worth_usdt: 2, usd_cash: 1, starting_usdt: 2,
      tracked_usdt: 3, total_usdt: 4, gold_grams: 0, starting_balance: 5,
      usd_and_starting_usdt_value: 1, tracked_usdt_value: 2, gold_value: 0,
      cash_flow: 2, monthly_table: [{ month: '<Jan>', irt: 10, usdt: 2 }] },
    { average_monthly_cash_flow: 4 },
    { usdt_irt: 5, gold_irt: 6 },
  );
  assert.equal(texts.get('#overview-total-irt'), '10 T');
  assert.match(monthly.innerHTML, /&lt;Jan&gt;/);
  assert.doesNotMatch(monthly.innerHTML, /<Jan>/);
  assert.match(holdings.innerHTML, /USD cash held/);
  assert.match(breakdown.innerHTML, /breakdown-total/);
});

test('overview controller handles absent optional containers and validates payloads', () => {
  const controller = overviewModule.createController({ $: () => null, setText() {}, money, quantity, escapeHtml });
  assert.throws(() => controller.renderOverview(null, {}, {}), /required/);
  assert.doesNotThrow(() => controller.renderOverview(
    { total_net_worth: 0, total_net_worth_usdt: 0, usd_cash: 0, starting_usdt: 0,
      tracked_usdt: 0, total_usdt: 0, gold_grams: 0, starting_balance: 0,
      usd_and_starting_usdt_value: 0, tracked_usdt_value: 0, gold_value: 0,
      cash_flow: 0, monthly_table: [] },
    { average_monthly_cash_flow: 0 }, { usdt_irt: 0, gold_irt: 0 },
  ));
});
