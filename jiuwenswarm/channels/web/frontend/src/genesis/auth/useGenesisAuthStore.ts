import { create } from 'zustand';
import {
  cancelGenesisLogin,
  fetchGenesisAuthStatus,
  logoutGenesisSession,
  pollGenesisLogin,
  probeGenesisAuthConnectivity,
  refreshGenesisSession,
  startGenesisLogin,
  toGenesisAuthError,
  updateGenesisAuthConfig,
  type GenesisAuthConfig,
  type GenesisAuthErrorInfo,
  type GenesisAuthSessionStatus,
  type GenesisProbeResult,
  type GenesisSessionSummary,
} from './genesisAuthApi';
import { useGenesisModelsStore } from '../models/useGenesisModelsStore';
import { useGenesisSkillsStore } from '../skills/useGenesisSkillsStore';

export type GenesisLoginPhase = 'idle' | 'starting' | 'waiting' | 'error';
export type GenesisLoginDialogTab = 'login' | 'config';

interface GenesisAuthStoreState {
  initialized: boolean;
  loading: boolean;
  authenticated: boolean;
  status: GenesisAuthSessionStatus;
  session: GenesisSessionSummary | null;
  config: GenesisAuthConfig | null;
  error: GenesisAuthErrorInfo | null;
  loginDialogOpen: boolean;
  loginDialogTab: GenesisLoginDialogTab;
  loginPhase: GenesisLoginPhase;
  activeFlowId: string | null;
  activeAuthorizeUrl: string | null;
  popupBlocked: boolean;
  probeLoading: boolean;
  probeResult: GenesisProbeResult | null;
  configSaving: boolean;
  refreshing: boolean;
  loggingOut: boolean;

  initialize: () => Promise<void>;
  refreshStatus: (silent?: boolean) => Promise<void>;
  openLoginDialog: (tab?: GenesisLoginDialogTab) => void;
  closeLoginDialog: () => void;
  setLoginDialogTab: (tab: GenesisLoginDialogTab) => void;
  clearError: () => void;
  startLogin: () => Promise<void>;
  reopenAuthorizeUrl: () => void;
  cancelLogin: () => Promise<void>;
  refreshSession: (force?: boolean, silent?: boolean) => Promise<boolean>;
  logout: (unified?: boolean) => Promise<void>;
  saveConfig: (updates: Partial<Omit<GenesisAuthConfig, 'effective_redirect_uri'>>) => Promise<boolean>;
  probeConnectivity: (
    overrides?: Partial<Pick<GenesisAuthConfig, 'auth_issuer' | 'platform_base_url' | 'client_id'>>,
  ) => Promise<GenesisProbeResult | null>;
}

let pollTimer: number | null = null;
let keepaliveTimer: number | null = null;
let messageListenerAttached = false;
let keepaliveListenersAttached = false;
let initPromise: Promise<void> | null = null;
let inFlightRefreshPromise: Promise<boolean> | null = null;

function stopPolling() {
  if (pollTimer !== null) {
    window.clearInterval(pollTimer);
    pollTimer = null;
  }
}

function stopKeepalive() {
  if (keepaliveTimer !== null) {
    window.clearTimeout(keepaliveTimer);
    keepaliveTimer = null;
  }
}

function openExternalAuthUrl(url: string): boolean {
  try {
    const popup = window.open(url, '_blank', 'noopener=no,noreferrer=no');
    if (popup && !popup.closed) {
      try {
        popup.focus();
      } catch {
        // Ignore focus restriction in embedded webviews.
      }
      return true;
    }
  } catch {
    // Fall through to popupBlocked handling.
  }
  return false;
}

