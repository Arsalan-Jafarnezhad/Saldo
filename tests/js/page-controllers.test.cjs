const test = require('node:test');
const assert = require('node:assert/strict');

global.window = { FinanceApp: {} };

require('../../src/ui/static/scripts/pages/transactions.js');
require('../../src/ui/static/scripts/pages/contacts.js');

const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (char) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
})[char]);

function createDom(elements = {}) {
  const map = new Map(Object.entries(elements));
  return {
    $: (selector) => map.get(selector) || null,
    map,
  };
}

test('transaction filter combines text, transaction type and asset filters', () => {
  const rows = [
    { id: 1, type: 'income', reason: 'Salary', person: 'Acme', date: '2026-01-01', asset_type: null },
    { id: 2, type: 'expense', reason: 'Gold purchase', person: '', date: '2026-02-02', asset_type: 'GOLD' },
    { id: 3, type: 'expense', reason: 'Groceries', person: 'Market', date: '2026-03-03', asset_type: null },
  ];

  const filter = window.FinanceApp.pages.transactions.filterRows;
  assert.deepEqual(filter(rows, { query: 'ACME', type: 'income', asset: 'cash' }).map((row) => row.id), [1]);
  assert.deepEqual(filter(rows, { query: 'gold', type: 'all', asset: 'assets' }).map((row) => row.id), [2]);
  assert.deepEqual(filter(rows, { query: '', type: 'expense', asset: 'cash' }).map((row) => row.id), [3]);
  assert.deepEqual(filter(null), []);
});

test('transactions controller renders escaped rows and updates the empty-state visibility', () => {
  const table = { innerHTML: '' };
  const empty = { classList: { value: null, toggle(name, hidden) { this.value = { name, hidden }; } } };
  const search = { value: 'script' };
  const type = { value: 'all' };
  const asset = { value: 'all' };
  const { $, map } = createDom({
    '#transactions-table': table,
    '#transactions-empty': empty,
    '#transaction-search': search,
    '#transaction-type-filter': type,
    '#transaction-asset-filter': asset,
  });
  const state = {
    data: {
      transactions: [{
        id: 7, type: 'expense', is_income: false, date: '2026-01-02',
        reason: '<script>alert(1)</script>', person: '<img src=x>', amount: 25,
        asset_type: 'USDT', asset_quantity: 2, contact_type: 1,
      }],
    },
  };
  const controller = window.FinanceApp.pages.transactions.createController({
    $, getState: () => state, money: (value) => `${value} T`, quantity: String,
    escapeHtml, contactTypeBadge: () => '<span>Regular</span>',
  });

  controller.renderTransactions();
  assert.match(table.innerHTML, /&lt;script&gt;alert\(1\)&lt;\/script&gt;/);
  assert.match(table.innerHTML, /&lt;img src=x&gt;/);
  assert.doesNotMatch(table.innerHTML, /<script>|<img/);
  assert.deepEqual(empty.classList.value, { name: 'hidden', hidden: true });

  search.value = 'does-not-exist';
  controller.renderTransactions();
  assert.match(table.innerHTML, /No transactions to display/);
  assert.deepEqual(empty.classList.value, { name: 'hidden', hidden: false });
  assert.equal(map.get('#transactions-table'), table);
});

test('contacts filter is case-insensitive and supports category selection', () => {
  const users = [
    { id: 1, name: 'Alice', contact_type: 1 },
    { id: 2, name: 'ACME Ltd', contact_type: 2 },
    { id: 3, name: 'Bob', contact_type: 3 },
  ];
  const filter = window.FinanceApp.pages.contacts.filterRows;

  assert.deepEqual(filter(users, { query: 'acme', type: '2' }).map((user) => user.id), [2]);
  assert.deepEqual(filter(users, { query: '', type: '3' }).map((user) => user.id), [3]);
  assert.deepEqual(filter(undefined), []);
});

test('contacts controller escapes names and keeps the selected contact when rebuilding options', () => {
  const table = { innerHTML: '' };
  const selected = { value: '2', innerHTML: '' };
  const search = { value: '' };
  const type = { value: 'all' };
  const labels = new Map();
  const { $ } = createDom({
    '#users-table': table,
    '#transaction-user': selected,
    '#contact-search': search,
    '#contact-type-filter': type,
  });
  const groups = [
    { id: 1, label: 'Regular people' },
    { id: 2, label: 'Organizations & businesses' },
  ];
  const controller = window.FinanceApp.pages.contacts.createController({
    $, setText: (selector, value) => labels.set(selector, value), groups,
    contactTypeBadge: () => '<span>Type</span>', escapeHtml,
  });
  const users = [
    { id: 1, name: '<Alice>', contact_type: 1 },
    { id: 2, name: 'Acme & Co', contact_type: 2 },
  ];

  controller.renderUsers(users);
  assert.match(table.innerHTML, /&lt;Alice&gt;/);
  assert.match(table.innerHTML, /Acme &amp; Co/);
  assert.doesNotMatch(table.innerHTML, /<Alice>/);
  assert.equal(labels.get('#user-count-label'), '2 of 2 contacts');

  controller.renderUserSelect(users);
  assert.equal(selected.value, '2');
  assert.match(selected.innerHTML, /Acme &amp; Co/);

  search.value = 'missing';
  controller.renderUsers(users);
  assert.match(table.innerHTML, /No matching contacts/);
  assert.equal(labels.get('#user-count-label'), '0 of 2 contacts');
});
