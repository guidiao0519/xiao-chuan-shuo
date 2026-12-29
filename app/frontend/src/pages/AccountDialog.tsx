import { FormEvent, useState } from 'react'
import type { UserProfile } from '../types'
import { Dialog } from '../ui/Dialog'

export function AccountDialog({ profile, busy, error, onClose, onUpgrade, onNickname, onPassword, onRecoveryCode, onLogout }: {
  profile: UserProfile
  busy: boolean
  error: string | null
  onClose: () => void
  onUpgrade: (loginName: string, password: string) => Promise<void>
  onNickname: (nickname: string) => Promise<void>
  onPassword: (currentPassword: string, newPassword: string) => Promise<void>
  onRecoveryCode: (password: string) => Promise<void>
  onLogout: () => Promise<void>
}) {
  const [loginName, setLoginName] = useState('')
  const [nickname, setNickname] = useState(profile.displayName)
  const [password, setPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [section, setSection] = useState<'profile' | 'security'>('profile')

  function submitUpgrade(event: FormEvent) {
    event.preventDefault()
    if (loginName.trim() && password.length >= 8 && password === confirmation) {
      void onUpgrade(loginName, password)
    }
  }

  function submitNickname(event: FormEvent) {
    event.preventDefault()
    if (nickname.trim()) void onNickname(nickname)
  }

  function submitPassword(event: FormEvent) {
    event.preventDefault()
    if (password && newPassword.length >= 8 && newPassword === confirmation) {
      void onPassword(password, newPassword)
    }
  }

  if (profile.accountType === 'guest') {
    const mismatch = confirmation && password !== confirmation
    return <Dialog title="保存游客账号" className="account-dialog" backdropClassName="account-dialog-backdrop" onClose={busy ? undefined : onClose}>
      <p className="account-intro">设置登录账号和密码后，当前昵称与战绩会永久归入该账号。</p>
      <form className="account-form" onSubmit={submitUpgrade}>
        <label htmlFor="upgrade-login-name">账号</label>
        <input id="upgrade-login-name" value={loginName} minLength={4} maxLength={20} autoCapitalize="none" autoComplete="username" disabled={busy} onChange={event => setLoginName(event.target.value.toLowerCase())} placeholder="4–20 位小写字母、数字或下划线" />
        <label htmlFor="upgrade-password">密码</label>
        <input id="upgrade-password" type="password" value={password} minLength={8} maxLength={128} autoComplete="new-password" disabled={busy} onChange={event => setPassword(event.target.value)} placeholder="至少 8 个字符" />
        <label htmlFor="upgrade-confirmation">确认密码</label>
        <input id="upgrade-confirmation" type="password" value={confirmation} minLength={8} maxLength={128} autoComplete="new-password" disabled={busy} onChange={event => setConfirmation(event.target.value)} />
        {mismatch || error ? <p className="auth-error" role="alert">{mismatch ? '两次输入的密码不一致' : error}</p> : null}
        <button className="pixel-button primary" type="submit" disabled={busy || !loginName.trim() || password.length < 8 || !confirmation || Boolean(mismatch)}>保存为正式账号</button>
        <button className="pixel-button ghost" type="button" disabled={busy} onClick={() => void onLogout()}>退出游客身份</button>
      </form>
    </Dialog>
  }

  return <Dialog title="账号设置" className="account-dialog" backdropClassName="account-dialog-backdrop" onClose={busy ? undefined : onClose}>
    <div className="account-summary"><span>登录账号</span><strong>{profile.loginName}</strong><small>账号仅用于登录，不会出现在排行榜中。</small></div>
    <nav className="account-tabs">
      <button type="button" className={section === 'profile' ? 'is-active' : ''} onClick={() => setSection('profile')}>修改昵称</button>
      <button type="button" className={section === 'security' ? 'is-active' : ''} onClick={() => setSection('security')}>修改密码</button>
    </nav>
    {section === 'profile' ? <form className="account-form" onSubmit={submitNickname}>
      <label htmlFor="account-nickname">公开昵称</label>
      <input id="account-nickname" value={nickname} minLength={1} maxLength={20} autoComplete="nickname" disabled={busy} onChange={event => setNickname(event.target.value)} />
      <small>昵称会显示在游戏和勇者排行榜中，可以与其他玩家重复。</small>
      {error ? <p className="auth-error" role="alert">{error}</p> : null}
      <button className="pixel-button primary" type="submit" disabled={busy || !nickname.trim() || nickname.trim() === profile.displayName}>保存昵称</button>
      <button className="pixel-button ghost" type="button" disabled={busy} onClick={() => void onLogout()}>退出登录</button>
    </form> : <>
      <form className="account-form" onSubmit={submitPassword}>
        <label htmlFor="account-current-password">当前密码</label>
        <input id="account-current-password" type="password" value={password} autoComplete="current-password" disabled={busy} onChange={event => setPassword(event.target.value)} />
        <label htmlFor="account-new-password">新密码</label>
        <input id="account-new-password" type="password" value={newPassword} minLength={8} maxLength={128} autoComplete="new-password" disabled={busy} onChange={event => setNewPassword(event.target.value)} placeholder="至少 8 个字符" />
        <label htmlFor="account-new-confirmation">确认新密码</label>
        <input id="account-new-confirmation" type="password" value={confirmation} minLength={8} maxLength={128} autoComplete="new-password" disabled={busy} onChange={event => setConfirmation(event.target.value)} />
        {error || (confirmation && newPassword !== confirmation) ? <p className="auth-error" role="alert">{confirmation && newPassword !== confirmation ? '两次输入的新密码不一致' : error}</p> : null}
        <button className="pixel-button primary" type="submit" disabled={busy || !password || newPassword.length < 8 || !confirmation || newPassword !== confirmation}>修改密码</button>
        <button className="pixel-button ghost" type="button" disabled={busy || !password} onClick={() => void onRecoveryCode(password)}>重新生成恢复码</button>
      </form>
    </>}
  </Dialog>
}

export function RecoveryCodeDialog({ code, onClose }: { code: string; onClose: () => void }) {
  const [copied, setCopied] = useState(false)
  function copy() {
    void navigator.clipboard.writeText(code).then(() => setCopied(true))
  }
  return <Dialog title="请保存账号恢复码" className="recovery-code-dialog" backdropClassName="account-dialog-backdrop" actions={<button className="pixel-button primary" type="button" onClick={onClose}>我已保存，继续</button>}>
    <p>恢复码用于忘记密码时找回账号。它只展示这一次，请保存在安全的位置。</p>
    <strong className="recovery-code">{code}</strong>
    <button className="identity-text-button" type="button" onClick={copy}>{copied ? '已复制' : '复制恢复码'}</button>
  </Dialog>
}