export const useGenesisAuthStore = create<GenesisAuthStoreState>((set, get) => {
  let sessionGeneration = 0;

  const handlePollTick = async () => {
    const flowId = get().activeFlowId;
    if (!flowId) {
      stopPolling();
      return;
    }
    try {
      const result = await pollGenesisLogin(flowId);
      if (get().activeFlowId !== flowId) return;

      if (result.status === 'completed') {
        stopPolling();
        sessionGeneration += 1;
        inFlightRefreshPromise = null;
        useGenesisModelsStore.getState().clear();
        useGenesisSkillsStore.getState().clear();
        set({ refreshing: false, loading: false });
        await get().refreshStatus(true);
        if (get().activeFlowId !== flowId) return;
        void useGenesisModelsStore.getState().syncCatalog();
        void useGenesisSkillsStore.getState().fetchCatalog({ forceRefresh: true });
        void useGenesisSkillsStore.getState().fetchInstalledStatus();
        set({
          loginPhase: 'idle',
          activeFlowId: null,
          activeAuthorizeUrl: null,
          popupBlocked: false,
          error: null,
          loginDialogOpen: false,
        });
        return;
      }

      if (result.status === 'cancelled' || result.status === 'error' || result.status === 'expired') {
        stopPolling();
        set({
          loginPhase: 'error',
          activeFlowId: null,
          activeAuthorizeUrl: null,
          popupBlocked: false,
          error: result.error ?? {
            code: 'LOGIN_FAILED',
            message: '未能完成启元 AI 登录',
            hint: '请重新点击登录按钮重试。',
            recoverable: true,
          },
        });
      }
    } catch (err) {
      // Transient polling hiccups should not cancel an active browser login;
      // keep waiting unless the user cancels or the flow expires.
      const info = toGenesisAuthError(err);
      if (info.code === 'LOCAL_SERVICE_UNAVAILABLE') {
        set({ error: info });
      }
    }
  };

  const scheduleKeepalive = (
    authenticated: boolean,
    status: GenesisAuthSessionStatus,
    session: GenesisSessionSummary | null,
  ) => {
    stopKeepalive();
    if (typeof window === 'undefined' || !authenticated || !session || !session.has_refresh_token) {
      return;
    }
    let delayMs: number;
    if (status === 'needs_refresh') {
      delayMs = 300;
    } else if (session.expires_at > 0) {
      const remainingSeconds = Math.max(0, session.expires_at - Date.now() / 1000);
      const leadSeconds = Math.min(300, Math.max(30, Math.floor(remainingSeconds * 0.2)));
      delayMs = Math.max(15_000, Math.min(45 * 60 * 1000, (remainingSeconds - leadSeconds) * 1000));
    } else if (session.expires_in !== null && session.expires_in > 0) {
      const leadSeconds = Math.min(300, Math.max(30, Math.floor(session.expires_in * 0.2)));
      delayMs = Math.max(15_000, Math.min(45 * 60 * 1000, (session.expires_in - leadSeconds) * 1000));
    } else {
      return;
    }
    keepaliveTimer = window.setTimeout(() => {
      const state = get();
      if (!state.authenticated || !state.session?.has_refresh_token) return;
      void state.refreshSession(false, true);
    }, delayMs);
  };

  const attachKeepaliveListeners = () => {
    if (keepaliveListenersAttached || typeof window === 'undefined' || typeof document === 'undefined') return;
    keepaliveListenersAttached = true;
    const maybeRenewOnResume = () => {
      if (document.visibilityState === 'hidden') return;
      const state = get();
      if (!state.authenticated || !state.session?.has_refresh_token || state.refreshing) return;
      const remainingSeconds =
        state.session.expires_at > 0 ? state.session.expires_at - Date.now() / 1000 : null;
      if (state.status === 'needs_refresh' || (remainingSeconds !== null && remainingSeconds < 600)) {
        void state.refreshSession(false, true);
      }
    };
    document.addEventListener('visibilitychange', maybeRenewOnResume);
    window.addEventListener('online', maybeRenewOnResume);
  };

  const attachMessageListener = () => {
    attachKeepaliveListeners();
    if (messageListenerAttached || typeof window === 'undefined') return;
    messageListenerAttached = true;
    window.addEventListener('message', (event: MessageEvent) => {
      const data = event.data;
      if (
        data &&
        typeof data === 'object' &&
        (data as { type?: unknown }).type === 'genesis-auth-callback'
      ) {
        if (get().activeFlowId) {
          void handlePollTick();
        } else {
          void get().refreshStatus(true);
        }
      }
    });
  };

  return {
    initialized: false,
    loading: false,
    authenticated: false,
    status: 'signed_out',
    session: null,
    config: null,
    error: null,
    loginDialogOpen: false,
    loginDialogTab: 'login',
    loginPhase: 'idle',
    activeFlowId: null,
    activeAuthorizeUrl: null,
    popupBlocked: false,
    probeLoading: false,
    probeResult: null,
    configSaving: false,
    refreshing: false,
    loggingOut: false,

    initialize: async () => {
      attachMessageListener();
      if (get().initialized) return;
      if (!initPromise) {
        initPromise = get()
          .refreshStatus(true)
          .finally(() => {
            set({ initialized: true });
            initPromise = null;
          });
      }
      await initPromise;
    },

    refreshStatus: async (silent = false) => {
      if (get().loggingOut) return;
      const generation = sessionGeneration;
      if (!silent) set({ loading: true });
      try {
        const res = await fetchGenesisAuthStatus();
        if (generation !== sessionGeneration) return;
        set({
          authenticated: res.authenticated,
          status: res.status,
          session: res.session,
          config: res.config,
          error: silent ? get().error : res.last_error,
          loading: false,
        });
        scheduleKeepalive(res.authenticated, res.status, res.session);
      } catch (err) {
        if (generation !== sessionGeneration) return;
        // Offline / local-only startup must never disrupt normal WorkPal usage.
        set({
          loading: false,
          error: silent ? get().error : toGenesisAuthError(err),
        });
      }
    },

    openLoginDialog: (tab = 'login') => {
      attachMessageListener();
      set({
        loginDialogOpen: true,
        loginDialogTab: tab,
        probeResult: null,
      });
      if (!get().config) {
        void get().refreshStatus(true);
      }
    },

    closeLoginDialog: () => {
      const flowId = get().activeFlowId;
      if (flowId && get().loginPhase === 'waiting') {
        stopPolling();
        void cancelGenesisLogin(flowId).catch(() => undefined);
      }
      set({
        loginDialogOpen: false,
        loginPhase: 'idle',
        activeFlowId: null,
        activeAuthorizeUrl: null,
        popupBlocked: false,
      });
    },

    setLoginDialogTab: (tab) => {
      set({ loginDialogTab: tab });
    },

    clearError: () => {
      set({ error: null, loginPhase: get().loginPhase === 'error' ? 'idle' : get().loginPhase });
    },

    startLogin: async () => {
      if (get().loggingOut) return;
      const generation = sessionGeneration;
      attachMessageListener();
      stopPolling();
      set({
        loginPhase: 'starting',
        error: null,
        popupBlocked: false,
        activeFlowId: null,
        activeAuthorizeUrl: null,
      });
      try {
        const started = await startGenesisLogin();
        if (generation !== sessionGeneration) {
          void cancelGenesisLogin(started.flow_id).catch(() => undefined);
          return;
        }
        const opened = openExternalAuthUrl(started.authorize_url);
        set({
          loginPhase: 'waiting',
          activeFlowId: started.flow_id,
          activeAuthorizeUrl: started.authorize_url,
          popupBlocked: !opened,
          error: null,
        });
        pollTimer = window.setInterval(() => {
          void handlePollTick();
        }, 1500);
      } catch (err) {
        if (generation !== sessionGeneration) return;
        set({
          loginPhase: 'error',
          error: toGenesisAuthError(err),
          activeFlowId: null,
          activeAuthorizeUrl: null,
          popupBlocked: false,
        });
      }
    },

    reopenAuthorizeUrl: () => {
      const url = get().activeAuthorizeUrl;
      if (!url) return;
      const opened = openExternalAuthUrl(url);
      set({ popupBlocked: !opened });
    },

    cancelLogin: async () => {
      const flowId = get().activeFlowId;
      stopPolling();
      set({
        loginPhase: 'idle',
        activeFlowId: null,
        activeAuthorizeUrl: null,
        popupBlocked: false,
      });
      if (flowId) {
        try {
          await cancelGenesisLogin(flowId);
        } catch {
          // Ignore cancel errors when local flow already expired.
        }
      }
    },

    refreshSession: async (force = false, silent = false) => {
      if (get().loggingOut) return false;
      if (inFlightRefreshPromise && (silent || !force)) {
        return inFlightRefreshPromise;
      }
      const generation = sessionGeneration;
      if (!silent) {
        set({ refreshing: true, error: null });
      }
      const run = (async (): Promise<boolean> => {
        try {
          const res = await refreshGenesisSession(force);
          if (generation !== sessionGeneration) return false;
          set({
            authenticated: res.authenticated,
            status: 'authenticated',
            session: res.session,
            refreshing: false,
            error: null,
          });
          scheduleKeepalive(res.authenticated, 'authenticated', res.session);
          return true;
        } catch (err) {
          if (generation !== sessionGeneration) return false;
          const info = toGenesisAuthError(err);
          if (info.code === 'SESSION_EXPIRED') {
            stopKeepalive();
            useGenesisModelsStore.getState().clear();
            useGenesisSkillsStore.getState().clear();
            set({
              authenticated: false,
              status: 'expired',
              session: null,
              refreshing: false,
              error: info,
            });
          } else {
            set({
              refreshing: false,
              error: silent ? get().error : info,
            });
            // Retry silent keepalive after 60s on transient network hiccups so a temporary
            // auth outage never stops proactive renewal permanently.
            if (silent && get().authenticated && get().session?.has_refresh_token) {
              stopKeepalive();
              keepaliveTimer = window.setTimeout(() => {
                const state = get();
                if (state.authenticated && state.session?.has_refresh_token) {
                  void state.refreshSession(false, true);
                }
              }, 60_000);
            }
          }
          return false;
        }
      })();
      inFlightRefreshPromise = run;
      void run.finally(() => {
        if (inFlightRefreshPromise === run) {
          inFlightRefreshPromise = null;
        }
      });
      return run;
    },

    logout: async (unified = false) => {
      if (get().loggingOut) return;
      sessionGeneration += 1;
      inFlightRefreshPromise = null;
      stopKeepalive();
      stopPolling();
      set({
        loggingOut: true,
        loading: false,
        refreshing: false,
        loginPhase: 'idle',
        activeFlowId: null,
        activeAuthorizeUrl: null,
        popupBlocked: false,
        error: null,
      });
      try {
        const res = await logoutGenesisSession(unified);
        useGenesisModelsStore.getState().clear();
        useGenesisSkillsStore.getState().clear();
        set({
          authenticated: false,
          status: 'signed_out',
          session: null,
          loggingOut: false,
          error: null,
        });
        if (unified && res.logout_url) {
          openExternalAuthUrl(res.logout_url);
        }
      } catch (err) {
        set({
          loggingOut: false,
          error: toGenesisAuthError(err),
        });
        const state = get();
        scheduleKeepalive(state.authenticated, state.status, state.session);
      }
    },

    saveConfig: async (updates) => {
      set({ configSaving: true, error: null });
      try {
        const res = await updateGenesisAuthConfig(updates);
        set({
          config: res.config,
          configSaving: false,
          error: null,
        });
        return true;
      } catch (err) {
        set({
          configSaving: false,
          error: toGenesisAuthError(err),
        });
        return false;
      }
    },

    probeConnectivity: async (overrides) => {
      set({ probeLoading: true });
      try {
        const res = await probeGenesisAuthConnectivity(overrides);
        set({ probeLoading: false, probeResult: res });
        return res;
      } catch (err) {
        set({
          probeLoading: false,
          error: toGenesisAuthError(err),
        });
        return null;
      }
    },
  };
});
