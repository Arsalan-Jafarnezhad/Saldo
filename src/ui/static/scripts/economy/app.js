/* Finance application UI controller. Business rules and persistence stay in Python. */
(() => {
  'use strict';

  const stateStore = window.FinanceApp.state.createStore({
    data: null,
    page: 'dashboard',
    year: new Date().getFullYear().toString(),
    confirmAction: null,
    selectNewUserInTransaction: false,
    paymentDetailId: null,
    contactTypeColors: {},
    pendingRestore: null,
    acceptedRestorePassword: false,
  });
  const state = stateStore.state;
  stateStore.subscribe(({ key, value }) => {
    if (key === 'page' && document.body) {
      document.body.dataset.currentPage = String(value);
    }
  });

  const dialogs = window.FinanceApp.components.dialog;
  const forms = window.FinanceApp.components.form;

  const CONTACT_TYPE_GROUPS = [
    { id: 1, label: 'Regular people' },
    { id: 2, label: 'Organizations & businesses' },
    { id: 3, label: 'One-time people' },
  ];

  const DEFAULT_CONTACT_TYPE_COLORS = {
    1: '#60a5fa',
    2: '#c084fc',
    3: '#fbbf24',
  };
  // Stable legacy storage key: changing the display brand must preserve saved UI preferences.
  const CONTACT_TYPE_COLOR_STORAGE_KEY = 'axiomlite-economy.contact-type-colors.v1';

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

  // A few optional labels may be absent in customized layouts. Keep state
  // updates and successful saves from failing because a display-only node is
  // missing from the current HTML template.
  function setText(selector, value) {
    const node = $(selector);
    if (!node) {
      console.warn(`Application UI: optional text target not found: ${selector}`);
      return null;
    }
    node.textContent = String(value ?? '');
    return node;
  }

  const money = (value, decimals = 0) => `${Number(value || 0).toLocaleString('en-US', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })} T`;
  const quantity = (value, decimals = 4) => Number(value || 0).toLocaleString('en-US', {
    maximumFractionDigits: decimals,
  });
  const signedMoney = (value) => `${Number(value || 0) > 0 ? '+' : ''}${money(value)}`;
  const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (char) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  })[char]);

  function normalizeContactColor(value, fallback) {
    return typeof value === 'string' && /^#[0-9a-fA-F]{6}$/.test(value)
      ? value.toLowerCase()
      : fallback;
  }

  function loadContactTypeColors() {
    let saved = {};
    try {
      saved = JSON.parse(window.localStorage.getItem(CONTACT_TYPE_COLOR_STORAGE_KEY) || '{}');
    } catch (error) {
      console.warn('Application UI: contact color preferences could not be read.', error);
    }
    state.contactTypeColors = Object.fromEntries(CONTACT_TYPE_GROUPS.map((group) => [
      group.id,
      normalizeContactColor(saved?.[group.id], DEFAULT_CONTACT_TYPE_COLORS[group.id]),
    ]));
    renderContactColorSettings();
  }

  function saveContactTypeColors() {
    try {
      window.localStorage.setItem(CONTACT_TYPE_COLOR_STORAGE_KEY, JSON.stringify(state.contactTypeColors));
    } catch (error) {
      console.warn('Application UI: contact color preferences could not be saved.', error);
      toast('Colors changed for this session, but could not be saved on this device.', 'warning');
    }
  }

  function renderContactColorSettings() {
    CONTACT_TYPE_GROUPS.forEach((group) => {
      const input = $(`#contact-color-${group.id}`);
      if (input) input.value = state.contactTypeColors[group.id] || DEFAULT_CONTACT_TYPE_COLORS[group.id];
    });
  }

  function contactTypeBadge(type) {
    const normalizedType = Number(type || 1);
    const group = CONTACT_TYPE_GROUPS.find((item) => item.id === normalizedType) || CONTACT_TYPE_GROUPS[0];
    const color = normalizeContactColor(state.contactTypeColors[group.id], DEFAULT_CONTACT_TYPE_COLORS[group.id]);
    return `<span class="contact-type-badge" style="color:${color};background:${color}20;border:1px solid ${color}66">${escapeHtml(group.label)}</span>`;
  }

  // Page-specific controllers own their filtering and rendering. The application
  // controller retains orchestration and cross-page workflows only.
  const transactionsPage = window.FinanceApp.pages.transactions.createController({
    $, getState: () => state, money, quantity, escapeHtml, contactTypeBadge,
  });
  const contactsPage = window.FinanceApp.pages.contacts.createController({
    $, setText, groups: CONTACT_TYPE_GROUPS, contactTypeBadge, escapeHtml,
  });
  const renderTransactionTable = transactionsPage.renderTransactionTable;
  const renderTransactions = transactionsPage.renderTransactions;
  const renderUsers = contactsPage.renderUsers;
  const renderUserSelect = contactsPage.renderUserSelect;

  const dashboardPage = window.FinanceApp.pages.dashboard.createController({
    $, setText, money, quantity, signedMoney, escapeHtml, renderTransactionTable,
  });
  const overviewPage = window.FinanceApp.pages.overview.createController({
    $, setText, money, quantity, escapeHtml,
  });

  function updateContactTypeColor(type, value) {
    const group = CONTACT_TYPE_GROUPS.find((item) => item.id === Number(type));
    if (!group) return;
    state.contactTypeColors = {
      ...state.contactTypeColors,
      [group.id]: normalizeContactColor(value, DEFAULT_CONTACT_TYPE_COLORS[group.id]),
    };
    saveContactTypeColors();
    renderContactColorSettings();
    if (state.data) renderUsers(state.data.users);
    if (state.data && state.page === 'payment-detail') renderPaymentDetails();
  }

  function resetContactTypeColors() {
    state.contactTypeColors = { ...DEFAULT_CONTACT_TYPE_COLORS };
    saveContactTypeColors();
    renderContactColorSettings();
    if (state.data) renderUsers(state.data.users);
    if (state.data && state.page === 'payment-detail') renderPaymentDetails();
    toast('Contact type colors reset.');
  }

  const callApi = (...args) => window.FinanceApp.api.call(...args);

  function toast(message, type = 'success') {
    const component = window.FinanceApp?.components?.toast;
    if (component?.show) {
      component.show(message, type);
      return;
    }

    // Defensive fallback keeps notifications available if a component script
    // is accidentally omitted from a customized HTML shell.
    const region = $('#toast-region');
    if (!region) return;
    const node = document.createElement('div');
    node.className = `toast-message toast-${type}`;
    node.textContent = String(message ?? '');
    region.append(node);
    window.setTimeout(() => node.remove(), 3600);
  }

  function showResult(target, message, type = 'success') {
    const node = $(target);
    if (!node) return;
    node.className = `operation-result operation-${type}`;
    node.textContent = message;
  }

  function setBusy(button, busy, busyText = 'Working...') {
    return forms.setBusy(button, busy, busyText);
  }

  function setPage(page) {
    const target = $(`#page-${page}`);
    if (!target) return;
    const previousPage = state.page;
    state.page = page;
    $$('.page-section').forEach((section) => section.classList.toggle('active', section === target));
    const navPage = page === 'payment-detail' ? 'transactions' : page;
    $$('.nav-item').forEach((button) => button.classList.toggle('active', button.dataset.page === navPage));
    const current = $(`.nav-item[data-page="${page}"] span:not(.material-symbols-rounded):not(.nav-count)`);
    setText('#page-name', current?.textContent || ({ 'add-transaction': 'Add transaction', 'payment-detail': 'Payment details', overview: 'Financial overview', data: 'Import & export' }[page] || page));
    closeSidebar();
    if (page === 'add-transaction' && previousPage !== 'add-transaction') resetTransactionForm();
  }

  function openSidebar() {
    $('#sidebar').classList.add('sidebar-open');
    $('#sidebar-backdrop').classList.add('visible');
  }

  function closeSidebar() {
    $('#sidebar').classList.remove('sidebar-open');
    $('#sidebar-backdrop').classList.remove('visible');
  }

  function populateYears(availableYears = []) {
    const select = $('#year-select');
    const years = [...new Set((availableYears || []).map(String))]
      .filter((year) => /^\d{4}$/.test(year));

    // A missing/empty database has no transaction years. In that case, expose
    // only the current year instead of offering arbitrary future/past years.
    if (!years.length) years.push(String(new Date().getFullYear()));

    const selectedYear = years.includes(String(state.year)) ? String(state.year) : years[0];
    select.innerHTML = years.map((year) => `<option value="${year}">${year}</option>`).join('');
    select.value = selectedYear;
    select.disabled = years.length < 2;
    state.year = selectedYear;
  }

  async function loadState({ quiet = false } = {}) {
    try {
      const response = await callApi('get_state', state.year);
      state.data = response.data;
      state.year = state.data.app.year;
      renderAll();
      if (!quiet) toast('Workspace refreshed.');
    } catch (error) {
      if (!quiet) toast(error.message, 'error');
      else console.error(error);
    }
  }

  function renderAll() {
    if (!state.data) return;
    const { app, dashboard, overview, prices, transactions, users } = state.data;
    const productName = String(app.name || 'Personal Finance').trim() || 'Personal Finance';
    document.title = productName;
    $$('[data-product-name]').forEach((node) => { node.textContent = productName; });
    setText('#app-version', `v${app.version}`);
    setText('#footer-version', `v${app.version}`);
    setText('#transaction-count', transactions.length.toLocaleString('en-US'));
    state.year = String(app.year);
    populateYears(app.available_years || [app.year]);
    dashboardPage.renderDashboard(dashboard, overview, prices);
    renderTransactions(transactions);
    renderUsers(users);
    overviewPage.renderOverview(overview, dashboard, prices);
    renderUserSelect(users);
    renderContactColorSettings();
    if (state.page === 'payment-detail') renderPaymentDetails();
  }

  function renderPaymentDetails() {
    const node = $('#payment-detail-content');
    const actions = $('#payment-detail-actions');
    if (!node || !actions || !state.data) return;
    const transaction = state.data.transactions.find((row) => row.id === Number(state.paymentDetailId));
    if (!transaction) {
      node.innerHTML = '<div class="table-empty">This transaction could not be found. It may have been deleted.</div>';
      actions.innerHTML = '<button class="btn btn-ghost" type="button" data-page="transactions">Back to transactions</button>';
      return;
    }

    const isIncome = Boolean(transaction.is_income ?? transaction.type === 'income');
    const type = isIncome ? 'income' : 'expense';
    const direction = isIncome ? 'Income' : 'Expense';
    const reference = `PAY-${String(transaction.id).padStart(6, '0')}`;
    const counterparty = transaction.person || 'No counterparty linked';
    const asset = transaction.asset_type
      ? `${transaction.asset_type} · ${quantity(transaction.asset_quantity)}`
      : 'Regular transaction';
    const description = transaction.reason || (transaction.asset_type ? `${transaction.asset_type} transfer` : 'No description provided');

    setText('#payment-detail-subtitle', `Transaction recorded on ${transaction.date || 'an unknown date'}.`);
    node.innerHTML = `
      <div class="payment-detail-head">
        <div>
          <span class="type-pill ${type}">${direction}</span>
          <strong class="payment-detail-amount ${type}">${isIncome ? '+' : '−'}${escapeHtml(money(transaction.amount))}</strong>
          <span>Toman</span>
        </div>
        <div class="payment-reference"><span>Local reference</span><br><strong>${reference}</strong></div>
      </div>
      <div class="payment-detail-grid">
        <div class="payment-detail-field"><span>Date</span><strong>${escapeHtml(transaction.date || '—')}</strong></div>
        <div class="payment-detail-field"><span>Direction</span><strong>${direction}</strong></div>
        <div class="payment-detail-field"><span>Counterparty</span><strong>${escapeHtml(counterparty)}</strong>${transaction.person ? contactTypeBadge(transaction.contact_type || 1) : ''}</div>
        <div class="payment-detail-field"><span>Record type</span><strong>${escapeHtml(asset)}</strong></div>
      </div>
      <div class="payment-detail-description"><span>Description</span><strong>${escapeHtml(description)}</strong></div>
      <p class="payment-detail-note">This reference is generated from the local transaction ID. It is not a bank or payment-provider reference.</p>
    `;
    actions.innerHTML = `
      <button class="btn btn-ghost" type="button" data-page="transactions"><span class="material-symbols-rounded">arrow_back</span>Back</button>
      <button class="btn btn-outline" type="button" data-action="print-payment" data-id="${transaction.id}"><span class="material-symbols-rounded">print</span>Print details</button>
      <button class="btn btn-outline" type="button" data-action="edit-transaction" data-id="${transaction.id}"><span class="material-symbols-rounded">edit</span>Edit transaction</button>
      <button class="btn btn-error" type="button" data-action="delete-transaction" data-id="${transaction.id}"><span class="material-symbols-rounded">delete</span>Delete</button>
    `;
  }

  function showPaymentDetails(id) {
    const transaction = state.data?.transactions.find((row) => row.id === Number(id));
    if (!transaction) return toast('Transaction not found.', 'error');
    state.paymentDetailId = transaction.id;
    renderPaymentDetails();
    setPage('payment-detail');
  }

  function updateCounterpartyLabel() {
    const type = $('input[name="transaction-type"]:checked')?.value;
    setText('#transaction-user-label', type === 'income' ? 'Received from' : 'Paid to');
  }

  function resetTransactionForm() {
    $('#transaction-form').reset();
    $('#transaction-id').value = '';
    setText('#transaction-form-title', 'Add transaction');
    setText('#transaction-submit-label', 'Save transaction');
    $('#cancel-edit-button').classList.add('hidden');
    $('#transaction-date').value = new Date().toLocaleDateString('en-CA');
    $('#transaction-asset').value = '';
    $('#transaction-quantity').value = '';
    $('#transaction-quantity').disabled = true;
    $('input[name="transaction-type"][value="income"]').checked = true;
    updateCounterpartyLabel();
  }

  function transactionPayload() {
    const type = $('input[name="transaction-type"]:checked').value;
    const assetType = $('#transaction-asset').value;
    return {
      amount: $('#transaction-amount').value,
      type,
      date: $('#transaction-date').value,
      user_id: $('#transaction-user').value || null,
      reason: $('#transaction-reason').value,
      asset_type: assetType,
      asset_quantity: assetType ? $('#transaction-quantity').value : null,
    };
  }

  function editTransaction(id) {
    const transaction = state.data.transactions.find((row) => row.id === Number(id));
    if (!transaction) return toast('Transaction not found.', 'error');
    setPage('add-transaction');
    $('#transaction-id').value = transaction.id;
    setText('#transaction-form-title', 'Edit transaction');
    setText('#transaction-submit-label', 'Save changes');
    $('#cancel-edit-button').classList.remove('hidden');
    $('#transaction-amount').value = transaction.amount;
    $('#transaction-date').value = transaction.date;
    $('#transaction-user').value = String(state.data.users.find((user) => user.name === transaction.person)?.id || '');
    $('#transaction-reason').value = transaction.reason;
    $(`input[name="transaction-type"][value="${transaction.type}"]`).checked = true;
    $('#transaction-asset').value = transaction.asset_type;
    $('#transaction-quantity').disabled = !transaction.asset_type;
    $('#transaction-quantity').value = transaction.asset_quantity ?? '';
    updateCounterpartyLabel();
  }

  function openUserDialog(user = null, selectForTransaction = false) {
    $('#user-form').reset();
    $('#user-id').value = user?.id ?? '';
    $('#user-name').value = user?.name ?? '';
    $('#user-contact-type').value = String(user?.contact_type ?? 1);
    state.selectNewUserInTransaction = Boolean(selectForTransaction && !user);
    setText('#user-dialog-title', user ? 'Edit contact' : 'Add contact');
    setText('#user-dialog-description', user ? 'Update this saved contact.' : 'Save a reusable sender or recipient.');
    dialogs.open('#user-dialog', { focusSelector: '#user-name' });
  }

  function requestConfirmation(title, message, actionLabel, callback) {
    setText('#confirm-title', title);
    setText('#confirm-message', message);
    setText('#confirm-action', actionLabel);
    state.confirmAction = callback;
    dialogs.open('#confirm-dialog');
  }

  async function handleTableAction(button) {
    const id = Number(button.dataset.id);
    const action = button.dataset.action;
    if (action === 'view-payment') return showPaymentDetails(id);
    if (action === 'print-payment') {
      if (state.paymentDetailId !== id) showPaymentDetails(id);
      window.print();
      return;
    }
    if (action === 'edit-transaction') return editTransaction(id);
    if (action === 'delete-transaction') {
      return requestConfirmation('Delete transaction?', 'This transaction will be permanently removed from your local ledger.', 'Delete transaction', async () => {
        await callApi('delete_transaction', id);
        if (state.paymentDetailId === id) state.paymentDetailId = null;
        if (state.page === 'payment-detail') setPage('transactions');
        await loadState({ quiet: true });
        toast('Transaction deleted.');
      });
    }
    if (action === 'rename-user') {
      const user = state.data.users.find((item) => item.id === id);
      if (user) openUserDialog(user);
    }
    if (action === 'delete-user') {
      const user = state.data.users.find((item) => item.id === id);
      return requestConfirmation('Delete contact?', `${user?.name || 'This contact'} will be removed. Existing transactions will remain, but will no longer be linked to this contact.`, 'Delete contact', async () => {
        await callApi('delete_user', id);
        await loadState({ quiet: true });
        toast('Contact deleted.');
      });
    }
  }

  async function submitTransaction(event) {
    event.preventDefault();
    if (!forms.validate($('#transaction-form'))) return;
    const submitButton = $('#transaction-form button[type="submit"]');
    setBusy(submitButton, true, 'Saving...');
    try {
      const id = $('#transaction-id').value;
      const response = id
        ? await callApi('update_transaction', Number(id), transactionPayload())
        : await callApi('add_transaction', transactionPayload());
      // The Python bridge has confirmed the write. Refresh the visible state,
      // then return to the ledger. Optional HTML labels are updated defensively
      // by setText(), so they cannot make a committed save look unsuccessful.
      await loadState({ quiet: true });
      resetTransactionForm();
      setPage('transactions');
      toast(response.message || (id ? 'Transaction updated.' : 'Transaction saved.'));
    } catch (error) {
      toast(error.message, 'error');
    } finally {
      setBusy(submitButton, false);
    }
  }

  async function submitUser(event) {
    event.preventDefault();
    if (!forms.validate($('#user-form'))) return;
    const id = $('#user-id').value;
    const contactType = Number($('#user-contact-type').value);
    try {
      const response = id
        ? await callApi('rename_user', Number(id), $('#user-name').value, contactType)
        : await callApi('add_user', $('#user-name').value, contactType);
      dialogs.close('#user-dialog');
      await loadState({ quiet: true });
      if (!id && state.selectNewUserInTransaction && response.data?.id) {
        $('#transaction-user').value = String(response.data.id);
      }
      state.selectNewUserInTransaction = false;
      toast(response.message || 'Contact saved.');
    } catch (error) {
      toast(error.message, 'error');
    }
  }

  async function runConfirmation() {
    const callback = state.confirmAction;
    state.confirmAction = null;
    dialogs.close('#confirm-dialog');
    if (!callback) return;
    try { await callback(); } catch (error) { toast(error.message, 'error'); }
  }

  async function importFile() {
    const button = $('#import-button');
    setBusy(button, true, 'Selecting file...');
    try {
      const response = await callApi('import_file');
      const result = response.data;
      if (!result || !result.filename) {
        if (response.message) showResult('#import-result', response.message, 'neutral');
        return;
      }
      await loadState({ quiet: true });
      const warningText = result.errors?.length ? ` · ${result.errors.length} issue(s)` : '';
      showResult('#import-result', `${result.filename}: ${result.imported} imported, ${result.skipped} skipped${warningText}.`, result.errors?.length ? 'warning' : 'success');
      if (result.errors?.length) console.warn('Import warnings:', result.errors);
      toast(`Imported ${result.imported} transaction(s).`);
    } catch (error) {
      showResult('#import-result', error.message, 'error');
      toast(error.message, 'error');
    } finally {
      setBusy(button, false);
    }
  }

  function openBackupPasswordDialog() {
    $('#backup-password').value = '';
    $('#backup-password-confirm').value = '';
    showResult('#backup-result', 'Choose a strong, unique password for this backup.', 'neutral');
    dialogs.open('#backup-password-dialog', { focusSelector: '#backup-password' });
  }

  async function backupDatabase(event) {
    event.preventDefault();
    const button = $('#backup-create-button');
    const passwordInput = $('#backup-password');
    const confirmationInput = $('#backup-password-confirm');
    const password = passwordInput.value;
    if (password !== confirmationInput.value) {
      showResult('#backup-password-result', 'The passwords do not match.', 'error');
      confirmationInput.focus();
      return;
    }
    if (password.length < 12) {
      showResult('#backup-password-result', 'Use at least 12 characters for the backup password.', 'error');
      passwordInput.focus();
      return;
    }
    setBusy(button, true, 'Encrypting backup...');
    try {
      const response = await callApi('backup_encrypted_database', password);
      dialogs.close('#backup-password-dialog');
      if (response.data?.filename) {
        const size = Number(response.data.size_bytes || 0);
        const formattedSize = size >= 1024 * 1024
          ? `${(size / (1024 * 1024)).toFixed(2)} MB`
          : `${(size / 1024).toFixed(1)} KB`;
        showResult(
          '#backup-result',
          `${response.data.filename} · ${formattedSize} · encrypted and authenticated.`,
          'success',
        );
        toast('Encrypted backup created. Store the password separately.');
      } else if (response.message) {
        showResult('#backup-result', response.message, 'neutral');
      }
    } catch (error) {
      showResult('#backup-password-result', error.message, 'error');
      toast(error.message, 'error');
    } finally {
      passwordInput.value = '';
      confirmationInput.value = '';
      setBusy(button, false);
    }
  }

  const formatRestoreNumber = (value) => Number(value || 0).toLocaleString('en-US', {
    maximumFractionDigits: 6,
  });

  function showRestorePreview(preview) {
    state.pendingRestore = preview;
    setText('#restore-preview-filename', preview.filename);
    setText('#restore-preview-created', preview.created_at);
    setText('#restore-preview-version', preview.application_version);
    setText('#restore-preview-integrity', preview.integrity);
    setText('#restore-preview-transactions', formatRestoreNumber(preview.transaction_count));
    setText('#restore-preview-contacts', formatRestoreNumber(preview.contact_count));
    setText('#restore-preview-irt', formatRestoreNumber(preview.opening_balances?.base_money));
    setText('#restore-preview-usd', formatRestoreNumber(preview.opening_balances?.base_usd_amount));
    setText('#restore-preview-usdt', formatRestoreNumber(preview.opening_balances?.base_usdt_amount));
    showResult('#restore-result', 'Backup verified. Review the archive summary before replacing current data.', 'success');
    dialogs.open('#restore-dialog', { focusSelector: '#restore-cancel-button' });
  }

  async function inspectBackup() {
    const button = $('#restore-button');
    setBusy(button, true, 'Validating backup...');
    state.pendingRestore = null;
    try {
      const response = await callApi('inspect_backup');
      if (response.data?.requires_password) {
        setText('#restore-password-filename', response.data.filename);
        $('#restore-password').value = '';
        showResult('#restore-password-result', 'This backup is encrypted. Enter its password to continue.', 'neutral');
        dialogs.open('#restore-password-dialog', { focusSelector: '#restore-password' });
        return;
      }
      if (!response.data?.restore_id) {
        if (response.message) showResult('#restore-result', response.message, 'neutral');
        return;
      }
      showRestorePreview(response.data);
    } catch (error) {
      showResult('#restore-result', error.message, 'error');
      toast(error.message, 'error');
    } finally {
      setBusy(button, false);
    }
  }

  async function submitRestorePassword(event) {
    event.preventDefault();
    const button = $('#restore-password-submit');
    const passwordInput = $('#restore-password');
    const password = passwordInput.value;
    if (!password) {
      showResult('#restore-password-result', 'Enter the password for this backup.', 'error');
      passwordInput.focus();
      return;
    }
    setBusy(button, true, 'Decrypting and validating...');
    try {
      const response = await callApi('inspect_backup', password);
      if (!response.data?.restore_id) throw new Error('The encrypted backup could not be inspected.');
      state.acceptedRestorePassword = true;
      dialogs.close('#restore-password-dialog');
      passwordInput.value = '';
      showRestorePreview(response.data);
    } catch (error) {
      passwordInput.value = '';
      if (error.message.includes('select the file again')) {
        dialogs.close('#restore-password-dialog');
        showResult('#restore-result', error.message, 'error');
      } else {
        showResult('#restore-password-result', error.message, 'error');
        passwordInput.focus();
      }
    } finally {
      setBusy(button, false);
    }
  }

  async function cancelRestoreSelection() {
    $('#restore-password').value = '';
    state.acceptedRestorePassword = false;
    try { await callApi('cancel_restore_preview'); } catch (error) {
      console.warn('Restore selection cleanup failed.', error);
    }
    dialogs.close('#restore-password-dialog');
  }

  async function confirmRestore() {
    const button = $('#restore-confirm-button');
    const pending = state.pendingRestore;
    if (!pending?.restore_id) return;
    setBusy(button, true, 'Restoring data...');
    try {
      const response = await callApi('restore_backup', pending.restore_id);
      state.pendingRestore = null;
      dialogs.close('#restore-dialog');
      showResult(
        '#restore-result',
        `Restored ${formatRestoreNumber(response.data?.transaction_count)} transaction(s) and ${formatRestoreNumber(response.data?.contact_count)} contact(s). Reloading the current view...`,
        'success',
      );
      window.location.reload();
    } catch (error) {
      state.pendingRestore = null;
      dialogs.close('#restore-dialog');
      showResult('#restore-result', error.message, 'error');
      toast(error.message, 'error');
    } finally {
      setBusy(button, false);
    }
  }

  async function exportFile(format, button) {
    setBusy(button, true, 'Exporting...');
    try {
      const response = await callApi('export_file', format, state.year);
      if (response.data?.filename) {
        showResult('#export-result', `${response.data.filename} · ${response.data.count} transaction(s) exported.`, 'success');
        toast(response.message || 'Export completed.');
      }
    } catch (error) {
      showResult('#export-result', error.message, 'error');
      toast(error.message, 'error');
    } finally {
      setBusy(button, false);
    }
  }

  function bindEvents() {
    document.addEventListener('click', async (event) => {
      const pageButton = event.target.closest('[data-page]');
      if (pageButton) return setPage(pageButton.dataset.page);
      const closeButton = event.target.closest('[data-close-dialog]');
      if (closeButton) return dialogs.close(document.getElementById(closeButton.dataset.closeDialog));
      const actionButton = event.target.closest('[data-action]');
      if (actionButton) return handleTableAction(actionButton);
      const exportButton = event.target.closest('[data-export]');
      if (exportButton) return exportFile(exportButton.dataset.export, exportButton);
    });

    $('#sidebar-open').addEventListener('click', openSidebar);
    $('#sidebar-close').addEventListener('click', closeSidebar);
    $('#sidebar-backdrop').addEventListener('click', closeSidebar);
    $('#quick-add-button').addEventListener('click', () => { resetTransactionForm(); setPage('add-transaction'); });
    $('#refresh-button').addEventListener('click', () => loadState());
    $('#year-select').addEventListener('change', async (event) => {
      state.year = event.target.value;
      await loadState({ quiet: true });
    });
    $('#chart-usdt').addEventListener('change', () => dashboardPage.renderChart(state.data.dashboard.monthly));
    $('#chart-gold').addEventListener('change', () => dashboardPage.renderChart(state.data.dashboard.monthly));
    $('#transaction-search').addEventListener('input', renderTransactions);
    $('#transaction-type-filter').addEventListener('change', renderTransactions);
    $('#transaction-asset-filter').addEventListener('change', renderTransactions);
    $('#contact-search').addEventListener('input', () => {
      if (state.data) renderUsers(state.data.users);
    });
    $('#contact-type-filter').addEventListener('change', () => {
      if (state.data) renderUsers(state.data.users);
    });
    CONTACT_TYPE_GROUPS.forEach((group) => {
      $(`#contact-color-${group.id}`).addEventListener('input', (event) => {
        updateContactTypeColor(group.id, event.target.value);
      });
    });
    $('#reset-contact-colors').addEventListener('click', resetContactTypeColors);
    $('#transaction-form').addEventListener('submit', submitTransaction);
    document.querySelectorAll('input[name="transaction-type"]').forEach((input) => {
      input.addEventListener('change', updateCounterpartyLabel);
    });
    $('#add-transaction-user-button').addEventListener('click', () => {
      openUserDialog(null, true);
    });
    $('#transaction-asset').addEventListener('change', (event) => {
      const enabled = Boolean(event.target.value);
      $('#transaction-quantity').disabled = !enabled;
      if (!enabled) $('#transaction-quantity').value = '';
    });
    $('#add-user-button').addEventListener('click', () => openUserDialog());
    $('#user-form').addEventListener('submit', submitUser);
    $('#confirm-action').addEventListener('click', runConfirmation);
    $('#import-button').addEventListener('click', importFile);
    $('#backup-button').addEventListener('click', openBackupPasswordDialog);
    $('#backup-password-form').addEventListener('submit', backupDatabase);
    $('#backup-password-dialog').addEventListener('close', () => {
      $('#backup-password').value = '';
      $('#backup-password-confirm').value = '';
      $('#backup-password-result').textContent = '';
      $('#backup-password-result').classList.add('hidden');
    });
    $('#restore-button').addEventListener('click', inspectBackup);
    $('#restore-password-form').addEventListener('submit', submitRestorePassword);
    $('#restore-password-cancel').addEventListener('click', cancelRestoreSelection);
    $('#restore-password-dialog').addEventListener('close', () => {
      if (state.acceptedRestorePassword) {
        state.acceptedRestorePassword = false;
      } else {
        void callApi('cancel_restore_preview').catch(() => {});
      }
      $('#restore-password').value = '';
    });
    $('#restore-confirm-button').addEventListener('click', confirmRestore);
    $('#restore-dialog').addEventListener('close', () => {
      state.pendingRestore = null;
      void callApi('cancel_restore_preview').catch(() => {});
    });
    $('#price-refresh').addEventListener('click', async () => {
      try {
        const response = await callApi('refresh_prices');
        toast(response.message || 'Price refresh started.');
      } catch (error) { toast(error.message, 'error'); }
    });
  }

  let refreshTimerId = null;

  function stopRefreshPolling() {
    if (refreshTimerId === null) return;
    window.clearInterval(refreshTimerId);
    refreshTimerId = null;
  }

  async function init() {
    if (window.__financeAppUiInitialized) return;
    window.__financeAppUiInitialized = true;
    window.FinanceApp.theme.init();
    loadContactTypeColors();
    resetTransactionForm();
    bindEvents();
    await loadState({ quiet: true });
    // Price refresh runs in Python. Polling only reads a small local snapshot.
    // Keep the timer ID so a closed/reloaded WebView does not leave a live loop.
    refreshTimerId = window.setInterval(() => loadState({ quiet: true }), 30000);
  }

  window.addEventListener('pagehide', stopRefreshPolling, { once: true });
  window.addEventListener('beforeunload', stopRefreshPolling, { once: true });
  window.FinanceApp.api.whenReady(init);
})();
