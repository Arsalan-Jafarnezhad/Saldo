/* Transactions page controller: filtering and table rendering only. */
(() => {
  'use strict';

  const namespace = (window.FinanceApp = window.FinanceApp || {});
  namespace.pages = namespace.pages || {};

  function filterTransactions(rows, filters = {}) {
    if (!Array.isArray(rows)) return [];

    const query = String(filters.query ?? '').trim().toLowerCase();
    const type = String(filters.type ?? 'all');
    const asset = String(filters.asset ?? 'all');

    return rows.filter((row) => {
      const searchableText = [row.reason, row.person, row.date, row.asset_type]
        .map((value) => String(value ?? ''))
        .join(' ')
        .toLowerCase();
      const matchesQuery = !query || searchableText.includes(query);
      const matchesType = type === 'all' || String(row.type ?? '') === type;
      const hasAsset = Boolean(row.asset_type);
      const matchesAsset = asset === 'all' || (asset === 'assets' ? hasAsset : !hasAsset);
      return matchesQuery && matchesType && matchesAsset;
    });
  }

  function createController({
    $, getState, money, quantity, escapeHtml, contactTypeBadge,
  } = {}) {
    const dependencies = { $, getState, money, quantity, escapeHtml, contactTypeBadge };
    for (const [name, value] of Object.entries(dependencies)) {
      if (typeof value !== 'function') {
        throw new TypeError(`Transactions controller requires ${name} to be a function.`);
      }
    }

    function transactionRows(rows, compact = false) {
      if (!rows.length) return '<div class="table-empty">No transactions to display.</div>';

      return `<table class="table data-table"><thead><tr><th>Date</th><th>Type</th><th>Description</th><th>Counterparty</th><th class="numeric">Amount</th>${compact ? '' : '<th>Asset</th><th class="numeric">Actions</th>'}</tr></thead><tbody>${rows.map((row) => {
        const type = row.is_income ? 'income' : 'expense';
        const asset = row.asset_type ? `${row.asset_type} · ${quantity(row.asset_quantity)}` : '—';
        const person = row.person
          ? `<div class="person-cell"><span>${escapeHtml(row.person)}</span>${contactTypeBadge(row.contact_type || 1)}</div>`
          : '—';
        const actions = compact ? '' : `<td class="numeric action-cell"><button class="table-action" type="button" data-action="view-payment" data-id="${escapeHtml(row.id)}" title="View payment details" aria-label="View payment details"><span class="material-symbols-rounded">visibility</span></button><button class="table-action" type="button" data-action="edit-transaction" data-id="${escapeHtml(row.id)}" title="Edit"><span class="material-symbols-rounded">edit</span></button><button class="table-action danger-action" type="button" data-action="delete-transaction" data-id="${escapeHtml(row.id)}" title="Delete"><span class="material-symbols-rounded">delete</span></button></td>`;
        return `<tr><td class="date-cell">${escapeHtml(row.date)}</td><td><span class="type-pill ${type}">${type === 'income' ? 'Income' : 'Expense'}</span></td><td><strong class="description-cell">${escapeHtml(row.reason || (row.asset_type ? `${row.asset_type} transfer` : '—'))}</strong></td><td>${person}</td><td class="numeric amount-cell ${type}">${row.is_income ? '+' : '−'}${escapeHtml(money(row.amount))}</td>${compact ? '' : `<td>${escapeHtml(asset)}</td>${actions}`}</tr>`;
      }).join('')}</tbody></table>`;
    }

    function renderTransactionTable(selector, rows, options = {}) {
      const node = $(selector);
      if (!node) return;
      node.innerHTML = transactionRows(rows, Boolean(options.compact));
    }

    function getFilteredTransactions() {
      const state = getState();
      if (!state?.data) return [];
      return filterTransactions(state.data.transactions, {
        query: $('#transaction-search')?.value || '',
        type: $('#transaction-type-filter')?.value || 'all',
        asset: $('#transaction-asset-filter')?.value || 'all',
      });
    }

    function renderTransactions() {
      const state = getState();
      if (!state?.data) return;
      const rows = getFilteredTransactions();
      renderTransactionTable('#transactions-table', rows);
      $('#transactions-empty')?.classList.toggle('hidden', rows.length > 0);
    }

    return Object.freeze({
      filterRows: filterTransactions,
      getFilteredTransactions,
      renderTransactionTable,
      renderTransactions,
    });
  }

  namespace.pages.transactions = Object.freeze({ createController, filterRows: filterTransactions });
})();
