import { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import {
  Activity,
  AlertCircle,
  Check,
  CheckCircle2,
  ChevronDown,
  Copy,
  ExternalLink,
  Info,
  Loader2,
  RefreshCw,
  ServerCog,
  ShieldCheck,
  WifiOff,
  X,
} from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { GENESIS_LOGO_URL } from '../brandConfig';
import type { GenesisAuthErrorInfo } from './genesisAuthApi';
import { useGenesisAuthStore } from './useGenesisAuthStore';
import './GenesisLoginDialog.css';

function getErrorTone(code: string): 'info' | 'warning' | 'danger' {
  if (code === 'USER_CANCELLED') return 'info';
  if (
    code === 'AUTH_UNREACHABLE' ||
    code === 'AUTH_TIMEOUT' ||
    code === 'AUTH_SERVER_ERROR' ||
    code === 'LOCAL_NETWORK_ERROR' ||
    code === 'LOCAL_SERVICE_UNAVAILABLE' ||
    code === 'AUTH_BRIDGE_UNAVAILABLE'
  ) {
    return 'warning';
  }
  return 'danger';
}

function renderErrorIcon(code: string) {
  if (code === 'USER_CANCELLED') {
    return <Info size={18} strokeWidth={1.9} aria-hidden />;
  }
  if (
    code === 'AUTH_UNREACHABLE' ||
    code === 'AUTH_TIMEOUT' ||
    code === 'LOCAL_NETWORK_ERROR' ||
    code === 'LOCAL_SERVICE_UNAVAILABLE' ||
    code === 'AUTH_BRIDGE_UNAVAILABLE'
  ) {
    return <WifiOff size={18} strokeWidth={1.9} aria-hidden />;
  }
  return <AlertCircle size={18} strokeWidth={1.9} aria-hidden />;
}

export function GenesisLoginDialog() {
  const { t } = useTranslation();
  const open = useGenesisAuthStore((s) => s.loginDialogOpen);
  const tab = useGenesisAuthStore((s) => s.loginDialogTab);
  const setTab = useGenesisAuthStore((s) => s.setLoginDialogTab);
  const close = useGenesisAuthStore((s) => s.closeLoginDialog);
  const authenticated = useGenesisAuthStore((s) => s.authenticated);
  const session = useGenesisAuthStore((s) => s.session);
  const config = useGenesisAuthStore((s) => s.config);
  const error = useGenesisAuthStore((s) => s.error);
  const loginPhase = useGenesisAuthStore((s) => s.loginPhase);
  const activeAuthorizeUrl = useGenesisAuthStore((s) => s.activeAuthorizeUrl);
  const popupBlocked = useGenesisAuthStore((s) => s.popupBlocked);
  const probeLoading = useGenesisAuthStore((s) => s.probeLoading);
  const probeResult = useGenesisAuthStore((s) => s.probeResult);
  const configSaving = useGenesisAuthStore((s) => s.configSaving);
  const startLogin = useGenesisAuthStore((s) => s.startLogin);
  const reopenAuthorizeUrl = useGenesisAuthStore((s) => s.reopenAuthorizeUrl);
  const cancelLogin = useGenesisAuthStore((s) => s.cancelLogin);
  const saveConfig = useGenesisAuthStore((s) => s.saveConfig);
  const probeConnectivity = useGenesisAuthStore((s) => s.probeConnectivity);

  const [authIssuer, setAuthIssuer] = useState('');
  const [platformBaseUrl, setPlatformBaseUrl] = useState('');
  const [assistantWebUrl, setAssistantWebUrl] = useState('');
  const [studioWebUrl, setStudioWebUrl] = useState('');
  const [clientId, setClientId] = useState('');
  const [scopes, setScopes] = useState('');
  const [redirectUri, setRedirectUri] = useState('');
  const [copiedRedirect, setCopiedRedirect] = useState(false);
  const [savedNotice, setSavedNotice] = useState(false);
  const [detailExpanded, setDetailExpanded] = useState(false);

  useEffect(() => {
    if (!config) return;
    setAuthIssuer(config.auth_issuer);
    setPlatformBaseUrl(config.platform_base_url);
    setAssistantWebUrl(config.assistant_web_url);
    setStudioWebUrl(config.studio_web_url);
    setClientId(config.client_id);
    setScopes(config.scopes);
    setRedirectUri(config.redirect_uri);
  }, [config, open]);

  useEffect(() => {
    setDetailExpanded(false);
  }, [error]);

  useEffect(() => {
    if (!open) return undefined;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') close();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, close]);

  if (!open || typeof document === 'undefined') return null;

  const effectiveRedirect =
    redirectUri.trim() || config?.effective_redirect_uri || `${window.location.origin}/api/genesis/auth/callback`;

  const handleCopyRedirect = async () => {
    try {
      await navigator.clipboard.writeText(effectiveRedirect);
      setCopiedRedirect(true);
      window.setTimeout(() => setCopiedRedirect(false), 1800);
    } catch {
      // Clipboard may be unavailable in restricted contexts.
    }
  };

  const handleSaveConfig = async (event: React.FormEvent) => {
    event.preventDefault();
    setSavedNotice(false);
    const ok = await saveConfig({
      auth_issuer: authIssuer,
      platform_base_url: platformBaseUrl,
      assistant_web_url: assistantWebUrl,
      studio_web_url: studioWebUrl,
      client_id: clientId,
      scopes,
      redirect_uri: redirectUri,
    });
    if (ok) {
      setSavedNotice(true);
      window.setTimeout(() => setSavedNotice(false), 2200);
    }
  };

  const handleProbe = () => {
    void probeConnectivity({
      auth_issuer: authIssuer || config?.auth_issuer,
      platform_base_url: platformBaseUrl || config?.platform_base_url,
      client_id: clientId || config?.client_id,
    });
  };

  const renderErrorCard = (err: GenesisAuthErrorInfo) => {
    const tone = getErrorTone(err.code);
    const isRedirectIssue = err.code === 'INVALID_CLIENT_OR_REDIRECT';
    const isUnreachable =
      err.code === 'AUTH_UNREACHABLE' ||
      err.code === 'AUTH_TIMEOUT' ||
      err.code === 'DISCOVERY_FAILED' ||
      err.code === 'AUTH_SERVER_ERROR';

    return (
      <div
        className={`genesis-auth-error genesis-auth-error--${tone}`}
        role="alert"
        data-testid="genesis-auth-error"
        data-error-code={err.code}
      >
        <div className="genesis-auth-error__head">
          <span className="genesis-auth-error__icon">{renderErrorIcon(err.code)}</span>
          <div className="genesis-auth-error__copy">
            <div className="genesis-auth-error__title">{err.message}</div>
            {err.hint ? <p className="genesis-auth-error__hint">{err.hint}</p> : null}
          </div>
        </div>

        <div className="genesis-auth-error__actions">
          {tab === 'login' ? (
            <button
              type="button"
              className="genesis-auth-chip-btn genesis-auth-chip-btn--primary"
              onClick={() => void startLogin()}
            >
              <RefreshCw size={13} aria-hidden />
              <span>{t('genesis.auth.retry')}</span>
            </button>
          ) : null}
          {isRedirectIssue ? (
            <button type="button" className="genesis-auth-chip-btn" onClick={() => void handleCopyRedirect()}>
              {copiedRedirect ? <Check size={13} aria-hidden /> : <Copy size={13} aria-hidden />}
              <span>{copiedRedirect ? t('genesis.auth.copied') : t('genesis.auth.copyCallback')}</span>
            </button>
          ) : null}
          {(isUnreachable || isRedirectIssue) && tab === 'login' ? (
            <button type="button" className="genesis-auth-chip-btn" onClick={() => setTab('config')}>
              <ServerCog size={13} aria-hidden />
              <span>{t('genesis.auth.checkConfig')}</span>
            </button>
          ) : null}
          {isUnreachable ? (
            <button
              type="button"
              className="genesis-auth-chip-btn"
              onClick={handleProbe}
              disabled={probeLoading}
            >
              {probeLoading ? <Loader2 size={13} className="genesis-auth-spin" aria-hidden /> : <Activity size={13} aria-hidden />}
              <span>{t('genesis.auth.probeNow')}</span>
            </button>
          ) : null}
        </div>

        {err.detail ? (
          <div className="genesis-auth-error__detail-wrap">
            <button
              type="button"
              className="genesis-auth-error__detail-toggle"
              onClick={() => setDetailExpanded((prev) => !prev)}
            >
              <span>{t('genesis.auth.diagnosticDetail')}</span>
              <ChevronDown
                size={13}
                className={detailExpanded ? 'genesis-auth-chevron--open' : ''}
                aria-hidden
              />
            </button>
            {detailExpanded ? <code className="genesis-auth-error__detail">{err.detail}</code> : null}
          </div>
        ) : null}
      </div>
    );
  };

  return createPortal(
    <div
      className="genesis-auth-backdrop"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) close();
      }}
    >
      <section
        className="genesis-auth-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="genesis-auth-dialog-title"
        data-testid="genesis-login-dialog"
      >
        <header className="genesis-auth-dialog__header">
          <div className="genesis-auth-dialog__brand">
            <img src={GENESIS_LOGO_URL} alt="" width={36} height={36} className="genesis-auth-dialog__logo" />
            <div>
              <h2 id="genesis-auth-dialog-title" className="genesis-auth-dialog__title">
                {authenticated ? t('genesis.auth.accountTitle') : t('genesis.auth.dialogTitle')}
              </h2>
              <p className="genesis-auth-dialog__subtitle">{t('genesis.auth.dialogSubtitle')}</p>
            </div>
          </div>
          <button
            type="button"
            className="genesis-auth-dialog__close"
            onClick={close}
            aria-label={t('common.close')}
          >
            <X size={18} aria-hidden />
          </button>
        </header>

        <div className="genesis-auth-tabs" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'login'}
            className={`genesis-auth-tab${tab === 'login' ? ' genesis-auth-tab--active' : ''}`}
            onClick={() => setTab('login')}
          >
            <ShieldCheck size={15} aria-hidden />
            <span>{t('genesis.auth.tabAccount')}</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'config'}
            className={`genesis-auth-tab${tab === 'config' ? ' genesis-auth-tab--active' : ''}`}
            onClick={() => setTab('config')}
          >
            <ServerCog size={15} aria-hidden />
            <span>{t('genesis.auth.tabServerConfig')}</span>
          </button>
        </div>

        <div className="genesis-auth-dialog__body">
          {error ? renderErrorCard(error) : null}

          {probeResult ? (
            <div className="genesis-auth-probe-box" data-testid="genesis-auth-probe-result">
              <div className="genesis-auth-probe-row">
                <span className={`genesis-auth-dot ${probeResult.auth.ok ? 'genesis-auth-dot--ok' : 'genesis-auth-dot--err'}`} />
                <span className="genesis-auth-probe-label">{t('genesis.auth.probeAuthLabel')}</span>
                <span className="genesis-auth-probe-msg">
                  {probeResult.auth.ok
                    ? `${probeResult.auth.message ?? t('genesis.auth.probeOk')} (${probeResult.auth.latency_ms ?? 0}ms)`
                    : (probeResult.auth.error?.message ?? t('genesis.auth.probeFailed'))}
                </span>
              </div>
              <div className="genesis-auth-probe-row">
                <span
                  className={`genesis-auth-dot ${
                    probeResult.platform.ok
                      ? 'genesis-auth-dot--ok'
                      : probeResult.platform.skipped
                        ? 'genesis-auth-dot--muted'
                        : 'genesis-auth-dot--warn'
                  }`}
                />
                <span className="genesis-auth-probe-label">{t('genesis.auth.probePlatformLabel')}</span>
                <span className="genesis-auth-probe-msg">
                  {probeResult.platform.message}
                  {probeResult.platform.latency_ms !== undefined ? ` (${probeResult.platform.latency_ms}ms)` : ''}
                </span>
              </div>
            </div>
          ) : null}

          {tab === 'login' ? (
            <div className="genesis-auth-login-pane">
              {authenticated && session ? (
                <div className="genesis-auth-signed-in-box">
                  <CheckCircle2 size={20} className="genesis-auth-signed-in-icon" aria-hidden />
                  <div>
                    <div className="genesis-auth-signed-in-name">{session.user.display_name}</div>
                    <div className="genesis-auth-signed-in-meta">
                      {session.user.email || session.user.username || session.issuer}
                    </div>
                  </div>
                </div>
              ) : null}

              {loginPhase === 'waiting' ? (
                <div className="genesis-auth-waiting-card" data-testid="genesis-auth-waiting">
                  <div className="genesis-auth-waiting-card__head">
                    <Loader2 size={20} className="genesis-auth-spin genesis-auth-waiting-card__spinner" aria-hidden />
                    <div>
                      <div className="genesis-auth-waiting-card__title">{t('genesis.auth.waitingTitle')}</div>
                      <p className="genesis-auth-waiting-card__desc">
                        {popupBlocked ? t('genesis.auth.popupBlockedHint') : t('genesis.auth.waitingDesc')}
                      </p>
                    </div>
                  </div>
                  <div className="genesis-auth-waiting-card__actions">
                    {activeAuthorizeUrl ? (
                      <button
                        type="button"
                        className="genesis-auth-btn genesis-auth-btn--primary"
                        onClick={reopenAuthorizeUrl}
                      >
                        <ExternalLink size={15} aria-hidden />
                        <span>{t('genesis.auth.reopenBrowser')}</span>
                      </button>
                    ) : null}
                    <button
                      type="button"
                      className="genesis-auth-btn genesis-auth-btn--ghost"
                      onClick={() => void cancelLogin()}
                    >
                      {t('genesis.auth.cancelLogin')}
                    </button>
                  </div>
                </div>
              ) : (
                <>
                  <ul className="genesis-auth-benefits">
                    <li>{t('genesis.auth.benefitModels')}</li>
                    <li>{t('genesis.auth.benefitSkills')}</li>
                    <li>{t('genesis.auth.benefitAssistant')}</li>
                  </ul>

                  <div className="genesis-auth-primary-actions">
                    <button
                      type="button"
                      className="genesis-auth-btn genesis-auth-btn--primary genesis-auth-btn--full"
                      disabled={loginPhase === 'starting'}
                      onClick={() => void startLogin()}
                      data-testid="genesis-auth-start-btn"
                    >
                      {loginPhase === 'starting' ? (
                        <Loader2 size={16} className="genesis-auth-spin" aria-hidden />
                      ) : (
                        <ExternalLink size={16} aria-hidden />
                      )}
                      <span>
                        {loginPhase === 'starting'
                          ? t('genesis.auth.connectingAuth')
                          : authenticated
                            ? t('genesis.auth.switchAccount')
                            : t('genesis.auth.loginWithBrowser')}
                      </span>
                    </button>
                  </div>
                </>
              )}

              <div className="genesis-auth-footer-note">
                <span>{t('genesis.auth.offlineSafeNote')}</span>
                <button type="button" className="genesis-auth-link-btn" onClick={() => setTab('config')}>
                  {t('genesis.auth.configureEndpoint')}
                </button>
              </div>
            </div>
          ) : (
            <form className="genesis-auth-config-form" onSubmit={handleSaveConfig}>
              <label className="genesis-auth-field">
                <span>{t('genesis.auth.fieldAuthIssuer')}</span>
                <input
                  type="url"
                  value={authIssuer}
                  onChange={(e) => setAuthIssuer(e.target.value)}
                  placeholder="http://127.0.0.1:9100/genesis-auth"
                  required
                />
              </label>
              <label className="genesis-auth-field">
                <span>{t('genesis.auth.fieldPlatformUrl')}</span>
                <input
                  type="url"
                  value={platformBaseUrl}
                  onChange={(e) => setPlatformBaseUrl(e.target.value)}
                  placeholder="http://127.0.0.1:8200"
                />
              </label>
              <div className="genesis-auth-field-grid">
                <label className="genesis-auth-field">
                  <span>{t('genesis.auth.fieldAssistantUrl')}</span>
                  <input
                    type="url"
                    value={assistantWebUrl}
                    onChange={(e) => setAssistantWebUrl(e.target.value)}
                    placeholder="http://127.0.0.1:8101/genesis-assistant"
                  />
                </label>
                <label className="genesis-auth-field">
                  <span>{t('genesis.auth.fieldStudioUrl')}</span>
                  <input
                    type="url"
                    value={studioWebUrl}
                    onChange={(e) => setStudioWebUrl(e.target.value)}
                    placeholder="http://127.0.0.1:8100/genesis-studio"
                  />
                </label>
              </div>
              <div className="genesis-auth-field-grid">
                <label className="genesis-auth-field">
                  <span>{t('genesis.auth.fieldClientId')}</span>
                  <input
                    type="text"
                    value={clientId}
                    onChange={(e) => setClientId(e.target.value)}
                    placeholder="genesis-workpal-native"
                    required
                  />
                </label>
                <label className="genesis-auth-field">
                  <span>{t('genesis.auth.fieldScopes')}</span>
                  <input
                    type="text"
                    value={scopes}
                    onChange={(e) => setScopes(e.target.value)}
                    placeholder="openid profile offline_access"
                    required
                  />
                </label>
              </div>
              <label className="genesis-auth-field">
                <span>{t('genesis.auth.fieldCustomRedirect')}</span>
                <input
                  type="url"
                  value={redirectUri}
                  onChange={(e) => setRedirectUri(e.target.value)}
                  placeholder={t('genesis.auth.fieldCustomRedirectPlaceholder')}
                />
              </label>

              <div className="genesis-auth-callback-box">
                <div className="genesis-auth-callback-box__label">{t('genesis.auth.effectiveCallbackLabel')}</div>
                <div className="genesis-auth-callback-box__row">
                  <code>{effectiveRedirect}</code>
                  <button type="button" className="genesis-auth-chip-btn" onClick={() => void handleCopyRedirect()}>
                    {copiedRedirect ? <Check size={13} aria-hidden /> : <Copy size={13} aria-hidden />}
                    <span>{copiedRedirect ? t('genesis.auth.copied') : t('genesis.auth.copy')}</span>
                  </button>
                </div>
              </div>

              <div className="genesis-auth-config-actions">
                <button
                  type="button"
                  className="genesis-auth-btn genesis-auth-btn--ghost"
                  onClick={handleProbe}
                  disabled={probeLoading}
                >
                  {probeLoading ? <Loader2 size={14} className="genesis-auth-spin" aria-hidden /> : <Activity size={14} aria-hidden />}
                  <span>{t('genesis.auth.probeNow')}</span>
                </button>
                <button
                  type="submit"
                  className="genesis-auth-btn genesis-auth-btn--primary"
                  disabled={configSaving}
                >
                  {configSaving ? <Loader2 size={14} className="genesis-auth-spin" aria-hidden /> : null}
                  <span>{savedNotice ? t('genesis.auth.configSaved') : t('genesis.auth.saveConfig')}</span>
                </button>
              </div>
            </form>
          )}
        </div>
      </section>
    </div>,
    document.body,
  );
}
