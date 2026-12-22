/* Contacts page controller: contact filtering, grouped rows and select options. */
(() => {
  'use strict';

  const namespace = (window.FinanceApp = window.FinanceApp || {});
  namespace.pages = namespace.pages || {};

  function filterContacts(users, filters = {}) {
    if (!Array.isArray(users)) return [];

    const query = String(filters.query ?? '').trim().toLowerCase();
    const selectedType = String(filters.type ?? 'all');

    return users.filter((user) => {
      const name = String(user.name ?? '').toLowerCase();
      const type = Number(user.contact_type || 1);
      return (!query || name.includes(query))
        && (selectedType === 'all' || type === Number(selectedType));
    });
  }

  function createController({ $, setText, groups, contactTypeBadge, escapeHtml } = {}) {
    if (typeof $ !== 'function'
      || typeof setText !== 'function'
      || typeof contactTypeBadge !== 'function'
      || typeof escapeHtml !== 'function'
      || !Array.isArray(groups)) {
      throw new TypeError('Contacts controller dependencies are incomplete.');
    }

    function renderUsers(users) {
      const sourceUsers = Array.isArray(users) ? users : [];
      const visibleUsers = filterContacts(sourceUsers, {
        query: $('#contact-search')?.value || '',
        type: $('#contact-type-filter')?.value || 'all',
      });
      setText('#user-count-label', `${visibleUsers.length} of ${sourceUsers.length} ${sourceUsers.length === 1 ? 'contact' : 'contacts'}`);

      const table = $('#users-table');
      if (!table) return;
      if (!visibleUsers.length) {
        table.innerHTML = '<div class="table-empty">No matching contacts. Try changing your search or filter.</div>';
        return;
      }

      const groupedRows = groups.map((group) => {
        const groupUsers = visibleUsers.filter((user) => Number(user.contact_type || 1) === group.id);
        if (!groupUsers.length) return '';
        const heading = `${escapeHtml(group.label)} · ${groupUsers.length}`;
        const rows = groupUsers.map((user) => {
          const name = String(user.name ?? '');
          const initial = escapeHtml((name[0] || '?').toUpperCase());
          return `<tr><td><div class="person-cell"><span class="person-avatar">${initial}</span><strong>${escapeHtml(name)}</strong></div></td><td>${contactTypeBadge(user.contact_type || 1)}</td><td class="numeric action-cell"><button class="table-action" type="button" data-action="rename-user" data-id="${escapeHtml(user.id)}" title="Edit contact"><span class="material-symbols-rounded">edit</span></button><button class="table-action danger-action" type="button" data-action="delete-user" data-id="${escapeHtml(user.id)}" title="Delete contact"><span class="material-symbols-rounded">delete</span></button></td></tr>`;
        }).join('');
        return `<tr><th colspan="3">${heading}</th></tr>${rows}`;
      }).join('');

      table.innerHTML = `<table class="table data-table"><thead><tr><th>Name</th><th>Type</th><th class="numeric">Actions</th></tr></thead><tbody>${groupedRows}</tbody></table>`;
    }

    function renderUserSelect(users) {
      const select = $('#transaction-user');
      if (!select) return;
      const sourceUsers = Array.isArray(users) ? users : [];
      const selected = select.value;
      const optionGroups = groups.map((group) => {
        const options = sourceUsers
          .filter((user) => Number(user.contact_type || 1) === group.id)
          .map((user) => `<option value="${escapeHtml(user.id)}">${escapeHtml(user.name)}</option>`)
          .join('');
        return options ? `<optgroup label="${escapeHtml(group.label)}">${options}</optgroup>` : '';
      }).join('');
      select.innerHTML = '<option value="">No contact selected</option>' + optionGroups;
      if (sourceUsers.some((user) => String(user.id) === selected)) select.value = selected;
    }

    return Object.freeze({ renderUsers, renderUserSelect });
  }

  namespace.pages.contacts = Object.freeze({ createController, filterRows: filterContacts });
})();
