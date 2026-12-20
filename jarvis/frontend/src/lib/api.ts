/**
 * Jarvis OS — Centralized API Client (JWT Bearer + Refresh + Device/API-Key Compat).
 *
 * Never stores or embeds hardcoded secrets. Supports:
 * - JWT access/refresh tokens (`Authorization: Bearer <token>`)
 * - Backward-compatible owner `X-API-Key`
 * - Automatic base URL resolution (local dev, Tauri desktop, production origin)
 * - Automatic token refresh on 401 before emitting `jarvis:unauthorized`
 */

import { Capacitor } from '@capacitor/core';
import { useJarvisStore } from '../store/jarvisStore';

export interface AuthUser {
  id?: number;
  username: string;
  role: string;
  organization_id?: number | null;
}

const ACCESS_TOKEN_KEY = 'JARVIS_ACCESS_TOKEN';
const REFRESH_TOKEN_KEY = 'JARVIS_REFRESH_TOKEN';
const USER_KEY = 'JARVIS_AUTH_USER';
const API_KEY_STORAGE = 'JARVIS_API_KEY';

export function getAccessToken(): string {
  try {
    return localStorage.getItem(ACCESS_TOKEN_KEY)?.trim() || '';
  } catch {
    return '';
  }
}

export function getRefreshToken(): string {
  try {
    return localStorage.getItem(REFRESH_TOKEN_KEY)?.trim() || '';
  } catch {
    return '';
  }
}

export function getApiKey(): string {
  try {
    const stored = localStorage.getItem(API_KEY_STORAGE)?.trim();
    if (stored) return stored;
  } catch {
    // ignore storage errors
  }
  return '';
}

export function getCurrentUser(): AuthUser | null {
  try {
    const raw = localStorage.getItem(USER_KEY);
    return raw ? (JSON.parse(raw) as AuthUser) : null;
  } catch {
    return null;
  }
}

export function isAuthenticated(): boolean {
  return Boolean(getAccessToken() || getApiKey());
}

export function setAuthSession(tokens: {
  access_token: string;
  refresh_token?: string;
  user?: AuthUser;
}): void {
  try {
    localStorage.setItem(ACCESS_TOKEN_KEY, tokens.access_token);
    if (tokens.refresh_token) {
      localStorage.setItem(REFRESH_TOKEN_KEY, tokens.refresh_token);
    }
    if (tokens.user) {
      localStorage.setItem(USER_KEY, JSON.stringify(tokens.user));
    }
  } catch {
    // ignore
  }
}

