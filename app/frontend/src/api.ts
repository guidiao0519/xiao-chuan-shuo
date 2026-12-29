import type {
  AdminSummary,
  AccountCreated,
  CardData,
  Difficulty,
  GameResponse,
  GameState,
  PagedAdminUsers,
  PagedAdminVisits,
  RankingResponse,
  UserProfile,
} from './types'

async function parse<T>(response: Response): Promise<T> {
  if (response.ok) return response.status === 204 ? (undefined as T) : response.json()
  const body = await response.json().catch(() => ({}))
  const error = new Error(body.message || body.detail || '操作失败') as Error & { code?: string; details?: Record<string, unknown>; status?: number }
  error.code = body.error
  error.details = body.details
  error.status = response.status
  throw error
}
export const api = {
  me: (signal?: AbortSignal) => fetch('/api/me', { signal }).then(parse<UserProfile>),
  createGuestSession: (nickname: string) => fetch('/api/session/guest', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ nickname }),
  }).then(parse<UserProfile>),
  registerAccount: (loginName: string, password: string, nickname: string) => fetch('/api/accounts', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ loginName, password, nickname }),
  }).then(parse<AccountCreated>),
  upgradeAccount: (loginName: string, password: string) => fetch('/api/accounts/upgrade', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ loginName, password }),
  }).then(parse<AccountCreated>),
  loginAccount: (loginName: string, password: string) => fetch('/api/session/login', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ loginName, password }),
  }).then(parse<UserProfile>),
  recoverAccount: (loginName: string, recoveryCode: string, newPassword: string) => fetch('/api/session/recover', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ loginName, recoveryCode, newPassword }),
  }).then(parse<AccountCreated>),
  deleteSession: () => fetch('/api/session', { method: 'DELETE' }).then(parse<void>),
  changeNickname: (nickname: string) => fetch('/api/account/profile', {
    method: 'PATCH', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ nickname }),
  }).then(parse<UserProfile>),
  changePassword: (currentPassword: string, newPassword: string) => fetch('/api/account/password', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ currentPassword, newPassword }),
  }).then(parse<void>),
  regenerateRecoveryCode: (password: string) => fetch('/api/account/recovery-code', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ password }),
  }).then(parse<{ recoveryCode: string }>),
  createAdminSession: (password: string) => fetch('/api/admin/session', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ password }),
  }).then(parse<UserProfile>),
  visit: (clientVisitId: string, entryPath: string, signal?: AbortSignal) => fetch('/api/visits', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, signal,
    body: JSON.stringify({ clientVisitId, entryPath }),
  }).then(parse<{ counted: boolean; visitedAt: string }>),
  cards: () => fetch('/api/cards').then(parse<{ cards: CardData[] }>),
  newGame: (difficulty: Difficulty) => fetch('/api/game/new', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ difficulty }),
  }).then(parse<GameResponse>),
  action: (gameId: string, game: GameState, action: Record<string, unknown>) => fetch('/api/game/action', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ gameId, version: game.version, action }),
  }).then(parse<GameResponse>),
  clear: (gameId: string) => fetch(`/api/game/${encodeURIComponent(gameId)}`, { method: 'DELETE' }).then(parse<void>),
  ranking: (page: number, limit = 20, signal?: AbortSignal) => fetch(
    `/api/ranking?page=${page}&limit=${limit}`, { signal },
  ).then(parse<RankingResponse>),
  adminSummary: (signal?: AbortSignal) => fetch('/api/admin/summary', { signal }).then(parse<AdminSummary>),
  adminUsers: (query: string, page: number, limit = 12, signal?: AbortSignal) => {
    const params = new URLSearchParams({ query, page: String(page), limit: String(limit) })
    return fetch(`/api/admin/users?${params.toString()}`, { signal }).then(parse<PagedAdminUsers>)
  },
  adminVisits: (userId: string, page: number, limit = 12, signal?: AbortSignal) => fetch(
    `/api/admin/users/${encodeURIComponent(userId)}/visits?page=${page}&limit=${limit}`, { signal },
  ).then(parse<PagedAdminVisits>),
}
