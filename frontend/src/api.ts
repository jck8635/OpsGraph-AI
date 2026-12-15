/// <reference types="vite/client" />

export const apiOrigin = (import.meta.env.VITE_OPSGRAPH_API_URL ?? '').replace(/\/$/, '')
const tokenKey = 'opsgraph-demo-token'

export function apiFetch(path: string, init?: RequestInit) {
  const headers = new Headers(init?.headers)
  if (apiOrigin) {
    const token = sessionStorage.getItem(tokenKey)
    if (token && !headers.has('Authorization')) headers.set('Authorization', 'Bearer ' + token)
  }
  return fetch(apiOrigin + '/api' + path, { ...init, headers })
}

export async function connectDemo(token: string) {
  const response = await apiFetch('/graph', { headers: { Authorization: 'Bearer ' + token } })
  if (response.ok) sessionStorage.setItem(tokenKey, token)
  return response.ok
}

export function hasDemoSession() {
  return Boolean(sessionStorage.getItem(tokenKey))
}

export function clearDemoSession() {
  sessionStorage.removeItem(tokenKey)
}
