import type { ReactNode } from 'react';
import type { CodePreviewKind } from './codeScenes';

function MiniWindow({ children }: { children: ReactNode }) {
  return (
    <div className="code-mini-win" aria-hidden="true">
      <div className="code-mini-chrome">
        <span className="code-mini-dot" />
        <span className="code-mini-dot" />
        <span className="code-mini-dot" />
        <span className="code-mini-url" />
      </div>
      {children}
    </div>
  );
}

export function CodeMiniPreview({ kind }: { kind: CodePreviewKind }) {
  switch (kind) {
    case 'landing':
      return (
        <MiniWindow>
          <div className="code-mp-landing">
            <div className="code-mp-landing__nav">
              <span className="code-mp-landing__brand" />
              <span className="code-mp-landing__links">
                <span />
                <span />
                <span />
              </span>
            </div>
            <div className="code-mp-landing__hero">
              <div className="code-mp-landing__copy">
                <span className="code-mp-bar code-mp-bar--w85" />
                <span className="code-mp-bar code-mp-bar--sub code-mp-bar--w68" />
                <span className="code-mp-cta" />
              </div>
              <div className="code-mp-landing__visual">
                <span className="code-mp-landing__visual-head" />
                <div className="code-mp-landing__visual-bars">
                  <span className="code-mp-vbar code-mp-vbar--sm" />
                  <span className="code-mp-vbar code-mp-vbar--md" />
                  <span className="code-mp-vbar code-mp-vbar--lg" />
                </div>
              </div>
            </div>
            <div className="code-mp-landing__cards">
              <span />
              <span />
              <span />
            </div>
          </div>
        </MiniWindow>
      );

    case 'dashboard':
      return (
        <MiniWindow>
          <div className="code-mp-dash">
            <div className="code-mp-kpis">
              <div className="code-mp-kpi">
                <span className="code-mp-kpi__num">128k</span>
                <span className="code-mp-kpi__up">+24%</span>
              </div>
              <div className="code-mp-kpi">
                <span className="code-mp-kpi__num">96%</span>
                <span className="code-mp-kpi__up">+4.1%</span>
              </div>
              <div className="code-mp-kpi">
                <span className="code-mp-kpi__num">3.4k</span>
                <span className="code-mp-kpi__up">+12%</span>
              </div>
            </div>
            <div className="code-mp-chart">
              <span className="code-mp-col code-mp-col--1" />
              <span className="code-mp-col code-mp-col--2" />
              <span className="code-mp-col code-mp-col--3" />
              <span className="code-mp-col code-mp-col--4" />
              <span className="code-mp-col code-mp-col--hi code-mp-col--5" />
              <span className="code-mp-col code-mp-col--6" />
              <span className="code-mp-col code-mp-col--hi code-mp-col--7" />
            </div>
          </div>
        </MiniWindow>
      );

    case 'tool':
      return (
        <MiniWindow>
          <div className="code-mp-tool">
            <div className="code-mp-ring-box">
              <svg viewBox="0 0 48 48" className="code-mp-ring-svg">
                <circle
                  cx="24"
                  cy="24"
                  r="18"
                  fill="none"
                  className="code-mp-ring-track"
                  strokeWidth="4.5"
                />
                <circle
                  cx="24"
                  cy="24"
                  r="18"
                  fill="none"
                  className="code-mp-ring-progress"
                  strokeWidth="4.5"
                  strokeLinecap="round"
                  strokeDasharray="113"
                  strokeDashoffset="38"
                />
              </svg>
              <span className="code-mp-ring-text">25:00</span>
            </div>
            <div className="code-mp-tasks">
              <div className="code-mp-task">
                <span className="code-mp-check is-done" />
                <span className="code-mp-bar code-mp-bar--sub code-mp-bar--w76" />
              </div>
              <div className="code-mp-task">
                <span className="code-mp-check code-mp-check--hover" />
                <span className="code-mp-bar code-mp-bar--thin code-mp-bar--w62" />
              </div>
              <div className="code-mp-task">
                <span className="code-mp-check" />
                <span className="code-mp-bar code-mp-bar--sub code-mp-bar--w48" />
              </div>
            </div>
          </div>
        </MiniWindow>
      );

    case 'game':
      return (
        <MiniWindow>
          <div className="code-mp-game">
            <div className="code-mp-game__hud">
              <span className="code-mp-bar code-mp-bar--sub code-mp-bar--w40" />
              <span className="code-mp-game__score">120</span>
            </div>
            <div className="code-mp-game__grid">
              <span className="code-mp-tile code-mp-tile--open">◆</span>
              <span className="code-mp-tile" />
              <span className="code-mp-tile code-mp-tile--accent">★</span>
              <span className="code-mp-tile code-mp-tile--flip" />
              <span className="code-mp-tile" />
              <span className="code-mp-tile code-mp-tile--open">◆</span>
              <span className="code-mp-tile" />
              <span className="code-mp-tile code-mp-tile--accent">★</span>
            </div>
          </div>
        </MiniWindow>
      );

    case 'portfolio':
      return (
        <MiniWindow>
          <div className="code-mp-portfolio">
            <div className="code-mp-portfolio__head">
              <span className="code-mp-portfolio__avatar" />
              <div className="code-mp-portfolio__meta">
                <span className="code-mp-bar code-mp-bar--w55" />
                <span className="code-mp-bar code-mp-bar--sub code-mp-bar--w85" />
              </div>
            </div>
            <div className="code-mp-portfolio__grid">
              <span className="code-mp-portfolio__tile code-mp-portfolio__tile--accent" />
              <span className="code-mp-portfolio__tile" />
            </div>
          </div>
        </MiniWindow>
      );

    case 'form':
      return (
        <MiniWindow>
          <div className="code-mp-form">
            <span className="code-mp-bar code-mp-bar--w55" />
            <span className="code-mp-input" />
            <span className="code-mp-input code-mp-input--focus" />
            <div className="code-mp-form__foot">
              <span className="code-mp-cta code-mp-cta--wide" />
            </div>
          </div>
        </MiniWindow>
      );

    case 'docs':
      return (
        <MiniWindow>
          <div className="code-mp-docs">
            <div className="code-mp-docs__nav">
              <span className="code-mp-bar code-mp-bar--accent code-mp-bar--w80" />
              <span className="code-mp-bar code-mp-bar--sub code-mp-bar--w68" />
              <span className="code-mp-bar code-mp-bar--sub code-mp-bar--w55" />
            </div>
            <div className="code-mp-docs__body">
              <span className="code-mp-bar code-mp-bar--w62" />
              <span className="code-mp-bar code-mp-bar--sub code-mp-bar--w92" />
              <span className="code-mp-bar code-mp-bar--sub code-mp-bar--w76" />
              <span className="code-mp-docs__code" />
            </div>
          </div>
        </MiniWindow>
      );

    case 'arch':
      return (
        <MiniWindow>
          <div className="code-mp-arch">
            <svg className="code-mp-arch__svg" viewBox="0 0 148 68" fill="none">
              <path
                d="M36 34H60M88 34H110M74 22V14H110M74 46V54H110"
                className="code-mp-arch__edge"
                strokeWidth="1.6"
              />
              <rect x="6" y="23" width="32" height="22" rx="5" className="code-mp-arch__node--primary" strokeWidth="1.4" />
              <text x="22" y="37" textAnchor="middle" className="code-mp-arch__label--primary">Web</text>
              <rect x="58" y="23" width="32" height="22" rx="5" className="code-mp-arch__node" strokeWidth="1.3" />
              <text x="74" y="37" textAnchor="middle" className="code-mp-arch__label">API</text>
              <rect x="108" y="6" width="34" height="16" rx="4" className="code-mp-arch__node" strokeWidth="1.2" />
              <text x="125" y="16.5" textAnchor="middle" className="code-mp-arch__label">Store</text>
              <rect x="108" y="26" width="34" height="16" rx="4" className="code-mp-arch__node" strokeWidth="1.2" />
              <text x="125" y="36.5" textAnchor="middle" className="code-mp-arch__label">Core</text>
              <rect x="108" y="46" width="34" height="16" rx="4" className="code-mp-arch__node--ok" strokeWidth="1.2" />
              <text x="125" y="56.5" textAnchor="middle" className="code-mp-arch__label--ok">DB</text>
            </svg>
          </div>
        </MiniWindow>
      );

    case 'diff':
      return (
        <MiniWindow>
          <div className="code-mp-code">
            <div className="code-mp-diff-line code-mp-diff-ctx">const res = await fetch(url);</div>
            <div className="code-mp-diff-line code-mp-diff-del">- return res.json().items;</div>
            <div className="code-mp-diff-line code-mp-diff-add">+ const data = await res.json();</div>
            <div className="code-mp-diff-line code-mp-diff-add">+ return data?.items ?? [];</div>
          </div>
        </MiniWindow>
      );

    case 'feature':
      return (
        <MiniWindow>
          <div className="code-mp-code code-mp-code--spaced">
            <div className="code-mp-row">
              <span>
                <span className="code-mp-api-badge">POST</span>/api/export
              </span>
              <span className="code-mp-status--info">200</span>
            </div>
            <div className="code-mp-row">
              <span>+ ExportModal.tsx</span>
              <span className="code-mp-status--ok">+84</span>
            </div>
            <div className="code-mp-row">
              <span>~ routes.ts</span>
              <span className="code-mp-status--warn">+12</span>
            </div>
          </div>
        </MiniWindow>
      );

    case 'tests':
    default:
      return (
        <MiniWindow>
          <div className="code-mp-code code-mp-code--spaced">
            <div className="code-mp-row">
              <span>auth.spec.ts</span>
              <span className="code-mp-pass">PASS</span>
            </div>
            <div className="code-mp-row">
              <span>session.spec.ts</span>
              <span className="code-mp-pass">PASS</span>
            </div>
            <div className="code-mp-progress-row">
              <div className="code-mp-progress-track">
                <span className="code-mp-progress-fill" />
              </div>
              <span className="code-mp-progress-count">14/14</span>
            </div>
          </div>
        </MiniWindow>
      );
  }
}
