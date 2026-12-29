import { FormEvent, useState } from 'react'

export function AdminLogin({ busy, error, onLogin, onBack }: {
  busy: boolean
  error: string | null
  onLogin: (password: string) => Promise<void>
  onBack: () => void
}) {
  const [password, setPassword] = useState('')

  function submit(event: FormEvent) {
    event.preventDefault()
    if (password) void onLogin(password)
  }

  return <main className="auth-screen">
    <section className="story-panel admin-login-panel">
      <h1>管理后台</h1>
      <p>请输入管理员口令继续。</p>
      <form onSubmit={submit}>
        <label htmlFor="admin-password">管理员口令</label>
        <input
          id="admin-password"
          type="password"
          value={password}
          autoComplete="current-password"
          autoFocus
          disabled={busy}
          onChange={event => setPassword(event.target.value)}
        />
        {error ? <p className="auth-error" role="alert">{error}</p> : null}
        <div className="auth-actions">
          <button className="pixel-button ghost" type="button" disabled={busy} onClick={onBack}>返回首页</button>
          <button className="pixel-button primary" type="submit" disabled={busy || !password}>登录</button>
        </div>
      </form>
    </section>
  </main>
}
