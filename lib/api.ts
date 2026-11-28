import { Platform } from 'react-native';

export const API_BASE = (process.env.EXPO_PUBLIC_API_URL ||
  (Platform.OS === 'web' ? '/api/v1' : 'http://10.0.2.2:8000/api/v1')).replace(/\/$/, '');

export class ApiError extends Error {
  constructor(message: string, readonly status: number, readonly detail: Record<string, unknown> = {}) {
    super(message);
  }
}

export async function api<T = any>(path: string, init: RequestInit = {}): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 55_000);
  try {
    const response = await fetch(`${API_BASE}${path}`, { ...init, signal: controller.signal });
    const data = await response.json().catch(() => null);
    if (!response.ok || !data) {
      const detail = data?.detail;
      throw new ApiError(detail?.message || 'The shop server could not complete the request.', response.status, detail);
    }
    return data as T;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    throw new ApiError('Can’t reach the shop server. Check your connection and try again.', 0);
  } finally {
    clearTimeout(timer);
  }
}

function send<T>(method: string, path: string, body: unknown) {
  return api<T>(path, { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
}
export const post = <T = any>(path: string, body: unknown) => send<T>('POST', path, body);
export const patch = <T = any>(path: string, body: unknown) => send<T>('PATCH', path, body);
export const formatINR = (value: number) =>
  new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', minimumFractionDigits: 0, maximumFractionDigits: 2 }).format(value || 0);

export function paise(value: string) {
  const match = /^(\d+)(?:\.(\d{0,2}))?$/.exec(value.trim());
  if (!match) throw new Error('Enter a rupee amount with up to two decimal places.');
  const result = Number(match[1]) * 100 + Number((match[2] || '').padEnd(2, '0'));
  if (!Number.isSafeInteger(result)) throw new Error('Enter a smaller amount.');
  return result;
}

export async function transcribeAudio(uri: string, language: string): Promise<string> {
  const body = new FormData();
  if (Platform.OS === 'web') {
    const blob = await (await fetch(uri)).blob();
    const extension = blob.type.includes('mp4') ? 'm4a' : blob.type.includes('ogg') ? 'ogg' : 'webm';
    body.append('audio', blob, `recording.${extension}`);
  } else {
    body.append('audio', { uri, name: 'recording.m4a', type: 'audio/m4a' } as unknown as Blob);
  }
  body.append('language', language);
  return (await api<{ text: string }>('/voice/transcribe', { method: 'POST', body })).text;
}
