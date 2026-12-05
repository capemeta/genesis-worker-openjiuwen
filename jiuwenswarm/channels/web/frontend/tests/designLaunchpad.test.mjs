import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const FRONTEND_ROOT = path.resolve(__dirname, '..');

const designCases = await import(
  new URL('../node_modules/.cache/design-launchpad/designCases.mjs', import.meta.url)
);

function getByPath(obj, dotted) {
  return dotted.split('.').reduce(
    (acc, part) => (acc && typeof acc === 'object' ? acc[part] : undefined),
    obj,
  );
}

test('DESIGN_LAUNCHPAD_CASES defines 4 curated visual cases and 5 pipeline steps', () => {
  assert.equal(designCases.DESIGN_LAUNCHPAD_CASES.length, 4);
  assert.equal(designCases.DESIGN_PIPELINE_STEP_KEYS.length, 5);

  const ids = designCases.DESIGN_LAUNCHPAD_CASES.map((item) => item.id);
  assert.deepEqual(ids, ['commercial', 'anime', 'guofeng', 'scifi']);

  for (const item of designCases.DESIGN_LAUNCHPAD_CASES) {
    assert.match(item.ratio, /^\d+:\d+$/);
    assert.match(item.duration, /^\d+s$/);
  }
});

test('genesis.zh.json and genesis.en.json define symmetric designLaunchpad keys with editable slots', () => {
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

  assert.deepEqual(collectKeys(zh.designLaunchpad), collectKeys(en.designLaunchpad));

  for (const key of designCases.DESIGN_PIPELINE_STEP_KEYS) {
    assert.ok(getByPath(zh, key), `Missing zh pipeline key: ${key}`);
    assert.ok(getByPath(en, key), `Missing en pipeline key: ${key}`);
  }

  for (const item of designCases.DESIGN_LAUNCHPAD_CASES) {
    for (const key of [item.titleKey, item.descKey, item.promptKey]) {
      assert.ok(getByPath(zh, key), `Missing zh key: ${key}`);
      assert.ok(getByPath(en, key), `Missing en key: ${key}`);
    }
    assert.ok(
      designCases.findFirstTemplateSlot(getByPath(zh, item.promptKey)),
      `Expected editable [default] slot in zh prompt for ${item.id}`,
    );
    assert.ok(
      designCases.findFirstTemplateSlot(getByPath(en, item.promptKey)),
      `Expected editable [default] slot in en prompt for ${item.id}`,
    );
  }
});

test('DesignLaunchpad.css uses semantic tokens only and DesignArtworks scopes SVG gradient IDs via useId', () => {
  const css = fs.readFileSync(
    path.join(FRONTEND_ROOT, 'src/genesis/design/DesignLaunchpad.css'),
    'utf8',
  );
  assert.equal(/#[0-9a-fA-F]{3,8}\b/.test(css), false, 'DesignLaunchpad.css must not hardcode hex colors');
  assert.equal(/\brgba?\s*\(/.test(css), false, 'DesignLaunchpad.css must not hardcode rgb()/rgba() colors');

  const artworks = fs.readFileSync(
    path.join(FRONTEND_ROOT, 'src/genesis/design/DesignArtworks.tsx'),
    'utf8',
  );
  assert.match(artworks, /\buseId\s*\(/, 'DesignArtworks must isolate SVG gradient IDs with React useId()');
  assert.equal(/\bid="[^"]+"/.test(artworks), false, 'DesignArtworks must not use static SVG id literals');
});
