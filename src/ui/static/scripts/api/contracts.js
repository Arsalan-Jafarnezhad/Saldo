/* Explicit, versioned-at-source contract for calls crossing the desktop bridge. */
(() => {
  'use strict';

  const namespace = (window.FinanceApp = window.FinanceApp || {});

  const isPlainObject = (value) => (
    value !== null
    && typeof value === 'object'
    && (Object.getPrototypeOf(value) === Object.prototype || Object.getPrototypeOf(value) === null)
  );
  const isText = (value) => typeof value === 'string';
  const isOptionalText = (value) => value == null || isText(value);
  const isPositiveId = (value) => Number.isSafeInteger(value) && value > 0;
  const isContactType = (value) => (
    (Number.isInteger(value) && value >= 1 && value <= 3)
    || (typeof value === 'string' && /^[1-3]$/.test(value))
  );
  const isOptionalContactType = (value) => value == null || isContactType(value);
  const isYear = (value) => value == null || (isText(value) && /^\d{4}$/.test(value));
  const isRestoreToken = (value) => isText(value) && /^[A-Za-z0-9_-]{40,64}$/.test(value);
  const isExportFormat = (value) => (
    isText(value) && ['csv', 'json', 'txt', 'toml', 'yaml', 'sql'].includes(value.toLowerCase())
  );

  const definitions = {
    get_state: {
      minArgs: 0,
      maxArgs: 1,
      validators: [isYear],
      descriptions: ['an optional four-digit year'],
    },
    add_transaction: {
      minArgs: 1,
      maxArgs: 1,
      validators: [isPlainObject],
      descriptions: ['a transaction object'],
    },
    update_transaction: {
      minArgs: 2,
      maxArgs: 2,
      validators: [isPositiveId, isPlainObject],
      descriptions: ['a positive integer transaction ID', 'a transaction object'],
    },
    delete_transaction: {
      minArgs: 1,
      maxArgs: 1,
      validators: [isPositiveId],
      descriptions: ['a positive integer transaction ID'],
    },
    add_user: {
      minArgs: 1,
      maxArgs: 2,
      validators: [isText, isOptionalContactType],
      descriptions: ['a contact name string', 'an optional contact type (1, 2, or 3)'],
    },
    rename_user: {
      minArgs: 2,
      maxArgs: 3,
      validators: [isPositiveId, isText, isOptionalContactType],
      descriptions: [
        'a positive integer contact ID',
        'a contact name string',
        'an optional contact type (1, 2, or 3)',
      ],
    },
    delete_user: {
      minArgs: 1,
      maxArgs: 1,
      validators: [isPositiveId],
      descriptions: ['a positive integer contact ID'],
    },
    refresh_prices: {
      minArgs: 0,
      maxArgs: 0,
      validators: [],
      descriptions: [],
    },
    import_file: {
      minArgs: 0,
      maxArgs: 0,
      validators: [],
      descriptions: [],
    },
    export_file: {
      minArgs: 1,
      maxArgs: 2,
      validators: [isExportFormat, isYear],
      descriptions: ['a supported export format', 'an optional four-digit year'],
    },
    backup_database: {
      minArgs: 0,
      maxArgs: 0,
      validators: [],
      descriptions: [],
    },
    backup_encrypted_database: {
      minArgs: 1,
      maxArgs: 1,
      validators: [isText],
      descriptions: ['a backup password string'],
    },
    inspect_backup: {
      minArgs: 0,
      maxArgs: 1,
      validators: [isOptionalText],
      descriptions: ['an optional encrypted-backup password string'],
    },
    cancel_restore_preview: {
      minArgs: 0,
      maxArgs: 0,
      validators: [],
      descriptions: [],
    },
    restore_backup: {
      minArgs: 1,
      maxArgs: 1,
      validators: [isRestoreToken],
      descriptions: ['a current backup-inspection token'],
    },
  };

  const methods = Object.freeze(Object.fromEntries(
    Object.entries(definitions).map(([name, definition]) => [
      name,
      Object.freeze({
        minArgs: definition.minArgs,
        maxArgs: definition.maxArgs,
        validators: Object.freeze([...definition.validators]),
        descriptions: Object.freeze([...definition.descriptions]),
      }),
    ]),
  ));

  function validate(method, args) {
    const contract = methods[method];
    if (!contract) {
      throw new TypeError(`API method is not part of the frontend contract: ${String(method)}`);
    }
    if (!Array.isArray(args)) {
      throw new TypeError('API arguments must be provided as an array.');
    }
    if (args.length < contract.minArgs || args.length > contract.maxArgs) {
      const expected = contract.minArgs === contract.maxArgs
        ? String(contract.minArgs)
        : `${contract.minArgs} to ${contract.maxArgs}`;
      throw new TypeError(`${method} expects ${expected} argument(s); received ${args.length}.`);
    }
    args.forEach((value, index) => {
      const validator = contract.validators[index];
      if (validator && !validator(value)) {
        throw new TypeError(
          `${method} argument ${index + 1} must be ${contract.descriptions[index]}.`,
        );
      }
    });
    return true;
  }

  namespace.apiContracts = Object.freeze({ methods, validate });
})();