export function clearAuthSession(): void {
  try {
    localStorage.removeItem(ACCESS_TOKEN_KEY);
    localStorage.removeItem(REFRESH_TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
    localStorage.removeItem(API_KEY_STORAGE);
  } catch {
    // ignore
  }
}

export async function getWebSocketTicket(audience: string): Promise<string | null> {
  const result = await apiFetch<{ ticket: string }>('/api/auth/ws-ticket', {
    method: 'POST',
    body: JSON.stringify({ audience }),
  });
  return result.ok ? result.data.ticket : null;
}

export function nativeOrigin(value: string): string {
  try {
    const url = new URL(value.trim());
    if (url.protocol !== 'https:' || url.username || url.password || url.search || url.hash ||
        url.pathname !== '/' || url.origin === window.location.origin) return '';
    return url.origin;
  } catch {
    return '';
  }
}

export function configuredNativeOrigin(): string {
  const saved = nativeOrigin(localStorage.getItem('JARVIS_BACKEND_URL') || '');
  if (saved) return saved;
  for (const candidate of (import.meta.env.VITE_API_BASE_URL || '').split(',')) {
    const resolved = nativeOrigin(candidate);
    if (resolved) return resolved;
  }
  return '';
}

let activeBaseUrl: string | null = null;
let isResolving = false;
let resolveQueue: ((url: string) => void)[] = [];

export function resetBaseUrlCache(): void {
  activeBaseUrl = null;
}

export async function getBaseUrl(forceRefresh = false): Promise<string> {
  if (Capacitor.isNativePlatform()) {
    const origin = configuredNativeOrigin();
    if (!origin) throw new Error('Set the HTTPS backend address before signing in.');
    return origin;
  }
  if (activeBaseUrl !== null && !forceRefresh) {
    return activeBaseUrl;
  }
  if (isResolving) {
    return new Promise((resolve) => resolveQueue.push(resolve));
  }

  isResolving = true;

  const isTauri =
    typeof window !== 'undefined' &&
    ('__TAURI_INTERNALS__' in window ||
      '__TAURI__' in window ||
      window.location.protocol.startsWith('tauri') ||
      window.location.protocol === 'file:');

  const isLocalHost =
    typeof window !== 'undefined' &&
    (window.location.hostname === 'localhost' ||
      window.location.hostname === '127.0.0.1' ||
      window.location.hostname === '0.0.0.0');

  const customUrl =
    typeof localStorage !== 'undefined'
      ? localStorage.getItem('JARVIS_BACKEND_URL')?.trim()
      : null;
  const envStr = import.meta.env.VITE_API_BASE_URL || '';
  const envUrls = envStr
    .split(',')
    .map((u: string) => u.trim())
    .filter(Boolean);

  const candidateUrls: string[] = [];
  if (customUrl) candidateUrls.push(customUrl);
  if (isTauri || isLocalHost) {
    if (!candidateUrls.includes('http://127.0.0.1:8000')) candidateUrls.push('http://127.0.0.1:8000');
    if (!candidateUrls.includes('http://localhost:8000')) candidateUrls.push('http://localhost:8000');
    if (!isTauri && !candidateUrls.includes('')) candidateUrls.push('');
  }
  for (const u of envUrls) {
    if (!candidateUrls.includes(u)) candidateUrls.push(u);
  }
  if (!isTauri && !candidateUrls.includes('')) candidateUrls.push('');
  if (isTauri && !candidateUrls.includes('http://127.0.0.1:8000')) {
    candidateUrls.push('http://127.0.0.1:8000');
  }

  let found: string | null = null;
  for (const url of customUrl ? [customUrl] : candidateUrls) {
    try {
      const pingUrl = url ? `${url}/api/health` : '/api/health';
      const res = await fetch(pingUrl, { signal: AbortSignal.timeout(3500) });
      if (res.ok) {
        found = url;
        break;
      }
    } catch {
      continue;
    }
  }

  if (found === null && customUrl) found = customUrl;
  if (found === null) {
    found = isTauri
      ? candidateUrls.find((u) => u.startsWith('https://')) || 'http://127.0.0.1:8000'
      : candidateUrls.includes('')
        ? ''
        : candidateUrls[0] || 'http://127.0.0.1:8000';
  }

  activeBaseUrl = found;
  isResolving = false;
  resolveQueue.forEach((resolve) => resolve(found as string));
  resolveQueue = [];

  return activeBaseUrl || '';
}

export async function checkBackendHealth(): Promise<boolean> {
  try {
    const base = await getBaseUrl(true);
    const res = await fetch(`${base}/api/health`, {
      signal: AbortSignal.timeout(3000),
    });
    return res.ok;
  } catch {
    return false;
  }
}

export interface ApiError {
  ok: false;
  status: number;
  detail: string;
}

export interface ApiOk<T> {
  ok: true;
  data: T;
}

export type ApiResult<T> = ApiOk<T> | ApiError;

async function tryRefreshAccessToken(base: string): Promise<boolean> {
  const refresh = getRefreshToken();
  if (!refresh) return false;
  try {
    const res = await fetch(`${base}/api/auth/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refresh }),
    });
    if (!res.ok) return false;
    const data = await res.json();
    if (data?.access_token) {
      setAuthSession({
        access_token: data.access_token,
        refresh_token: data.refresh_token || refresh,
        user: data.user || getCurrentUser() || undefined,
      });
      return true;
    }
  } catch {
    return false;
  }
  return false;
}

export async function apiFetch<T = any>(
  path: string,
  options: RequestInit = {},
  isRetry = false,
): Promise<ApiResult<T>> {
  const base = await getBaseUrl();
  const url = `${base}${path}`;

  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string> | undefined),
  };

  const token = getAccessToken();
  const apiKey = getApiKey();
  if (token && !headers['Authorization']) {
    headers['Authorization'] = `Bearer ${token}`;
  } else if (apiKey && !headers['X-API-Key']) {
    headers['X-API-Key'] = apiKey;
  }

  if (options.body && !(options.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }

  try {
    const res = await fetch(url, { ...options, headers });
    useJarvisStore.getState().setBackendConnected(true);

    if (!res.ok) {
      const invalidSession = res.status === 401 ||
        (res.status === 403 && res.headers.get('WWW-Authenticate') === 'Bearer');
      if (invalidSession && path !== '/api/auth/refresh') {
        if (!isRetry && token && (await tryRefreshAccessToken(base))) {
          return apiFetch<T>(path, options, true);
        }
        if (token || apiKey) {
          clearAuthSession();
          if (typeof window !== 'undefined') {
            window.dispatchEvent(new CustomEvent('jarvis:unauthorized'));
          }
        }
      }

      let detail = '';
      try {
        const body = await res.json();
        if (Array.isArray(body.detail)) {
          detail = body.detail.map((e: any) => e.msg || JSON.stringify(e)).join('; ');
        } else {
          detail = body.detail || body.message || res.statusText;
        }
      } catch {
        detail = res.statusText;
      }

      if (res.status >= 500) {
        useJarvisStore.getState().addLog({
          message: `API ${res.status} on ${path}: ${detail}`,
          type: 'error',
        });
      }

      return { ok: false, status: res.status, detail };
    }

    if (res.status === 204) {
      return { ok: true, data: undefined as unknown as T };
    }

    const data: T = await res.json();
    return { ok: true, data };
  } catch (err: any) {
    const method = (options.method || 'GET').toUpperCase();
    if (!isRetry && !options.signal?.aborted && ['GET', 'HEAD'].includes(method)) {
      return apiFetch<T>(path, options, true);
    }

    if (options.signal?.aborted) return { ok: false, status: 0, detail: 'Request cancelled' };
    useJarvisStore.getState().setBackendConnected(false);
    const rawDetail = err?.message || 'Backend unreachable';
    const detail =
      rawDetail === 'Failed to fetch'
        ? `Failed to fetch (${method} ${url} — connection dropped, timed out, or blocked)`
        : rawDetail;
    useJarvisStore.getState().addLog({
      message: `Backend connection failed: ${detail}`,
      type: 'error',
    });

    return { ok: false, status: 0, detail };
  }
}

export const api = {
  get: <T = any>(path: string, opts?: RequestInit) =>
    apiFetch<T>(path, { method: 'GET', ...opts }),

  post: <T = any>(path: string, body?: any, opts?: RequestInit) =>
    apiFetch<T>(path, {
      method: 'POST',
      body: body !== undefined ? JSON.stringify(body) : undefined,
      ...opts,
    }),

  put: <T = any>(path: string, body?: any, opts?: RequestInit) =>
    apiFetch<T>(path, {
      method: 'PUT',
      body: body !== undefined ? JSON.stringify(body) : undefined,
      ...opts,
    }),

  patch: <T = any>(path: string, body?: any, opts?: RequestInit) =>
    apiFetch<T>(path, {
      method: 'PATCH',
      body: body !== undefined ? JSON.stringify(body) : undefined,
      ...opts,
    }),

  delete: <T = any>(path: string, opts?: RequestInit) =>
    apiFetch<T>(path, { method: 'DELETE', ...opts }),
};
