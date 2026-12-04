import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const FRONTEND_ROOT = path.resolve(__dirname, '..');

const codeScenes = await import(
  new URL('../node_modules/.cache/code-launchpad/codeScenes.mjs', import.meta.url)
);

function getByPath(obj, dotted) {
  return dotted.split('.').reduce(
    (acc, part) => (acc && typeof acc === 'object' ? acc[part] : undefined),
    obj,
  );
}

test('CODE_LAUNCHPAD_TABS defines 6 category tabs with 4 prototype cards each', () => {
  assert.equal(codeScenes.CODE_LAUNCHPAD_TABS.length, 6);
  const ids = codeScenes.CODE_LAUNCHPAD_TABS.map((tab) => tab.id);
  assert.deepEqual(ids, ['featured', 'webapp', 'dashboard', 'tool', 'game', 'engineering']);

  for (const tab of codeScenes.CODE_LAUNCHPAD_TABS) {
    assert.equal(tab.cards.length, 4, `Tab ${tab.id} should have 4 prototype cards`);
    const cardIds = new Set(tab.cards.map((card) => card.id));
    assert.equal(cardIds.size, 4, `Tab ${tab.id} card IDs should be unique`);
  }

  const engTab = codeScenes.getCodeLaunchpadTab('engineering');
  assert.equal(engTab.id, 'engineering');
  assert.ok(engTab.cards.every((card) => card.usesProjectContext === true));
  assert.equal(codeScenes.getCodeLaunchpadTab(null).id, 'featured');
});

test('default tab and project display name resolve cleanly across default and bound projects', () => {
  assert.equal(codeScenes.getCodeLaunchpadDefaultTab(false), 'featured');
  assert.equal(codeScenes.getCodeLaunchpadDefaultTab(true), 'engineering');

  assert.equal(codeScenes.resolveCodeProjectDisplayName(null), null);
  assert.equal(codeScenes.resolveCodeProjectDisplayName(undefined), null);
  assert.equal(
    codeScenes.resolveCodeProjectDisplayName({ project_id: 'default', name: 'Default', is_default: false }),
    null,
  );
  assert.equal(
    codeScenes.resolveCodeProjectDisplayName({ project_id: 'default_code', name: 'Default', is_default: false }),
    null,
  );
  assert.equal(
    codeScenes.resolveCodeProjectDisplayName({ project_id: 'p1', name: 'MyApp', is_default: true }),
    null,
  );
  assert.equal(
    codeScenes.resolveCodeProjectDisplayName({ project_id: 'p1', name: '   ', is_default: false }),
    null,
  );
  assert.equal(
    codeScenes.resolveCodeProjectDisplayName({ project_id: 'p1', name: ' app-01 ', is_default: false }),
    'app-01',
  );
});

test('genesis.zh.json and genesis.en.json define symmetric, non-empty codeLaunchpad keys and slots', () => {
  const zh = JSON.parse(
    fs.readFileSync(path.join(FRONTEND_ROOT, 'src/i18n/overrides/genesis.zh.json'), 'utf8'),
  );
  const en = JSON.parse(
    fs.readFileSync(path.join(FRONTEND_ROOT, 'src/i18n/overrides/genesis.en.json'), 'utf8'),
  );

  const collectKeys = (obj, prefix = '') => {
    const out = [];
    for (const [k, v] of Object.entries(obj)) {
      const full = prefix ? `${prefix}.${k}` : k;
      if (v && typeof v === 'object' && !Array.isArray(v)) {
        out.push(...collectKeys(v, full));
      } else {
        assert.equal(typeof v, 'string', `Expected string at ${full}`);
        assert.ok(v.trim().length > 0, `Empty translation at ${full}`);
        out.push(full);
      }
    }
    return out.sort();
  };

  assert.deepEqual(collectKeys(zh.codeLaunchpad), collectKeys(en.codeLaunchpad));
  assert.deepEqual(collectKeys(zh.chat), collectKeys(en.chat));

  for (const key of [
    'chat.welcomeSuffix.work',
    'chat.welcomeSuffix.design',
    'chat.placeholderDesignMode',
    'chat.welcomeBubbleTextDesign',
  ]) {
    assert.ok(getByPath(zh, key), `Missing zh key: ${key}`);
    assert.ok(getByPath(en, key), `Missing en key: ${key}`);
  }

  for (const tab of codeScenes.CODE_LAUNCHPAD_TABS) {
    assert.ok(getByPath(zh, tab.labelKey), `Missing zh key: ${tab.labelKey}`);
    assert.ok(getByPath(en, tab.labelKey), `Missing en key: ${tab.labelKey}`);

    for (const card of tab.cards) {
      for (const key of [card.titleKey, card.descKey, card.promptKey]) {
        assert.ok(getByPath(zh, key), `Missing zh key: ${key}`);
        assert.ok(getByPath(en, key), `Missing en key: ${key}`);
      }
      const zhPrompt = getByPath(zh, card.promptKey);
      const enPrompt = getByPath(en, card.promptKey);
      assert.ok(
        codeScenes.findFirstTemplateSlot(zhPrompt),
        `Expected editable [default] slot in zh prompt for ${card.id}`,
      );
      assert.ok(
        codeScenes.findFirstTemplateSlot(enPrompt),
        `Expected editable [default] slot in en prompt for ${card.id}`,
      );
      if (card.usesProjectContext) {
        assert.match(zhPrompt, /\{\{project\}\}/, `Expected {{project}} placeholder in zh ${card.id}`);
        assert.match(enPrompt, /\{\{project\}\}/, `Expected {{project}} placeholder in en ${card.id}`);
      }
    }
  }
});

test('CodeLaunchpad.css uses semantic theme tokens without hardcoded color literals', () => {
  const css = fs.readFileSync(
    path.join(FRONTEND_ROOT, 'src/genesis/code/CodeLaunchpad.css'),
    'utf8',
  );
  assert.equal(/#[0-9a-fA-F]{3,8}\b/.test(css), false, 'CodeLaunchpad.css must not hardcode hex colors');
  assert.equal(/\brgba?\s*\(/.test(css), false, 'CodeLaunchpad.css must not hardcode rgb()/rgba() colors');
});
