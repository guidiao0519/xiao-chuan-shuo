import { useEffect, useMemo, useState } from 'react'
import { api } from '../api'
import type { AdminSummary, AdminUser, AdminVisit } from '../types'


function formatDateTime(value: string | null) {
  if (!value) return '暂无记录'
  return new Intl.DateTimeFormat('zh-CN', {
    month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false,
  }).format(new Date(value))
}


function percent(value: number) {
  return `${Math.round(value * 100)}%`
}


export function Admin({ onBack }: { onBack: () => void }) {
  const [summary, setSummary] = useState<AdminSummary | null>(null)
  const [users, setUsers] = useState<AdminUser[]>([])
  const [visits, setVisits] = useState<AdminVisit[]>([])
  const [searchInput, setSearchInput] = useState('')
  const [query, setQuery] = useState('')
  const [userPage, setUserPage] = useState(1)
  const [userTotal, setUserTotal] = useState(0)
  const [selectedUserId, setSelectedUserId] = useState<string | null>(null)
  const [visitPage, setVisitPage] = useState(1)
  const [visitTotal, setVisitTotal] = useState(0)
  const [error, setError] = useState<{ message: string; status?: number } | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setQuery(searchInput.trim())
      setUserPage(1)
    }, 250)
    return () => window.clearTimeout(timer)
  }, [searchInput])

  useEffect(() => {
    const controller = new AbortController()
    setLoading(true)
    setError(null)
    void Promise.all([
      api.adminSummary(controller.signal),
      api.adminUsers(query, userPage, 12, controller.signal),
    ]).then(([nextSummary, result]) => {
      setSummary(nextSummary)
      setUsers(result.items)
      setUserTotal(result.total)
      setSelectedUserId(current => result.items.some(item => item.userId === current) ? current : (result.items[0]?.userId ?? null))
    }).catch(err => {
      if (!controller.signal.aborted) setError({ message: err instanceof Error ? err.message : '管理数据加载失败', status: (err as { status?: number }).status })
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false)
    })
    return () => controller.abort()
  }, [query, userPage])

  useEffect(() => {
    if (!selectedUserId) {
      setVisits([])
      setVisitTotal(0)
      return
    }
    const controller = new AbortController()
    void api.adminVisits(selectedUserId, visitPage, 12, controller.signal)
      .then(result => { setVisits(result.items); setVisitTotal(result.total) })
      .catch(err => {
        if (!controller.signal.aborted) setError({ message: err instanceof Error ? err.message : '访问记录加载失败', status: (err as { status?: number }).status })
      })
    return () => controller.abort()
  }, [selectedUserId, visitPage])

  const selectedUser = useMemo(() => users.find(item => item.userId === selectedUserId) ?? null, [selectedUserId, users])
  const userPages = Math.max(1, Math.ceil(userTotal / 12))
  const visitPages = Math.max(1, Math.ceil(visitTotal / 12))

  if (error?.status === 403) {
    return <main className="auth-screen"><section className="story-panel"><h1>仅管理员可以访问</h1><p>当前账号没有管理后台权限。</p><button className="pixel-button primary" onClick={onBack}>返回首页</button></section></main>
  }

  const summaryItems = [
    ['访问用户', summary?.userCount ?? 0],
    ['累计访问', summary?.visitCount ?? 0],
    ['今日访问', summary?.todayVisitCount ?? 0],
    ['近 7 日活跃', summary?.activeUserCount ?? 0],
    ['完成对局', summary?.completedGameCount ?? 0],
  ]

  return <main className="admin-screen">
    <header className="admin-header-bar"><div><span>✦</span><strong>小传说·对决 · 管理后台</strong></div><button className="pixel-button ghost" onClick={onBack}>返回游戏</button></header>
    <section className="admin-shell">
      <div className="admin-summary-grid">{summaryItems.map(([label, value]) => <article key={label}><span>{label}</span><strong>{value}</strong></article>)}</div>
      {error ? <p className="admin-error" role="alert">{error.message}</p> : null}
      <div className="admin-workspace">
        <section className="admin-users story-panel">
          <header><div><span>访问用户</span><b>{userTotal} 人</b></div><input type="search" value={searchInput} onChange={event => setSearchInput(event.target.value)} placeholder="搜索用户名称" aria-label="搜索用户名称" /></header>
          <div className="admin-user-head"><span>用户</span><span>最近访问</span><span>访问</span><span>战绩</span></div>
          <div className="admin-user-list">
            {loading ? <p className="data-state">正在加载用户…</p> : null}
            {!loading && !users.length ? <p className="data-state">没有匹配的用户</p> : null}
            {users.map(item => <button className={item.userId === selectedUserId ? 'is-selected' : ''} key={item.userId} onClick={() => { setSelectedUserId(item.userId); setVisitPage(1) }}>
              <strong>{item.displayName}</strong><time>{formatDateTime(item.lastVisitAt)}</time><span>{item.visitCount} 次</span><span>{item.winCount} 胜 / {item.gameCount} 局</span>
            </button>)}
          </div>
          <footer className="data-pagination"><button disabled={userPage <= 1} onClick={() => setUserPage(value => value - 1)}>上一页</button><span>{userPage} / {userPages}</span><button disabled={userPage >= userPages} onClick={() => setUserPage(value => value + 1)}>下一页</button></footer>
        </section>
        <section className="admin-detail story-panel">
          <header><div><span>访问明细</span><h2>{selectedUser?.displayName ?? '请选择用户'}</h2></div>{selectedUser ? <div className="admin-record"><span>首次 {formatDateTime(selectedUser.firstVisitAt)}</span><span>胜率 {percent(selectedUser.winRate)}</span></div> : null}</header>
          <div className="admin-visit-head"><span>访问时间</span><span>入口页面</span></div>
          <div className="admin-visit-list">
            {!selectedUser ? <p className="data-state">选择用户后查看访问记录</p> : null}
            {selectedUser && !visits.length ? <p className="data-state">该用户暂无访问记录</p> : null}
            {visits.map(item => <div key={item.visitId}><time>{formatDateTime(item.visitedAt)}</time><span>{item.entryPath}</span></div>)}
          </div>
          <footer className="data-pagination"><button disabled={visitPage <= 1} onClick={() => setVisitPage(value => value - 1)}>上一页</button><span>{visitPage} / {visitPages}</span><button disabled={visitPage >= visitPages} onClick={() => setVisitPage(value => value + 1)}>下一页</button></footer>
        </section>
      </div>
    </section>
  </main>
}
