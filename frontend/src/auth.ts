import type { AuthSession } from './types';

// v2 -> v3：登录账号从 heima 改成 admin，缓存 key 一起升版，
// 否则浏览器里已登录的旧会话会把「黑马-虎哥」一直显示下去
const STORAGE_KEY = 'insurance-mall-auth-v3';

export const DEFAULT_SESSION: AuthSession = {
  user: {
    id: 1,
    username: 'admin',
    email: 'admin@example.com',
    displayName: 'admin',
  },
};

export function readSession(): AuthSession | null {
  try {
    const value = window.localStorage.getItem(STORAGE_KEY);
    return value ? (JSON.parse(value) as AuthSession) : null;
  } catch {
    window.localStorage.removeItem(STORAGE_KEY);
    return null;
  }
}

export function saveSession(session: AuthSession): void {
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
}

export function clearSession(): void {
  window.localStorage.removeItem(STORAGE_KEY);
}
