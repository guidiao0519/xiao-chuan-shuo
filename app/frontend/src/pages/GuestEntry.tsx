import { FormEvent, useState } from 'react'

type IdentityMode = 'guest' | 'login' | 'register' | 'recover'

export function GuestEntry({ busy, error, onGuest, onLogin, onRegister, onRecover, onClearError }: {
  busy: boolean
  error: string | null
  onGuest: (nickname: string) => Promise<void>
  onLogin: (loginName: string, password: string) => Promise<void>
  onRegister: (loginName: string, password: string, nickname: string) => Promise<void>
  onRecover: (loginName: string, recoveryCode: string, newPassword: string) => Promise<void>
  onClearError?: () => void
}) {
  const [mode, setMode] = useState<IdentityMode>('guest')
  const [nickname, setNickname] = useState('')
  const [loginName, setLoginName] = useState('')
  const [password, setPassword] = useState('')
  const [passwordConfirmation, setPasswordConfirmation] = useState('')
  const [recoveryCode, setRecoveryCode] = useState('')
  const localError = (mode === 'register' || mode === 'recover')
    && passwordConfirmation
    && password !== passwordConfirmation
    ? '两次输入的密码不一致'
    : null

  function switchMode(nextMode: IdentityMode) {
    setMode(nextMode)
    setPassword('')
    setPasswordConfirmation('')
    onClearError?.()
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    if (localError) return
    if (mode === 'guest' && nickname.trim()) void onGuest(nickname)
    if (mode === 'login' && loginName.trim() && password) void onLogin(loginName, password)
    if (mode === 'register' && loginName.trim() && nickname.trim() && password) {
      void onRegister(loginName, password, nickname)
    }
    if (mode === 'recover' && loginName.trim() && recoveryCode.trim() && password) {
      void onRecover(loginName, recoveryCode, password)
    }
  }

  const submitDisabled = busy || Boolean(localError) || (
    mode === 'guest' ? !nickname.trim()
      : mode === 'login' ? !loginName.trim() || !password
        : mode === 'register' ? !loginName.trim() || !nickname.trim() || !password || !passwordConfirmation
          : !loginName.trim() || !recoveryCode.trim() || !password || !passwordConfirmation
  )

  return <main className="auth-screen guest-entry-screen">
    <section className="story-panel guest-entry-panel">
      <div className="loading-crest">✦</div>
      <span className="guest-entry-eyebrow">欢迎来到童话战场</span>
      <h1>小传说·对决</h1>
      <nav className="identity-tabs" aria-label="选择进入方式">
        <button type="button" className={mode === 'guest' ? 'is-active' : ''} onClick={() => switchMode('guest')}>游客试玩</button>
        <button type="button" className={mode === 'login' || mode === 'recover' ? 'is-active' : ''} onClick={() => switchMode('login')}>登录账号</button>
        <button type="button" className={mode === 'register' ? 'is-active' : ''} onClick={() => switchMode('register')}>注册账号</button>
      </nav>

      {mode === 'guest' ? <p>设置昵称即可开始；游客身份丢失后无法找回战绩。</p> : null}
      {mode === 'login' ? <p>登录后可在不同设备继续使用原账号和战绩。</p> : null}
      {mode === 'register' ? <p>账号仅用于登录，昵称会显示在游戏和排行榜中。</p> : null}
      {mode === 'recover' ? <p>使用注册时保存的恢复码重设密码。</p> : null}

      <form onSubmit={submit}>
        {mode === 'guest' || mode === 'register' ? <>
          <label htmlFor="identity-nickname">昵称</label>
          <input id="identity-nickname" name="nickname" value={nickname} minLength={1} maxLength={20} autoComplete="nickname" autoFocus={mode === 'guest'} disabled={busy} onChange={event => setNickname(event.target.value)} placeholder="1–20 个字符，可与他人重复" />
        </> : null}
        {mode !== 'guest' ? <>
          <label htmlFor="identity-login-name">账号</label>
          <input id="identity-login-name" name="username" value={loginName} minLength={4} maxLength={20} autoCapitalize="none" autoComplete="username" autoFocus={mode !== 'guest'} disabled={busy} onChange={event => setLoginName(event.target.value.toLowerCase())} placeholder="4–20 位小写字母、数字或下划线" />
        </> : null}
        {mode === 'recover' ? <>
          <label htmlFor="identity-recovery-code">恢复码</label>
          <input id="identity-recovery-code" name="recoveryCode" value={recoveryCode} maxLength={100} autoCapitalize="characters" autoComplete="off" disabled={busy} onChange={event => setRecoveryCode(event.target.value)} placeholder="XXXX-XXXX-XXXX-XXXX-XXXX-XXXX" />
        </> : null}
        {mode !== 'guest' ? <>
          <label htmlFor="identity-password">{mode === 'recover' ? '新密码' : '密码'}</label>
          <input id="identity-password" name="password" type="password" value={password} minLength={8} maxLength={128} autoComplete={mode === 'login' ? 'current-password' : 'new-password'} disabled={busy} onChange={event => setPassword(event.target.value)} placeholder="至少 8 个字符" />
        </> : null}
        {mode === 'register' || mode === 'recover' ? <>
          <label htmlFor="identity-password-confirmation">确认密码</label>
          <input id="identity-password-confirmation" name="passwordConfirmation" type="password" value={passwordConfirmation} minLength={8} maxLength={128} autoComplete="new-password" disabled={busy} onChange={event => setPasswordConfirmation(event.target.value)} />
        </> : null}
        {localError || error ? <p className="auth-error" role="alert">{localError ?? error}</p> : null}
        <button className="pixel-button primary large" type="submit" disabled={submitDisabled}>
          {busy ? '正在处理…' : mode === 'guest' ? '进入游戏' : mode === 'login' ? '登录' : mode === 'register' ? '注册并进入' : '重设密码并登录'}
        </button>
      </form>
      {mode === 'login' ? <button type="button" className="identity-text-button" onClick={() => switchMode('recover')}>忘记密码？使用恢复码</button> : null}
      {mode === 'recover' ? <button type="button" className="identity-text-button" onClick={() => switchMode('login')}>返回账号登录</button> : null}
      <small>{mode === 'guest' ? '清理浏览器数据或登录状态失效后，游客战绩无法恢复。' : '账号不会过期；长期未使用时重新登录即可找回战绩。'}</small>
    </section>
  </main>
}
