import { useEffect, useMemo, useState, type MouseEvent } from 'react'
import { api } from '../api'
import rulesBattleGuide from '../assets/rules-battle-guide.png'
import { GameCard } from '../game/Card'
import { CREST_ART, CREST_LABEL } from '../game/crestArt'
import type { CardData, Crest } from '../types'
import { Icon } from '../ui/Icon'

const CRESTS: Crest[] = ['royal', 'monster', 'flame']
const FILTERS = [
  { value: 'all', label: '全部' },
  { value: 'royal', label: '皇室' },
  { value: 'monster', label: '魔物' },
] as const

const RULE_SECTIONS = [
  { id: 'quick', label: '快速上手' },
  { id: 'battlefield', label: '战场布局' },
  { id: 'turn', label: '回合流程' },
  { id: 'terms', label: '关键术语' },
  { id: 'cards', label: '卡牌图鉴' },
] as const

type CardFilter = (typeof FILTERS)[number]['value']

const TERMS = [
  { name: '攻击', cardKey: 'mage', copy: '必须存在合法目标才能打出，用来猜牌、干扰或夺取金币。' },
  { name: '持续 / 横置', cardKey: 'fire_dragon', copy: '持续牌打出后留在场上；横置发动通常不消耗行动点，结束阶段重置。' },
  { name: '触发', cardKey: 'guard', copy: '满足条件时可在回合外使用，不消耗行动点，也可以选择放弃。' },
  { name: '放置', cardKey: 'blacksmith', copy: '不是打出，不触发被放置牌自身效果；非持续牌会在下次准备阶段回手。' },
] as const

function cardsForFilter(cards: CardData[], filter: CardFilter) {
  if (filter === 'all') return cards
  return cards.filter(card => card.faction === filter)
}

function scrollToRuleSection(event: MouseEvent<HTMLAnchorElement>, sectionId: string) {
  event.preventDefault()
  document.getElementById(sectionId)?.scrollIntoView({ block: 'start' })
}

function BattlefieldGuide() {
  return <figure className="battlefield-guide">
    <div className="guide-canvas" role="img" aria-label="战斗界面布局图：包含顶部回合信息、左侧玩家与卡牌详情、阶段栏、中央战场、右侧抽牌区和弃牌区">
      <img className="guide-screenshot" src={rulesBattleGuide} alt="" />
      <b className="guide-marker marker-1">1</b><b className="guide-marker marker-2">2</b><b className="guide-marker marker-3">3</b>
      <b className="guide-marker marker-4">4</b><b className="guide-marker marker-5">5</b><b className="guide-marker marker-6">6</b>
    </div>
    <figcaption><ol className="guide-legend">
      <li><b>顶部信息</b><span>查看回合、阶段，以及帮助、日志和规则入口。</span></li>
      <li><b>玩家与卡牌详情</b><span>查看双方金币；悬停公开卡牌会显示完整效果。</span></li>
      <li><b>阶段栏</b><span>确认当前阶段、剩余行动点，并从这里结束回合。</span></li>
      <li><b>中央战场</b><span>从上到下依次是电脑手牌、双方场上区和你的手牌。</span></li>
      <li><b>抽牌区</b><span>从皇室、魔物或酒馆公开牌中取得卡牌；酒馆牌拿走后自动补充。</span></li>
      <li><b>弃牌区</b><span>查看双方弃牌，部分卡牌可以从这里取回或再次使用。</span></li>
    </ol></figcaption>
  </figure>
}

