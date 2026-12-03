import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const FRONTEND_ROOT = path.resolve(__dirname, '..');

const officeScenes = await import(
  new URL('../node_modules/.cache/office-wave1/officeScenes.mjs', import.meta.url)
);
const refinePresets = await import(
  new URL('../node_modules/.cache/office-wave1/artifactRefinePresets.mjs', import.meta.url)
);
const chatBridge = await import(
  new URL('../node_modules/.cache/office-wave1/officeChatBridge.mjs', import.meta.url)
);

function getByPath(obj, dotted) {
  return dotted.split('.').reduce((acc, part) => (acc && typeof acc === 'object' ? acc[part] : undefined), obj);
}

test('OFFICE_SCENES defines 6 capsule scenarios with 4 runnable examples each and featured defaults', () => {
  assert.equal(officeScenes.OFFICE_SCENES.length, 6);
  const ids = officeScenes.OFFICE_SCENES.map((s) => s.id);
  assert.deepEqual(ids, ['ppt', 'excel', 'word', 'weekly-report', 'meeting-minutes', 'batch-organize']);

  for (const scene of officeScenes.OFFICE_SCENES) {
    assert.equal(scene.examples.length, 4, `Scene ${scene.id} should have 4 examples`);
    assert.equal(scene.examples[0].action, 'prompt');
    assert.equal(scene.examples[1].action, 'prompt');
    assert.equal(scene.examples[2].action, 'prompt');
    assert.ok(
      scene.examples[3].action === 'attach_file' || scene.examples[3].action === 'pick_folder',
      `Scene ${scene.id} 4th example should trigger file/folder picker`,
    );
  }

  assert.equal(officeScenes.FEATURED_OFFICE_EXAMPLES.length, 4);
  assert.equal(officeScenes.getOfficeSceneById('ppt')?.capabilitySlug, 'pptx-generator');
  assert.equal(officeScenes.getOfficeSceneById(null), null);
});

test('template slot detection and bracket stripping preserve markdown links', () => {
  const slot = officeScenes.findFirstTemplateSlot('帮我做一份[10]页的[2026年度工作总结]PPT');
  assert.deepEqual(slot, { start: 5, end: 9 });
  assert.equal(officeScenes.findFirstTemplateSlot('No placeholder here'), undefined);

  const cleaned = officeScenes.stripOfficeTemplateBrackets(
    '帮我做一份[10]页的[2026年度工作总结]PPT，参考 [官网](https://example.com)',
  );
  assert.equal(cleaned, '帮我做一份10页的2026年度工作总结PPT，参考 [官网](https://example.com)');
});

test('getArtifactRefinePresets returns format-specific presets and builds refine prompt', () => {
  const pptPresets = refinePresets.getArtifactRefinePresets({ name: 'Q3_Review.pptx' });
  assert.equal(pptPresets.length, 3);
  assert.equal(pptPresets[0].id, 'ppt-concise');

  const xlsxPresets = refinePresets.getArtifactRefinePresets({ name: 'Budget.xlsx' });
  assert.equal(xlsxPresets[0].id, 'xlsx-summary');

  const docxPresets = refinePresets.getArtifactRefinePresets({ name: 'Proposal.docx' });
  assert.equal(docxPresets[0].id, 'docx-executive');

  const mdPresets = refinePresets.getArtifactRefinePresets({ name: 'Minutes.md' });
  assert.equal(mdPresets[1].id, 'md-export-docx');

  const zhPrompt = refinePresets.buildArtifactRefinePrompt(
    { name: '汇报.pptx', path: 'D:/work/汇报.pptx' },
    '精简第 3 页要点',
    'zh-CN',
  );
  assert.match(zhPrompt, /汇报\.pptx/);
  assert.match(zhPrompt, /D:\/work\/汇报\.pptx/);
  assert.match(zhPrompt, /精简第 3 页要点/);

  const enPrompt = refinePresets.buildArtifactRefinePrompt(
    { name: 'Deck.pptx' },
    'Tighten slide 3',
    'en-US',
  );
  assert.match(enPrompt, /Deck\.pptx/);
  assert.match(enPrompt, /Tighten slide 3/);
});

test('officeChatBridge queues drafts until InputArea registers and dispatches direct sends', () => {
  const receivedDrafts = [];
  chatBridge.fillOfficeComposerDraft({ text: 'queued-draft', replace: true, fromOfficeExample: true });

  const unsubDraft = chatBridge.registerOfficeDraftHandler((payload) => {
    receivedDrafts.push(payload);
  });
  assert.equal(receivedDrafts.length, 1);
  assert.equal(receivedDrafts[0].text, 'queued-draft');
  assert.equal(receivedDrafts[0].fromOfficeExample, true);

  const sentPrompts = [];
  const unsubSend = chatBridge.registerOfficeSendHandler((payload) => {
    sentPrompts.push(payload.text);
  });

  assert.equal(chatBridge.sendOfficePrompt({ text: '   ' }), false);
  assert.equal(chatBridge.sendOfficePrompt({ text: 'Polish deck' }), true);
  assert.deepEqual(sentPrompts, ['Polish deck']);

  unsubSend();
  assert.equal(chatBridge.sendOfficePrompt({ text: 'Fallback edit' }), false);
  assert.equal(receivedDrafts.at(-1)?.text, 'Fallback edit');
  unsubDraft();
});

test('zh.json and en.json resolve every office scene key symmetrically with non-empty strings', () => {
  const zh = JSON.parse(fs.readFileSync(path.join(FRONTEND_ROOT, 'src/i18n/locales/zh.json'), 'utf8'));
  const en = JSON.parse(fs.readFileSync(path.join(FRONTEND_ROOT, 'src/i18n/locales/en.json'), 'utf8'));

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

  assert.deepEqual(collectKeys(zh.artifacts.office), collectKeys(en.artifacts.office));
  assert.deepEqual(collectKeys(zh.officeLaunchpad), collectKeys(en.officeLaunchpad));

  for (const scene of officeScenes.OFFICE_SCENES) {
    for (const key of [scene.chipLabelKey, scene.titleKey, scene.placeholderKey]) {
      assert.ok(getByPath(zh, key), `Missing zh key: ${key}`);
      assert.ok(getByPath(en, key), `Missing en key: ${key}`);
    }
    for (const ex of scene.examples) {
      assert.ok(getByPath(zh, ex.labelKey), `Missing zh key: ${ex.labelKey}`);
      assert.ok(getByPath(en, ex.labelKey), `Missing en key: ${ex.labelKey}`);
      assert.ok(getByPath(zh, ex.promptKey), `Missing zh key: ${ex.promptKey}`);
      assert.ok(getByPath(en, ex.promptKey), `Missing en key: ${ex.promptKey}`);
    }
  }
});
