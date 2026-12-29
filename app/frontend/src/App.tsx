import { useCallback, useEffect, useState } from 'react'
import { api } from './api'
import { MUSIC_PREFERENCE_KEY, pauseBackgroundMusic, playBackgroundMusic, preloadBackgroundMusic, preloadGameSounds, SOUND_PREFERENCE_KEY, stopGameSounds, unlockGameSounds } from './audio'
import { Battle } from './game/Battle'
import { Admin } from './pages/Admin'
import { AdminLogin } from './pages/AdminLogin'
import { AccountDialog, RecoveryCodeDialog } from './pages/AccountDialog'
import { GuestEntry } from './pages/GuestEntry'
import { Home } from './pages/Home'
import { Ranking } from './pages/Ranking'
import { Result } from './pages/Result'
import { Rules } from './pages/Rules'
import type { ActionEvent, Difficulty, GameState, UserProfile } from './types'
import { Dialog } from './ui/Dialog'
import { SoundSettings } from './ui/SoundSettings'

type Page = 'home' | 'battle' | 'rules' | 'result' | 'ranking' | 'admin'

function createClientVisitId() {
  if (typeof crypto.randomUUID === 'function') return `visit-${crypto.randomUUID()}`
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  bytes[6] = (bytes[6] & 0x0f) | 0x40
  bytes[8] = (bytes[8] & 0x3f) | 0x80
  const hex = Array.from(bytes, value => value.toString(16).padStart(2, '0')).join('')
  return `visit-${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`
}

function appBasename(pathname: string) {
  const match = pathname.match(/^\/(?:s|f)\/[^/]+/)
  return match?.[0] ?? ''
}

function pageFromLocation(): Page {
  const pathname = window.location.pathname.slice(appBasename(window.location.pathname).length)
  if (pathname === '/ranking') return 'ranking'
  if (pathname === '/admin') return 'admin'
  return 'home'
}

function pathForPage(page: 'home' | 'ranking' | 'admin') {
  const route = page === 'home' ? '/' : `/${page}`
  return `${appBasename(window.location.pathname)}${route}`
}

function DifficultyDialog({ busy, onSelect, onClose }: {
  busy: boolean
  onSelect: (difficulty: Difficulty) => void
  onClose: () => void
}) {
  return <Dialog title="选择对战难度" className="difficulty-dialog" backdropClassName="difficulty-dialog-backdrop" onClose={busy ? undefined : onClose}>
    <p className="difficulty-intro">选择本局电脑的策略强度。</p>
    <div className="difficulty-options">
      <button className="difficulty-option difficulty-easy" type="button" disabled={busy} onClick={() => onSelect('easy')}>
        <span className="difficulty-heading"><strong>简单</strong></span>
        <span>电脑使用基础策略，适合熟悉卡牌和流程。</span>
        <small>本模式不计入勇者排行榜</small>
      </button>
      <button className="difficulty-option difficulty-hard" type="button" disabled={busy} onClick={() => onSelect('hard')}>
        <span className="difficulty-heading"><strong>困难</strong></span>
        <span>电脑会评估卡牌价值、规划组合并利用已公开信息。</span>
        <small>本模式计入勇者排行榜</small>
      </button>
    </div>
  </Dialog>
}

