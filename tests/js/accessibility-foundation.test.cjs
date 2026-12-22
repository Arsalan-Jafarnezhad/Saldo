const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const root = path.join(__dirname, '../..');
const html = fs.readFileSync(path.join(root, 'src/ui/index.html'), 'utf8');
const css = fs.readFileSync(
  path.join(root, 'src/ui/static/styles/accessibility.css'),
  'utf8',
);
const tokens = fs.readFileSync(
  path.join(root, 'src/ui/static/styles/tokens.css'),
  'utf8',
);

test('accessibility stylesheet loads after the design tokens and app styles', () => {
  const tokensIndex = html.indexOf('static/styles/tokens.css');
  const customIndex = html.indexOf('static/styles/custom.css');
  const accessibilityIndex = html.indexOf('static/styles/accessibility.css');
  assert.ok(tokensIndex >= 0 && customIndex > tokensIndex);
  assert.ok(accessibilityIndex > customIndex);
});

test('keyboard focus rules cover common controls and links', () => {
  assert.match(css, /a\[href\]/);
  assert.match(css, /button:not\(:disabled\)/);
  assert.match(css, /input:not\(:disabled\)/);
  assert.match(css, /select:not\(:disabled\)/);
  assert.match(css, /textarea:not\(:disabled\)/);
  assert.match(css, /:focus-visible/);
});

test('the select with the legacy outline reset gets an explicit focus rule', () => {
  assert.match(css, /\.year-picker select:focus-visible/);
});

test('reduced motion preference disables long-running motion', () => {
  assert.match(css, /prefers-reduced-motion:\s*reduce/);
  assert.match(css, /animation-iteration-count:\s*1\s*!important/);
  assert.match(css, /transition-duration:\s*0\.01ms\s*!important/);
});

test('forced-colors and high-contrast preferences are respected', () => {
  assert.match(css, /forced-colors:\s*active/);
  assert.match(css, /outline-color:\s*Highlight/);
  assert.match(css, /prefers-contrast:\s*more/);
});

test('placeholder and selection styling use semantic tokens', () => {
  assert.match(css, /color:\s*var\(--saldo-text-placeholder\)/);
  assert.match(css, /background:\s*var\(--saldo-selection-background\)/);
  assert.match(tokens, /--saldo-focus-outline:\s*#8db7ff/);
  assert.match(tokens, /--saldo-text-caption:\s*#91a0b6/);
});
