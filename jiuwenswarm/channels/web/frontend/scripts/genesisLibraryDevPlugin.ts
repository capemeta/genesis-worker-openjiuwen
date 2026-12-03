import { spawn, type ChildProcess } from 'node:child_process';
import http from 'node:http';
import path from 'node:path';
import type { Plugin } from 'vite';

const DEV_LIBRARY_PORT = Number(process.env.GENESIS_LIBRARY_DEV_PORT || '19198');
const LIBRARY_PREFIX = '/api/genesis/library';

function waitForPort(port: number, timeoutMs = 8000): Promise<boolean> {
  const deadline = Date.now() + timeoutMs;
  return new Promise((resolve) => {
    const attempt = () => {
      const req = http.get({ host: '127.0.0.1', port, path: `${LIBRARY_PREFIX}/tree` }, (res) => {
        res.resume();
        resolve(true);
      });
      req.on('error', () => {
        if (Date.now() >= deadline) {
          resolve(false);
          return;
        }
        setTimeout(attempt, 200);
      });
    };
    attempt();
  });
}

export function genesisLibraryDevPlugin(repoRoot: string): Plugin {
  let child: ChildProcess | null = null;
  let readyPromise: Promise<boolean> | null = null;

  const ensureServer = (): Promise<boolean> => {
    if (readyPromise) return readyPromise;
    readyPromise = (async () => {
      // Reuse if already running.
      const alreadyUp = await waitForPort(DEV_LIBRARY_PORT, 400);
      if (alreadyUp) return true;

      child = spawn(
        'uv',
        ['run', 'python', '-m', 'jiuwenswarm.genesis_library.dev_server', '--port', String(DEV_LIBRARY_PORT)],
        {
          cwd: repoRoot,
          env: { ...process.env, PYTHONUNBUFFERED: '1' },
          stdio: ['ignore', 'pipe', 'pipe'],
        },
      );
      child.on('exit', () => {
        child = null;
        readyPromise = null;
      });
      return waitForPort(DEV_LIBRARY_PORT, 10000);
    })();
    return readyPromise;
  };

  return {
    name: 'genesis-library-dev-bridge',
    configureServer(server) {
      void ensureServer();
      server.httpServer?.once('close', () => {
        if (child && !child.killed) {
          child.kill();
          child = null;
        }
      });

      server.middlewares.use((req, res, next) => {
        const rawUrl = req.url || '';
        if (!rawUrl.startsWith(LIBRARY_PREFIX)) {
          next();
          return;
        }

        void ensureServer().then((ok) => {
          if (!ok) {
            res.statusCode = 503;
            res.setHeader('content-type', 'application/json; charset=utf-8');
            res.end(JSON.stringify({ code: 'DEV_SERVER_UNAVAILABLE', error: 'Genesis library dev server unavailable' }));
            return;
          }

          const proxyReq = http.request(
            {
              host: '127.0.0.1',
              port: DEV_LIBRARY_PORT,
              method: req.method,
              path: rawUrl,
              headers: {
                ...req.headers,
                host: `127.0.0.1:${DEV_LIBRARY_PORT}`,
              },
            },
            (proxyRes) => {
              res.statusCode = proxyRes.statusCode || 502;
              for (const [k, v] of Object.entries(proxyRes.headers)) {
                if (v !== undefined) res.setHeader(k, v);
              }
              proxyRes.pipe(res);
            },
          );

          proxyReq.on('error', (err) => {
            if (!res.headersSent) {
              res.statusCode = 502;
              res.setHeader('content-type', 'application/json; charset=utf-8');
              res.end(JSON.stringify({ code: 'PROXY_ERROR', error: err.message }));
            }
          });

          req.pipe(proxyReq);
        });
      });
    },
  };
}

export function resolveRepoRootFromFrontendDir(frontendDir: string): string {
  return path.resolve(frontendDir, '../../../..');
}
