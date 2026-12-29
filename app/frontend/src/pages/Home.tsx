import battlePreview from '../assets/home-battle-preview-duel.png'

export function Home({
  playerName,
  accountType,
  isAdmin,
  onStart,
  onRules,
  onRanking,
  onAdmin,
  onAccount,
}: {
  playerName: string
  accountType: 'guest' | 'account'
  isAdmin: boolean
  onStart: () => void
  onRules: () => void
  onRanking: () => void
  onAdmin: () => void
  onAccount: () => void
}) {
  return <main className="home-screen">
    <div className="home-art" />
    <header className="home-nav"><div className="home-logo"><span>✦</span><strong>小传说·对决</strong></div><div className="home-account"><span>欢迎回来，{playerName}</span><button type="button" className={accountType === 'guest' ? 'guest-account-action' : ''} onClick={onAccount}>{accountType === 'guest' ? '游客 · 保存账号' : '账号设置'}</button>{isAdmin ? <button type="button" onClick={onAdmin}>管理后台</button> : null}</div></header>
    <section className="home-hero">
      <div className="hero-copy"><h1><em>小传说·对决</em></h1><p className="hero-intro">根据同名桌游《小传说》改编的 Web 游戏，组织皇室与魔物的卡牌力量，在奇幻世界中展开较量，书写属于你的胜利传说吧。</p>
      <div className="home-actions"><button className="pixel-button primary large" onClick={onStart}>开始新对局</button><button className="pixel-button ghost large" onClick={onRanking}>勇者排行榜</button><button className="home-rules-link" onClick={onRules}>规则说明</button></div></div>
      <div className="storybook-preview" aria-hidden="true"><div className="preview-book">
        <img className="preview-game-shot" src={battlePreview} alt="" />
      </div></div>
    </section>
  </main>
}
