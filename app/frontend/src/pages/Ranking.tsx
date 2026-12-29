import { useEffect, useState } from 'react'
import { api } from '../api'
import type { RankingResponse } from '../types'


function percent(value: number) {
  return `${Math.round(value * 100)}%`
}


export function Ranking({ currentUserId, onBack }: { currentUserId: string; onBack: () => void }) {
  const [page, setPage] = useState(1)
  const [data, setData] = useState<RankingResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const controller = new AbortController()
    setLoading(true)
    setError(null)
    void api.ranking(page, 20, controller.signal)
      .then(setData)
      .catch(err => {
        if (!controller.signal.aborted) setError(err instanceof Error ? err.message : '排行榜加载失败')
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [page])

  const totalPages = Math.max(1, Math.ceil((data?.total ?? 0) / 20))
  const podium = page === 1 ? (data?.items ?? []).slice(0, 3) : []
  const hasPodium = podium.length > 0

  return <main className="content-screen ranking-screen">
    <header className="content-header ranking-header">
      <button className="pixel-button ghost" type="button" onClick={onBack}>← 返回首页</button>
      <div><h1>勇者排行榜</h1></div>
    </header>
    <section className={`ranking-content${hasPodium ? '' : ' ranking-content-no-podium'}`}>
      {hasPodium ? <div className="ranking-podium" aria-label="排行榜前三名">
        {podium.map((item, index) => <article className={`podium-card podium-${index + 1}`} key={item.userId}>
          <span>{['Ⅰ', 'Ⅱ', 'Ⅲ'][index]}</span>
          <strong>{item.displayName}</strong>
          <b>{item.winCount} 胜</b>
          <small>{item.gameCount} 局 · 胜率 {percent(item.winRate)}</small>
        </article>)}
      </div> : null}
      <section className="ranking-board story-panel" aria-label="完整排行榜">
        <header><div><span>排名</span><span>勇者</span><span>对局</span><span>胜利</span><span>失败</span><span>平局</span><span>胜率</span></div></header>
        <div className="ranking-rows">
          {loading ? <p className="data-state">正在读取传说记录…</p> : null}
          {error ? <p className="data-state error" role="alert">{error}</p> : null}
          {!loading && !error && data?.items.length === 0 ? <p className="data-state ranking-empty-state">还没有完成对局，第一段传说等待你来书写。</p> : null}
          {data?.items.map(item => <div className={`ranking-row ${item.userId === currentUserId ? 'is-me' : ''}`} key={item.userId}>
            <b>#{item.rank}</b><strong>{item.displayName}{item.userId === currentUserId ? <em>我</em> : null}</strong>
            <span>{item.gameCount}</span><span>{item.winCount}</span><span>{item.lossCount}</span><span>{item.drawCount}</span><span>{percent(item.winRate)}</span>
          </div>)}
        </div>
        <footer className="data-pagination"><button disabled={page <= 1} onClick={() => setPage(value => value - 1)}>上一页</button><span>{page} / {totalPages}</span><button disabled={page >= totalPages} onClick={() => setPage(value => value + 1)}>下一页</button></footer>
      </section>
      <p className="ranking-note">按总胜场排序；同胜场时依次比较胜率与完成对局数。中途退出不计入战绩。</p>
    </section>
  </main>
}
