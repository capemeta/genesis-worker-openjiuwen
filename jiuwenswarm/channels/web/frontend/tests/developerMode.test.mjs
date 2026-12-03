import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { build } from 'esbuild';

await build({
  stdin: {
    contents: [
      "export * from './src/genesis/developerMode';",
      "export { isSettingsSource, isSettingsSourceKey, isSettingsSourceComponent } from './src/features/settings/services/settingsSourceContract';",
    ].join('\n'),
    resolveDir: process.cwd(),
    loader: 'ts',
  },
  bundle: true,
  packages: 'external',
  platform: 'node',
  format: 'esm',
  outfile: 'node_modules/.cache/developer-mode/developerMode.mjs',
});

const {
  DEVELOPER_MODE_STORAGE_KEY,
  readDeveloperMode,
  writeDeveloperMode,
  isDeveloperModeEnabled,
  setDeveloperModeEnabled,
  syncDeveloperModeFromStorage,
  subscribeDeveloperMode,
  isSettingsSource,
  isSettingsSourceKey,
  isSettingsSourceComponent,
} = await import('../node_modules/.cache/developer-mode/developerMode.mjs');

const root = new URL('../', import.meta.url);
const readSource = (relativePath) => readFileSync(new URL(relativePath, root), 'utf8');

function memoryStorage(initial = new Map()) {
  return {
    getItem: (key) => (initial.has(key) ? initial.get(key) : null),
    setItem: (key, value) => void initial.set(key, String(value)),
    removeItem: (key) => void initial.delete(key),
  };
}

test('developer mode defaults to false when storage is missing, empty, invalid, or throws', () => {
  assert.equal(readDeveloperMode(null), false);
  assert.equal(readDeveloperMode(memoryStorage()), false);
  assert.equal(readDeveloperMode(memoryStorage(new Map([[DEVELOPER_MODE_STORAGE_KEY, 'false']]))), false);
  assert.equal(readDeveloperMode(memoryStorage(new Map([[DEVELOPER_MODE_STORAGE_KEY, '0']]))), false);
  assert.equal(readDeveloperMode(memoryStorage(new Map([[DEVELOPER_MODE_STORAGE_KEY, 'invalid']]))), false);
  assert.equal(
    readDeveloperMode({
      getItem: () => {
        throw new Error('denied');
      },
      setItem: () => undefined,
    }),
    false,
  );
});

test('readDeveloperMode and writeDeveloperMode round-trip boolean values safely', () => {
  const store = memoryStorage();
  writeDeveloperMode(store, true);
  assert.equal(store.getItem(DEVELOPER_MODE_STORAGE_KEY), 'true');
  assert.equal(readDeveloperMode(store), true);

  writeDeveloperMode(store, false);
  assert.equal(store.getItem(DEVELOPER_MODE_STORAGE_KEY), 'false');
  assert.equal(readDeveloperMode(store), false);

  assert.equal(readDeveloperMode(memoryStorage(new Map([[DEVELOPER_MODE_STORAGE_KEY, '1']]))), true);
  assert.doesNotThrow(() =>
    writeDeveloperMode(
      {
        getItem: () => null,
        setItem: () => {
          throw new Error('quota exceeded');
        },
      },
      true,
    ),
  );
});

test('reactive store defaults to false, notifies on changes, and syncs from storage', () => {
  syncDeveloperModeFromStorage(memoryStorage());
  assert.equal(isDeveloperModeEnabled(), false);

  const notifications = [];
  const unsubscribe = subscribeDeveloperMode(() => notifications.push(isDeveloperModeEnabled()));

  setDeveloperModeEnabled(false);
  assert.deepEqual(notifications, []);

  setDeveloperModeEnabled(true);
  assert.equal(isDeveloperModeEnabled(), true);
  assert.deepEqual(notifications, [true]);

  const externalStore = memoryStorage(new Map([[DEVELOPER_MODE_STORAGE_KEY, 'false']]));
  assert.equal(syncDeveloperModeFromStorage(externalStore), false);
  assert.deepEqual(notifications, [true, false]);

  unsubscribe();
  setDeveloperModeEnabled(true);
  assert.deepEqual(notifications, [true, false]);
  syncDeveloperModeFromStorage(memoryStorage());
});

test('settings source contract registers developer_mode_enabled as a local switch', () => {
  assert.equal(isSettingsSource('local'), true);
  assert.equal(isSettingsSourceKey('local', 'developer_mode_enabled'), true);
  assert.equal(isSettingsSourceKey('local', 'unknown_key'), false);
  assert.equal(isSettingsSourceComponent('local', 'developer_mode_enabled', 'switch'), true);
  assert.equal(isSettingsSourceComponent('local', 'developer_mode_enabled', 'input'), false);
  assert.equal(isSettingsSourceComponent('local', 'developer_mode_enabled', 'select'), false);
});

test('general settings declares developer mode with clear zh/en descriptions and gates sidebar More menu', () => {
  const generalDefinition = readSource('src/features/settings/modules/general/definition.ts');
  assert.match(generalDefinition, /id:\s*'developer'/);
  assert.match(generalDefinition, /key:\s*'developer_mode_enabled'/);
  assert.match(generalDefinition, /source:\s*'local'/);

  const zh = JSON.parse(readSource('src/i18n/locales/zh.json'));
  const en = JSON.parse(readSource('src/i18n/locales/en.json'));
  assert.equal(zh.settingsPanel.general.developer, '开发者');
  assert.equal(en.settingsPanel.general.developer, 'Developer');
  assert.equal(zh.settingsPanel.fields.developer_mode_enabled.title, '开发者模式');
  assert.equal(en.settingsPanel.fields.developer_mode_enabled.title, 'Developer mode');
  assert.match(zh.settingsPanel.fields.developer_mode_enabled.description, /默认关闭/);
  assert.match(zh.settingsPanel.fields.developer_mode_enabled.description, /逆向工程/);
  assert.match(zh.settingsPanel.fields.developer_mode_enabled.description, /RSI/);
  assert.match(en.settingsPanel.fields.developer_mode_enabled.description, /Off by default/);
  assert.match(en.settingsPanel.fields.developer_mode_enabled.description, /Reverse Engineering/);
  assert.match(en.settingsPanel.fields.developer_mode_enabled.description, /RSI/);

  const sidebar = readSource('src/components/SessionSidebar/index.tsx');
  assert.match(sidebar, /useDeveloperModeEnabled/);
  const app = readSource('src/App.tsx');
  assert.match(app, /useDeveloperModeEnabled/);
});
