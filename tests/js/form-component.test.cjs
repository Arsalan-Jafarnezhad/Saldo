const test = require('node:test');
const assert = require('node:assert/strict');

class FakeNode {
  constructor(className = '') {
    this.className = className;
    this.attributes = {};
    this.textContent = '';
  }
  setAttribute(name, value) { this.attributes[name] = value; }
}

class FakeButton {
  constructor() {
    this.disabled = false;
    this.innerHTML = '<span>Save</span>';
    this.children = [];
  }
  replaceChildren(...children) {
    this.children = children;
    this.innerHTML = children.map((child) => child.textContent || '').join('');
  }
}

global.window = { FinanceApp: {} };
global.document = {
  createElement() { return new FakeNode(); },
  createTextNode(text) {
    const node = new FakeNode();
    node.textContent = String(text);
    return node;
  },
};

require('../../src/ui/static/scripts/components/form.js');
const form = window.FinanceApp.components.form;

test('busy button restores the exact previous markup and disabled state', () => {
  const button = new FakeButton();
  form.setBusy(button, true, 'Saving...');
  assert.equal(button.disabled, true);
  assert.match(button.children[0].className, /loading-spinner/);
  assert.equal(button.children[1].textContent, ' Saving...');

  // Repeated busy calls do not replace the original snapshot.
  form.setBusy(button, true, 'Still saving...');
  form.setBusy(button, false);
  assert.equal(button.disabled, false);
  assert.equal(button.innerHTML, '<span>Save</span>');
  assert.equal(form.setBusy(button, false), false);
});

test('busy button preserves an initially disabled state', () => {
  const button = new FakeButton();
  button.disabled = true;
  form.setBusy(button, true);
  form.setBusy(button, false);
  assert.equal(button.disabled, true);
});

test('form validation focuses and reports the first invalid control', () => {
  let focused = false;
  let reported = false;
  const invalid = { focus() { focused = true; } };
  const fakeForm = {
    checkValidity() { return false; },
    querySelector(selector) {
      assert.equal(selector, ':invalid:not(:disabled)');
      return invalid;
    },
    reportValidity() { reported = true; },
  };

  assert.equal(form.validate(fakeForm), false);
  assert.equal(focused, true);
  assert.equal(reported, true);
  assert.equal(form.validate({ checkValidity: () => true }), true);
  assert.throws(() => form.validate(null), /valid HTML form/);
});
