import { useEffect } from 'react'
import { playGameSound, stopGameSounds } from '../audio'
import type { GameState } from '../types'
import { Icon } from '../ui/Icon'
export function Result({ game, effectsEnabled, onAgain, onHome }: { game: GameState; effectsEnabled: boolean; onAgain: () => void; onHome: () => void }) {
  const title = game.winner === 'player' ? '胜利' : game.winner === 'ai' ? '惜败' : '平局'
  useEffect(() => {
    if (effectsEnabled) playGameSound(game.winner === 'player' ? 'victory' : game.winner === 'ai' ? 'defeat' : 'turn')
    return stopGameSounds
  }, [effectsEnabled, game.winner])
  return <main className={`result-screen result-${game.winner || 'draw'}`}><section className="result-panel pixel-panel"><span>对局结束</span><h1>{title}</h1><div className="score-board"><div><span>你</span><strong><Icon name="coin" size={22} />{game.coins.player}</strong></div><i>—</i><div><span>电脑</span><strong><Icon name="coin" size={22} />{game.coins.ai}</strong></div></div><div className="result-actions"><button className="pixel-button primary large" onClick={onAgain}>再来一局</button><button className="pixel-button ghost large" onClick={onHome}>返回首页</button></div></section></main>
}