export default function App() {
  const [profile, setProfile] = useState<UserProfile | null | undefined>(undefined)
  const [game, setGame] = useState<GameState | null>(null)
  const [gameId, setGameId] = useState<string | null>(null)
  const [page, setPage] = useState<Page>(pageFromLocation)
  const [previousPage, setPreviousPage] = useState<Page>('home')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [identityError, setIdentityError] = useState<string | null>(null)
  const [actionEvents, setActionEvents] = useState<ActionEvent[]>([])
  const [pendingGame, setPendingGame] = useState<GameState | null>(null)
  const [pendingResult, setPendingResult] = useState(false)
  const [difficultyOpen, setDifficultyOpen] = useState(false)
  const [accountOpen, setAccountOpen] = useState(false)
  const [accountError, setAccountError] = useState<string | null>(null)
  const [recoveryCode, setRecoveryCode] = useState<string | null>(null)
  const [openingRevealed, setOpeningRevealed] = useState(false)
  const [effectsEnabled, setEffectsEnabled] = useState(() => {
    try { return window.localStorage.getItem(SOUND_PREFERENCE_KEY) !== 'false' }
    catch { return true }
  })
  const [musicEnabled, setMusicEnabled] = useState(() => {
    try { return window.localStorage.getItem(MUSIC_PREFERENCE_KEY) !== 'false' }
    catch { return true }
  })
  const [clientVisitId] = useState(createClientVisitId)

  const changeMusicEnabled = useCallback((enabled: boolean) => {
    setMusicEnabled(enabled)
    if (enabled) void playBackgroundMusic()
    else pauseBackgroundMusic()
  }, [])

  const changeEffectsEnabled = useCallback((enabled: boolean) => {
    setEffectsEnabled(enabled)
    if (enabled) void unlockGameSounds()
    else stopGameSounds()
  }, [])

  useEffect(() => {
    preloadGameSounds()
    preloadBackgroundMusic()
  }, [])

  useEffect(() => {
    try { window.localStorage.setItem(SOUND_PREFERENCE_KEY, String(effectsEnabled)) }
    catch { /* 偏好保存失败不影响对局 */ }
    if (!effectsEnabled) stopGameSounds()
  }, [effectsEnabled])

  useEffect(() => {
    if (!effectsEnabled) return
    let active = true
    const removeUnlockListeners = () => {
      document.removeEventListener('pointerdown', tryUnlock)
      document.removeEventListener('keydown', tryUnlock)
    }
    const tryUnlock = () => {
      void unlockGameSounds().then(unlocked => {
        if (active && unlocked) removeUnlockListeners()
      })
    }
    document.addEventListener('pointerdown', tryUnlock)
    document.addEventListener('keydown', tryUnlock)
    return () => {
      active = false
      removeUnlockListeners()
    }
  }, [effectsEnabled])

  useEffect(() => {
    try { window.localStorage.setItem(MUSIC_PREFERENCE_KEY, String(musicEnabled)) }
    catch { /* 偏好保存失败不影响对局 */ }

    if (!musicEnabled || page === 'admin') {
      pauseBackgroundMusic()
      return
    }

    let active = true
    const removeStartListeners = () => {
      document.removeEventListener('pointerdown', tryStart)
      document.removeEventListener('keydown', tryStart)
    }
    const tryStart = () => {
      if (document.hidden) return
      void playBackgroundMusic().then(started => {
        if (active && started) removeStartListeners()
      })
    }
    const onVisibilityChange = () => {
      if (document.hidden) pauseBackgroundMusic()
      else tryStart()
    }

    tryStart()
    document.addEventListener('pointerdown', tryStart)
    document.addEventListener('keydown', tryStart)
    document.addEventListener('visibilitychange', onVisibilityChange)
    return () => {
      active = false
      removeStartListeners()
      document.removeEventListener('visibilitychange', onVisibilityChange)
    }
  }, [musicEnabled, page])

  useEffect(() => {
    const controller = new AbortController()
    void api.me(controller.signal).then(setProfile).catch(err => {
      if (controller.signal.aborted) return
      const status = (err as Error & { status?: number }).status
      if (status === 401) setProfile(null)
      else setIdentityError(err instanceof Error ? err.message : '无法读取用户信息')
    })
    return () => controller.abort()
  }, [])

  useEffect(() => {
    if (!profile) return
    const controller = new AbortController()
    void api.visit(clientVisitId, window.location.pathname, controller.signal).catch(() => undefined)
    return () => controller.abort()
  }, [clientVisitId, profile?.userId])

  useEffect(() => {
    const onPopState = () => setPage(pageFromLocation())
    window.addEventListener('popstate', onPopState)
    return () => window.removeEventListener('popstate', onPopState)
  }, [])

  const navigate = useCallback((nextPage: 'home' | 'ranking' | 'admin') => {
    window.history.pushState({}, '', pathForPage(nextPage))
    setPage(nextPage)
  }, [])

  const requestStart = useCallback(() => {
    setError(null)
    setDifficultyOpen(true)
  }, [])

  const enterAsGuest = useCallback(async (nickname: string) => {
    setBusy(true); setIdentityError(null)
    try { setProfile(await api.createGuestSession(nickname)) }
    catch (err) { setIdentityError(err instanceof Error ? err.message : '无法创建游客身份') }
    finally { setBusy(false) }
  }, [])

  const loginAccount = useCallback(async (loginName: string, password: string) => {
    setBusy(true); setIdentityError(null)
    try { setProfile(await api.loginAccount(loginName, password)) }
    catch (err) { setIdentityError(err instanceof Error ? err.message : '账号登录失败') }
    finally { setBusy(false) }
  }, [])

  const registerAccount = useCallback(async (loginName: string, password: string, nickname: string) => {
    setBusy(true); setIdentityError(null)
    try {
      const created = await api.registerAccount(loginName, password, nickname)
      setProfile(created.profile); setRecoveryCode(created.recoveryCode)
    } catch (err) { setIdentityError(err instanceof Error ? err.message : '账号注册失败') }
    finally { setBusy(false) }
  }, [])

  const recoverAccount = useCallback(async (loginName: string, code: string, newPassword: string) => {
    setBusy(true); setIdentityError(null)
    try {
      const recovered = await api.recoverAccount(loginName, code, newPassword)
      setProfile(recovered.profile); setRecoveryCode(recovered.recoveryCode)
    } catch (err) { setIdentityError(err instanceof Error ? err.message : '无法恢复账号') }
    finally { setBusy(false) }
  }, [])

  const upgradeAccount = useCallback(async (loginName: string, password: string) => {
    setBusy(true); setAccountError(null)
    try {
      const upgraded = await api.upgradeAccount(loginName, password)
      setProfile(upgraded.profile); setAccountOpen(false); setRecoveryCode(upgraded.recoveryCode)
    } catch (err) { setAccountError(err instanceof Error ? err.message : '无法保存账号') }
    finally { setBusy(false) }
  }, [])

  const changeNickname = useCallback(async (nickname: string) => {
    setBusy(true); setAccountError(null)
    try { setProfile(await api.changeNickname(nickname)); setAccountOpen(false) }
    catch (err) { setAccountError(err instanceof Error ? err.message : '无法修改昵称') }
    finally { setBusy(false) }
  }, [])

  const changePassword = useCallback(async (currentPassword: string, newPassword: string) => {
    setBusy(true); setAccountError(null)
    try { await api.changePassword(currentPassword, newPassword); setAccountOpen(false) }
    catch (err) { setAccountError(err instanceof Error ? err.message : '无法修改密码') }
    finally { setBusy(false) }
  }, [])

  const regenerateRecoveryCode = useCallback(async (password: string) => {
    setBusy(true); setAccountError(null)
    try {
      const generated = await api.regenerateRecoveryCode(password)
      setAccountOpen(false); setRecoveryCode(generated.recoveryCode)
    } catch (err) { setAccountError(err instanceof Error ? err.message : '无法生成恢复码') }
    finally { setBusy(false) }
  }, [])

  const logout = useCallback(async () => {
    setBusy(true); setAccountError(null)
    try {
      await api.deleteSession()
      setAccountOpen(false); setProfile(null); setGameId(null); setGame(null); setPage('home')
    } catch (err) { setAccountError(err instanceof Error ? err.message : '退出登录失败') }
    finally { setBusy(false) }
  }, [])

  const enterAdmin = useCallback(async (password: string) => {
    setBusy(true); setIdentityError(null)
    try { setProfile(await api.createAdminSession(password)) }
    catch (err) { setIdentityError(err instanceof Error ? err.message : '管理员登录失败') }
    finally { setBusy(false) }
  }, [])

  const start = useCallback(async (difficulty: Difficulty) => {
    setDifficultyOpen(false)
    setBusy(true); setError(null); setActionEvents([]); setPendingGame(null); setPendingResult(false); setOpeningRevealed(false)
    try {
      if (gameId) void api.clear(gameId).catch(() => undefined)
      const data = await api.newGame(difficulty); setGameId(data.gameId); setGame(data.game); setActionEvents(data.events); setPage('battle')
    } catch (err) { setError(err instanceof Error ? err.message : '无法开始对局') }
    finally { setBusy(false) }
  }, [gameId])

  const action = useCallback(async (payload: Record<string, unknown>) => {
    if (!game || !gameId) return
    setBusy(true); setError(null)
    try {
      const data = await api.action(gameId, game, payload)
      setActionEvents(data.events)
      if (data.events.length) setPendingGame(data.game)
      else setGame(data.game)
      if (data.game.status === 'finished') {
        if (data.events.length) setPendingResult(true)
        else setPage('result')
      }
    } catch (err) { setError(err instanceof Error ? err.message : '操作失败'); throw err }
    finally { setBusy(false) }
  }, [game, gameId])

  const leaveGame = useCallback(() => {
    if (gameId) void api.clear(gameId).catch(() => undefined)
    setGameId(null); setGame(null); setActionEvents([]); setPendingGame(null); setPendingResult(false); setOpeningRevealed(false); setPage('home')
  }, [gameId])

  const finishActionEvents = useCallback(() => {
    if (game?.opening_pending && !openingRevealed) {
      setOpeningRevealed(true)
      setActionEvents([])
      void action({ type: 'opening_complete' }).catch(() => undefined)
      return
    }
    if (pendingGame) {
      setGame(pendingGame)
      setPendingGame(null)
    }
    setActionEvents([])
  }, [action, game?.opening_pending, openingRevealed, pendingGame])

  useEffect(() => {
    if (!actionEvents.length && pendingResult) {
      setPendingResult(false)
      setPage('result')
    }
  }, [actionEvents.length, pendingResult])

  function openRules() { setPreviousPage(page); setPage('rules') }
  function backFromInfo() { setPage(previousPage === 'battle' && game?.status === 'playing' ? 'battle' : 'home') }

  if (profile === undefined) {
    return <main className="loading-screen"><div className="loading-crest">✦</div><h1>小传说·对决</h1><p>{identityError ?? '正在确认旅行者身份…'}</p></main>
  }

  if (profile === null) {
    return <GuestEntry busy={busy} error={identityError} onGuest={enterAsGuest} onLogin={loginAccount} onRegister={registerAccount} onRecover={recoverAccount} onClearError={() => setIdentityError(null)} />
  }

  if (page === 'admin' && !profile.isAdmin) {
    return <AdminLogin busy={busy} error={identityError} onLogin={enterAdmin} onBack={() => navigate('home')} />
  }

  return <>
    {page === 'home' ? <Home playerName={profile.displayName} accountType={profile.accountType} isAdmin={profile.isAdmin} onStart={requestStart} onRules={openRules} onRanking={() => navigate('ranking')} onAdmin={() => navigate('admin')} onAccount={() => { setAccountError(null); setAccountOpen(true) }} /> : null}
    {page === 'ranking' ? <Ranking currentUserId={profile.userId} onBack={() => navigate('home')} /> : null}
    {page === 'admin' ? <Admin onBack={() => navigate('home')} /> : null}
    {page === 'battle' && game ? <Battle game={game} playerName={profile.displayName} busy={busy || actionEvents.length > 0} events={actionEvents} openingRevealed={openingRevealed} musicEnabled={musicEnabled} effectsEnabled={effectsEnabled} onMusicEnabledChange={changeMusicEnabled} onEffectsEnabledChange={changeEffectsEnabled} onEventsComplete={finishActionEvents} onAction={action} onOpenRules={() => { setActionEvents([]); openRules() }} onHome={leaveGame} /> : null}
    {page === 'rules' ? <Rules origin={previousPage === 'battle' && game?.status === 'playing' ? 'battle' : 'home'} onBack={backFromInfo} /> : null}
    {page === 'result' && game ? <Result game={game} effectsEnabled={effectsEnabled} onAgain={requestStart} onHome={leaveGame} /> : null}
    {difficultyOpen ? <DifficultyDialog busy={busy} onSelect={start} onClose={() => setDifficultyOpen(false)} /> : null}
    {accountOpen ? <AccountDialog profile={profile} busy={busy} error={accountError} onClose={() => setAccountOpen(false)} onUpgrade={upgradeAccount} onNickname={changeNickname} onPassword={changePassword} onRecoveryCode={regenerateRecoveryCode} onLogout={logout} /> : null}
    {recoveryCode ? <RecoveryCodeDialog code={recoveryCode} onClose={() => setRecoveryCode(null)} /> : null}
    {page !== 'battle' && page !== 'admin' ? <div className={`global-sound-settings page-${page}`}><SoundSettings musicEnabled={musicEnabled} effectsEnabled={effectsEnabled} onMusicEnabledChange={changeMusicEnabled} onEffectsEnabledChange={changeEffectsEnabled} /></div> : null}
    {error ? <div className="error-toast" role="alert"><span>{error}</span><button onClick={() => setError(null)}>知道了</button></div> : null}
    {busy ? <div className="busy-indicator"><span />正在结算</div> : null}
  </>
}
