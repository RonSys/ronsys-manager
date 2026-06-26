const API_BASE = '/api'

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      ...options.headers,
    },
    ...options,
  })
  if (res.redirected) {
    window.location.href = res.url
    throw new Error('Redirected')
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail || res.statusText)
  }
  if (res.status === 204) return undefined as T
  return res.json()
}

export const api = {
  // Auth
  login: (email: string, password: string) =>
    request<{ access_token: string; need_2fa: boolean; temp_token?: string }>('/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),
  verify2FA: (code: string, tempToken: string) =>
    request<{ access_token: string }>('/login/2fa', {
      method: 'POST',
      body: JSON.stringify({ code, temp_token: tempToken }),
    }),
  register: (email: string, password: string, name: string) =>
    request('/register', {
      method: 'POST',
      body: JSON.stringify({ email, password, name }),
    }),
  logout: () => request('/logout', { method: 'POST' }),

  // Dashboard
  getDashboard: () => request<{ projects: any[]; stats: any }>('/dashboard'),

  // Containers
  containerAction: (name: string, action: 'start' | 'stop' | 'restart') =>
    request<{ status: string; message: string }>(`/containers/${name}/${action}`, {
      method: 'POST',
    }),
  containerLogs: (name: string) =>
    request<{ name: string; logs: string }>(`/containers/${name}/logs`),

  // Admin
  getAdminData: () => request<{ users: any[]; projects: any[] }>('/admin'),
  toggleAdmin: (userId: number) =>
    request(`/admin/users/${userId}/toggle-admin`, { method: 'POST' }),
  assignProject: (userId: number, projectKey: string) =>
    request('/admin/assign', {
      method: 'POST',
      body: JSON.stringify({ user_id: userId, project_key: projectKey }),
    }),
  revokeProject: (userId: number, projectKey: string) =>
    request('/admin/revoke', {
      method: 'POST',
      body: JSON.stringify({ user_id: userId, project_key: projectKey }),
    }),
  createProject: (data: any) =>
    request('/admin/projects/create', {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  // Projects
  projectAction: (name: string, action: 'start' | 'stop' | 'restart') =>
    request<{ status: string }>(`/projects/${name}/${action}`, {
      method: 'POST',
    }),

  // Whitelist
  getWhitelist: () => request<{ ips: WhitelistIP[] }>('/admin/whitelist/ips'),
  addWhitelist: (ip: string, label: string) =>
    request('/admin/whitelist/add', {
      method: 'POST',
      body: JSON.stringify({ ip, label }),
    }),
  removeWhitelist: (ip: string) =>
    request('/admin/whitelist/remove', {
      method: 'POST',
      body: JSON.stringify({ ip }),
    }),

  // 2FA
  setup2FA: () => request<{ secret: string; uri: string }>('/admin/2fa/setup'),
  verify2FASetup: (code: string) =>
    request('/admin/2fa/verify', {
      method: 'POST',
      body: JSON.stringify({ code }),
    }),
  disable2FA: () =>
    request('/admin/2fa/disable', { method: 'POST' }),

  // Audit
  getAuditLog: () => request<{ logs: AuditLog[] }>('/admin/audit'),
}
