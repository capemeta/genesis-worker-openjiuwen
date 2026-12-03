import assert from 'node:assert/strict';
import { test } from 'node:test';
import { useGenesisAuthStore } from '../node_modules/.cache/genesis-auth/auth/useGenesisAuthStore.mjs';
import { useGenesisModelsStore } from '../node_modules/.cache/genesis-auth/models/useGenesisModelsStore.mjs';

function deferred() {
  let resolve;
  const promise = new Promise((done) => {
    resolve = done;
  });
  return { promise, resolve };
}

function setupWindow(t) {
  globalThis.window = {
    location: { origin: 'http://127.0.0.1:19199' },
    dispatchEvent() {},
  };
  t.after(() => {
    delete globalThis.window;
  });
}

test('logout stays signed out when older auth responses arrive', async (t) => {
  setupWindow(t);
  const refresh = deferred();
  const status = deferred();
  t.mock.method(globalThis, 'fetch', (url) => {
    if (url.endsWith('/refresh')) return refresh.promise;
    if (url.endsWith('/status')) return status.promise;
    assert.equal(url, '/api/genesis/auth/logout');
    return Promise.resolve(Response.json({ logged_out: true }));
  });
  const session = { has_refresh_token: true, expires_at: 1 };
  useGenesisAuthStore.setState({ authenticated: true, session, status: 'authenticated' });

  const oldRefresh = useGenesisAuthStore.getState().refreshSession(true);
  const oldStatus = useGenesisAuthStore.getState().refreshStatus();
  await useGenesisAuthStore.getState().logout();
  refresh.resolve(Response.json({ authenticated: true, session }));
  status.resolve(Response.json({ authenticated: true, session, status: 'authenticated' }));
  await Promise.all([oldRefresh, oldStatus]);

  const next = useGenesisAuthStore.getState();
  assert.equal(next.status, 'signed_out');
  assert.equal(next.session, null);
  assert.equal(next.loading || next.refreshing, false);
});

test('a catalog response started before logout cannot restore enterprise models', async (t) => {
  setupWindow(t);
  const catalog = deferred();
  t.mock.method(globalThis, 'fetch', (url) => {
    if (url.startsWith('/api/genesis/models/')) return catalog.promise;
    assert.equal(url, '/api/genesis/auth/logout');
    return Promise.resolve(Response.json({ logged_out: true }));
  });

  const oldCatalog = useGenesisModelsStore.getState().fetchCatalog();
  await useGenesisAuthStore.getState().logout();
  catalog.resolve(Response.json({ gateway_ready: true, models: [{ id: 'previous-model' }] }));
  await oldCatalog;

  const next = useGenesisModelsStore.getState();
  assert.deepEqual(next.models, []);
  assert.equal(next.gatewayReady, false);
});
