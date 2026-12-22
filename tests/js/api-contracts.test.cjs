const test = require('node:test');
const assert = require('node:assert/strict');

global.window = {
  FinanceApp: {},
  pywebview: { api: {} },
  addEventListener() {},
};

require('../../src/ui/static/scripts/api/contracts.js');
require('../../src/ui/static/scripts/api/client.js');

const api = window.FinanceApp.api;
const bridge = window.pywebview.api;

test('API client exposes only methods declared in the frontend contract', async () => {
  let calls = 0;
  bridge.get_state = async (year) => {
    calls += 1;
    return { ok: true, data: { app: { year: year || '2026' } }, message: '' };
  };

  const response = await api.call('get_state', '2026');
  assert.equal(response.data.app.year, '2026');
  assert.equal(calls, 1);
  await assert.rejects(api.call('unknown_method'), /not part of the frontend contract/);
  assert.equal(calls, 1);
});

test('API contracts reject invalid argument counts and types before bridge invocation', async () => {
  let calls = 0;
  bridge.delete_transaction = async () => {
    calls += 1;
    return { ok: true };
  };

  await assert.rejects(api.call('delete_transaction'), /expects 1 argument/);
  await assert.rejects(api.call('delete_transaction', '12'), /positive integer transaction ID/);
  await assert.rejects(api.call('add_transaction', []), /transaction object/);
  await assert.rejects(api.call('export_file', 'exe'), /supported export format/);
  await assert.rejects(api.call('backup_database', 'unexpected'), /expects 0 argument/);
  assert.equal(calls, 0);
});

test('API client validates the response envelope and preserves backend errors', async () => {
  bridge.refresh_prices = async () => ({ ok: 'yes' });
  await assert.rejects(api.call('refresh_prices'), /invalid response/);

  bridge.refresh_prices = async () => ({ ok: false, error: 'Price provider unavailable.' });
  await assert.rejects(api.call('refresh_prices'), /Price provider unavailable/);

  bridge.refresh_prices = async () => ({ ok: true, message: 42 });
  await assert.rejects(api.call('refresh_prices'), /invalid response message/);
});

test('API client reports a not-ready bridge without invoking anything', async () => {
  window.pywebview = null;
  await assert.rejects(api.call('refresh_prices'), /bridge is not ready/i);
  assert.equal(api.isReady(), false);
});


test('backup API contract invokes the native bridge without arguments', async () => {
  window.pywebview = { api: bridge };
  let calls = 0;
  bridge.backup_database = async () => {
    calls += 1;
    return { ok: true, data: { filename: 'saldo-backup.zip', size_bytes: 2048 }, message: 'Backup created.' };
  };
  const response = await api.call('backup_database');
  assert.equal(response.data.filename, 'saldo-backup.zip');
  assert.equal(calls, 1);
});


test('restore API contract accepts only a one-use inspection token', async () => {
  let calls = 0;
  bridge.inspect_backup = async () => {
    calls += 1;
    return { ok: true, data: { restore_id: 'A'.repeat(43), integrity: 'verified' }, message: 'Backup validated.' };
  };
  bridge.restore_backup = async (token) => {
    calls += 1;
    return { ok: true, data: { transaction_count: 2 }, message: 'Restored.' };
  };

  const inspection = await api.call('inspect_backup');
  assert.equal(inspection.data.restore_id.length, 43);
  await assert.rejects(api.call('inspect_backup', 'one', 'two'), /expects 0 to 1 argument/);
  await assert.rejects(api.call('restore_backup', 'short'), /current backup-inspection token/);
  await assert.rejects(api.call('restore_backup', 'A'.repeat(43) + '='), /current backup-inspection token/);
  const restored = await api.call('restore_backup', inspection.data.restore_id);
  assert.equal(restored.data.transaction_count, 2);
  assert.equal(calls, 2);
});


test('encrypted backup API requires one password and restore cancellation has no arguments', async () => {
  let encryptedCalls = 0;
  let cancelCalls = 0;
  bridge.backup_encrypted_database = async (password) => {
    encryptedCalls += 1;
    return { ok: true, data: { filename: 'saldo-backup.sbackup' }, message: 'Encrypted backup created.' };
  };
  bridge.cancel_restore_preview = async () => {
    cancelCalls += 1;
    return { ok: true, data: null, message: 'Restore selection cleared.' };
  };

  await assert.rejects(api.call('backup_encrypted_database'), /expects 1 argument/);
  await assert.rejects(api.call('backup_encrypted_database', 42), /backup password string/);
  const created = await api.call('backup_encrypted_database', 'correct horse battery staple');
  assert.equal(created.data.filename, 'saldo-backup.sbackup');
  assert.equal(encryptedCalls, 1);

  await api.call('cancel_restore_preview');
  assert.equal(cancelCalls, 1);
  await assert.rejects(api.call('cancel_restore_preview', 'unexpected'), /expects 0 argument/);
});