export function Rules({ origin, onBack }: { origin: 'home' | 'battle'; onBack: () => void }) {
  const [cards, setCards] = useState<CardData[]>([])
  const [filter, setFilter] = useState<CardFilter>('all')
  const [selectedKey, setSelectedKey] = useState('blacksmith')
  const [loadError, setLoadError] = useState(false)

  useEffect(() => {
    let active = true
    api.cards().then(data => {
      if (!active) return
      setCards(data.cards)
      setLoadError(false)
    }).catch(() => { if (active) setLoadError(true) })
    return () => { active = false }
  }, [])

  const cardMap = useMemo(() => new Map(cards.map(card => [card.key, card])), [cards])
  const filteredCards = cardsForFilter(cards, filter)
  const selectedCard = cardMap.get(selectedKey) ?? filteredCards[0] ?? cards[0]

  function chooseFilter(nextFilter: CardFilter) {
    setFilter(nextFilter)
    const firstCard = cardsForFilter(cards, nextFilter)[0]
    if (firstCard) setSelectedKey(firstCard.key)
  }

  function previewCard(card: CardData | null) {
    if (card) setSelectedKey(card.key)
  }

  return <main className="content-screen rules-screen"><header className="content-header rules-header"><button className="pixel-button ghost" onClick={onBack}>{origin === 'battle' ? '返回对局' : '返回首页'}</button><div><h1>规则说明</h1></div></header>
    <div className="rules-layout"><nav className="rules-nav pixel-panel" aria-label="规则章节">{RULE_SECTIONS.map(section => <a href={`#${section.id}`} onClick={event => scrollToRuleSection(event, section.id)} key={section.id}>{section.label}</a>)}</nav>
    <article className="rules-content">
      <section id="quick" className="rules-hero"><div className="rules-hero-copy"><div className="rules-section-heading"><span>01</span><div><h2>快速上手</h2></div></div>
        <div className="quick-facts"><div><Icon name="coin" size={26} /><span><b>5 枚金币获胜</b><small>金币可通过卡牌效果获得</small></span></div><div><i className="quick-ap" /><span><b>每回合 2 个行动点</b><small>消耗 1 个行动点用来抽牌或打出卡牌</small></span></div></div>
      </div></section>

      <section id="battlefield"><div className="rules-section-heading"><span>02</span><div><h2>战场布局</h2></div></div><BattlefieldGuide /></section>

      <section id="turn"><div className="rules-section-heading"><span>03</span><div><h2>回合流程</h2></div></div>
        <div className="turn-timeline"><div><span>1</span><b>准备阶段</b><p>系统自动收回被放置的非持续牌，保留持续牌。第一回合跳过。</p></div><div><span>2</span><b>主要阶段</b><p>获得 2 个行动点。抽牌或打出卡牌通常各消耗 1 点，也可以发动合法的免费效果。</p></div><div><span>3</span><b>结束阶段</b><p>手牌超过 4 张时弃至 4 张，并重置己方所有横置持续牌。</p></div></div>
      </section>

      <section id="terms"><div className="rules-section-heading"><span>04</span><div><h2>关键术语</h2></div></div>
        <div className="term-list">{TERMS.map(term => { const card = cardMap.get(term.cardKey); return <article key={term.name}><div className="term-card">{card ? <GameCard card={card} size="mini" decorative /> : null}</div><h3>{term.name}</h3><p>{term.copy}</p></article> })}</div>
        <div className="crest-guide"><b>纹章</b><span>{CRESTS.map(crest => <em key={crest}><img src={CREST_ART[crest]} alt="" />{CREST_LABEL[crest]}</em>)}</span></div>
      </section>

      <section id="cards"><div className="rules-section-heading"><span>05</span><div><h2>卡牌图鉴</h2></div></div>
        <div className="catalog-filters" aria-label="筛选卡牌">{FILTERS.map(item => <button type="button" className={filter === item.value ? 'is-active' : ''} aria-pressed={filter === item.value} onClick={() => chooseFilter(item.value)} key={item.value}>{item.label}</button>)}</div>
        {loadError ? <div className="catalog-error"><p>卡牌图鉴暂时加载失败。</p><button className="pixel-button ghost" onClick={() => window.location.reload()}>重新加载</button></div> : cards.length === 0 ? <div className="catalog-loading">正在展开卡牌图鉴…</div> : <div className="card-catalog"><aside className="catalog-preview" aria-label="当前卡牌详情">{selectedCard ? <GameCard card={selectedCard} size="detail" decorative /> : null}</aside><div className="catalog-grid">{filteredCards.map(card => <div className={`catalog-card ${selectedCard?.key === card.key ? 'is-selected' : ''}`} key={card.key}><GameCard card={card} size="field" selected={selectedCard?.key === card.key} onPreviewChange={previewCard} /><span>{card.name}</span></div>)}</div></div>}
      </section>
    </article></div>
  </main>
}
