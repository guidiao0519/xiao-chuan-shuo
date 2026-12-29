import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import type { CSSProperties, MouseEvent as ReactMouseEvent, ReactNode } from 'react'
import type { ActionEvent, CardData, GameState, HiddenCard, PendingAction } from '../types'
import { playGameSound, soundForActionEvent, stopGameSounds } from '../audio'
import { ConfirmationDialog, Dialog } from '../ui/Dialog'
import { Icon } from '../ui/Icon'
import { SoundSettings } from '../ui/SoundSettings'
import { CardBack, GameCard } from './Card'
import type { CardPreviewChange, HiddenCardPreviewChange } from './Card'
import { AI_AVATAR, CARD_BACKS, PLAYER_AVATAR } from './cardArt'
import { DiscardPile, Pile } from './Pile'
import { projectVisualGame } from './visualState'

type Choice = null | { type: 'number' | 'name' | 'egg' | 'monk' | 'monkNumber' | 'monkBlacksmith' | 'monkHero' | 'monkHolySword' | 'skeleton' | 'holySword' | 'fireDragon'; card: CardData }
type Actor = 'player' | 'ai'

const HERO_KEYS = new Set(['hero4', 'hero5', 'hero_crest'])
const CONFIRMED_TARGET_PLAY_KEYS = new Set(['blacksmith', 'hero4', 'hero5', 'hero_crest', 'dragonfire'])
const PHASE_NAME = { prepare: '准备阶段', main: '主要阶段', discard: '结束阶段' }
const FIELD_LIMIT = 5
const FIELD_SLOTS = Array.from({ length: FIELD_LIMIT }, (_, index) => index)
const DRAW_MOTION_DURATION = 760
const TAVERN_REFILL_DURATION = 620
const EVENT_DURATION: Record<Exclude<ActionEvent['type'], 'notice'>, number> = { deal: 560, reveal: 360, starter: 900, draw: DRAW_MOTION_DURATION, play: 620, effect: 620, discard: 620, move: 620, tap: 520, coin: 1050, activate: 920, turn: 680, trigger: 940, phase: 720 }
const CARD_MOTION_EVENTS = new Set<ActionEvent['type']>(['draw', 'play', 'effect', 'discard', 'move'])
const FIELD_DISPLACEMENT_EVENTS = new Set<ActionEvent['type']>(['move', 'play'])

type PreviewItem = { kind: 'card'; card: CardData } | { kind: 'hidden'; card: HiddenCard }
type ActionCue = { key: string; label: '打出' | '抽牌'; left: number; top: number }
type CardFaction = 'royal' | 'monster' | 'tavern'
type DiscardFaction = Exclude<CardFaction, 'tavern'>
type VisualPhase = 'prepare' | 'main' | 'end'

function eventFaction(event: ActionEvent): CardFaction {
  if (event.source?.startsWith('tavern')) return 'tavern'
  return event.source === 'monster' ? 'monster' : 'royal'
}

function CardInspector({ preview, resolving }: { preview: PreviewItem | null; resolving: boolean }) {
  return <aside className={`card-inspector story-panel ${resolving ? 'is-resolving' : ''}`} aria-label="卡牌详情栏">
    <header><span>{resolving ? '效果处理中' : '卡牌详情'}</span><i /></header>
    <div className="card-inspector-stage">
      {preview?.kind === 'card' ? <GameCard card={preview.card} size="detail" decorative /> : preview?.kind === 'hidden' ? <div className={`inspector-card-back source-${preview.card.source}`}><img src={CARD_BACKS[preview.card.source]} alt="隐藏卡牌牌背" /><strong>隐藏手牌</strong><span>只能确认这张牌所属的阵营，牌面仍对你保密。</span></div> : <div className="inspector-empty"><Icon name="spark" size={32} /><strong>查看卡牌</strong><span>悬停或聚焦任意公开卡牌，这里会显示完整牌面与效果。</span></div>}
    </div>
    <footer>{resolving ? '来源牌会先闪烁，再执行结算' : '选中的牌会保持显示，方便确认效果'}</footer>
  </aside>
}

function PhaseRail({ actor, phase, points, active, canEnd, recommendEnd, hasOptionalAction, onEnd }: { actor: Actor; phase: VisualPhase; points: number; active: boolean; canEnd: boolean; recommendEnd: boolean; hasOptionalAction: boolean; onEnd: () => void }) {
  const order: VisualPhase[] = ['prepare', 'main', 'end']
  const phaseLabel = { prepare: '准备阶段', main: '主要阶段', end: '结束阶段' }
  const currentIndex = order.indexOf(phase)
  const hint = !active ? '' : recommendEnd
    ? hasOptionalAction ? '仍有可用操作\n也可结束阶段' : '行动点已用完\n点击结束阶段'
    : canEnd ? '点击结束阶段' : phase === 'main' ? `${points}/2 AP` : ''
  return <aside className={`phase-rail ${active ? `turn-${actor}` : 'is-neutral'}`} aria-label={active ? `${actor === 'player' ? '玩家' : '电脑'}回合阶段` : '开局准备阶段'}>
    <span className="phase-owner">{active ? actor === 'player' ? '你的回合' : '电脑回合' : '开局准备'}</span>
    <div className="phase-track">
      {order.map((item, index) => item === 'end' ? <button key={item} type="button" className={`phase-node phase-${item} ${active && index < currentIndex ? 'is-done' : ''} ${active && item === phase ? 'is-current' : ''} ${recommendEnd ? 'is-recommended' : ''}`} disabled={!canEnd} onClick={onEnd} aria-describedby="phase-end-hint" aria-label={recommendEnd ? hasOptionalAction ? '行动点已用完，仍有可用操作，也可以进入结束阶段' : '行动点已用完，进入结束阶段' : canEnd ? '进入结束阶段并结束回合' : '结束阶段'}><span>{phaseLabel[item]}</span></button> : <div key={item} className={`phase-node phase-${item} ${active && index < currentIndex ? 'is-done' : ''} ${active && item === phase ? 'is-current' : ''}`}><span>{phaseLabel[item]}</span>{item === 'main' ? <small aria-label={`行动点 ${points}/2`}><i className={points > 0 ? 'filled' : ''} /><i className={points > 1 ? 'filled' : ''} /></small> : null}</div>)}
    </div>
    <small id="phase-end-hint" className={`phase-hint ${recommendEnd ? 'is-recommended' : ''}`} aria-live="polite">{hint}</small>
  </aside>
}

function EventCardBack({ event }: { event: ActionEvent }) {
  const faction = eventFaction(event)
  return <div className={`action-event-card-back source-${faction}`} aria-hidden="true"><img src={CARD_BACKS[faction]} alt="" draggable={false} /></div>
}

type MotionGeometry = { fromX: number; fromY: number; toX: number; toY: number; scale: number; width: number; height: number; fieldNameHeight?: string }
type MotionStyle = CSSProperties & Record<'--motion-from-x' | '--motion-from-y' | '--motion-to-x' | '--motion-to-y' | '--motion-from-scale' | '--motion-width' | '--motion-height', string> & { '--field-name-height'?: string }
type FieldDisplacement = {
  card: CardData
  owner: Actor
  fromSlot: number
  toSlot?: number
  destination?: 'royal_discard' | 'monster_discard'
}

function buildFieldDisplacementPlan(game: GameState, events: ActionEvent[]) {
  const byEventId = new Map<number, FieldDisplacement>()
  const concurrentDiscardEventIds = new Set<number>()

  events.forEach((event, index) => {
    if (!FIELD_DISPLACEMENT_EVENTS.has(event.type) || event.destination_zone !== 'field' || event.source_zone === 'field' || !event.card || event.field_slot === undefined) return
    const owner = event.destination_owner || event.source_owner || (event.actor === 'system' ? undefined : event.actor)
    if (!owner) return
    const visualBeforeMove = projectVisualGame(game, events.slice(0, index))
    const displacedCard = visualBeforeMove.fields[owner][event.field_slot]
    if (!displacedCard || displacedCard.uid === event.card.uid) return

    const nextSlot = event.field_slot + 1
    if (nextSlot < FIELD_LIMIT) {
      byEventId.set(event.id, { card: displacedCard, owner, fromSlot: event.field_slot, toSlot: nextSlot })
      return
    }

    const discardEvent = events.slice(index + 1).find(candidate => candidate.type === 'discard'
      && candidate.source_zone === 'field'
      && candidate.card?.uid === displacedCard.uid)
    if (!discardEvent) return
    const destination = displacedCard.faction === 'monster' ? 'monster_discard' : 'royal_discard'
    byEventId.set(event.id, { card: displacedCard, owner, fromSlot: event.field_slot, destination })
    concurrentDiscardEventIds.add(discardEvent.id)
  })

  return { byEventId, concurrentDiscardEventIds }
}

function elementRect(element: Element | null): DOMRect | null {
  return element?.getBoundingClientRect() || null
}

function tavernSourceIndex(event: ActionEvent) {
  if (!event.source?.startsWith('tavern:')) return -1
  const index = Number(event.source.split(':')[1])
  return Number.isInteger(index) ? index : -1
}

function CardMotion({ event }: { event: ActionEvent }) {
  const [geometry, setGeometry] = useState<MotionGeometry | null>(null)
  const hiddenDrawCard = event.type === 'draw' && event.actor === 'ai'
    ? event.hidden_card || (event.card ? { uid: event.card.uid, hidden: true as const, source: eventFaction(event) } : undefined)
    : undefined
  const motionUid = hiddenDrawCard?.uid || event.card?.uid

  useLayoutEffect(() => {
    if (!motionUid) {
      setGeometry(null)
      return
    }
    const uid = CSS.escape(motionUid)
    let fromRect: DOMRect | null = null
    let toRect: DOMRect | null = null

    if (event.type === 'draw') {
      const owner = event.actor === 'ai' ? 'ai' : 'player'
      const handCard = document.querySelector(`[data-hand-owner="${owner}"] [data-card-uid="${uid}"]`)
      const handZone = document.querySelector(`[data-hand-owner="${owner}"]`)
      const tavernIndex = tavernSourceIndex(event)
      const source = tavernIndex >= 0
        ? document.querySelector(`.tavern-draw-card:nth-child(${tavernIndex + 1}) .game-card`) || document.querySelector('.tavern-faceup')
        : document.querySelector(`.pile-${eventFaction(event)} .pile-stack`)
      fromRect = elementRect(source)
      toRect = elementRect(handCard) || elementRect(handZone)
    } else {
      const sourceOwner = event.source_owner || (event.actor === 'system' ? undefined : event.actor)
      const destinationOwner = event.destination_owner || sourceOwner
      const sourceZone = event.source_zone || (event.type === 'play' ? 'hand' : 'field')
      const destinationZone = event.destination_zone || event.destination || (event.type === 'discard' ? event.destination : 'field')
      const zoneRect = (zone: string | undefined, owner: Actor | undefined) => {
        if (zone === 'hand' && owner) {
          const hand = document.querySelector(`[data-hand-owner="${owner}"]`)
          const card = hand?.querySelector(`[data-card-uid="${uid}"]`) || null
          return elementRect(card || hand)
        }
        if (zone === 'field' && owner) {
          const field = document.querySelector(`[data-field-owner="${owner}"]`)
          const card = field?.querySelector(`[data-card-uid="${uid}"]`) || null
          const slot = event.field_slot === undefined ? null : field?.querySelector(`[data-field-slot="${event.field_slot}"]`) || null
          return elementRect(card || slot || field)
        }
        if (zone === 'royal_discard' || zone === 'monster_discard') {
          const faction = zone.startsWith('monster') ? 'monster' : 'royal'
          return elementRect(document.querySelector(`.discard-${faction} .discard-slot`))
        }
        if (zone === 'royal_deck' || zone === 'monster_deck') {
          const faction = zone.startsWith('monster') ? 'monster' : 'royal'
          return elementRect(document.querySelector(`.pile-${faction} .pile-stack`))
        }
        if (zone === 'tavern_faceup') {
          const tavernIndex = tavernSourceIndex(event)
          return elementRect(tavernIndex >= 0 ? document.querySelector(`.tavern-draw-card:nth-child(${tavernIndex + 1}) .game-card`) : document.querySelector('.tavern-faceup'))
        }
        return null
      }
      fromRect = zoneRect(sourceZone, sourceOwner)
      toRect = zoneRect(destinationZone, destinationOwner)
    }
    if (!fromRect || !toRect) {
      setGeometry(null)
      return
    }
    const width = toRect.width
    const height = toRect.height
    const fieldContext = document.querySelector(`[data-field-owner="${event.destination_owner || event.source_owner || event.actor}"]`) || document.querySelector('.storybook-shell')
    const fieldNameHeight = fieldContext ? getComputedStyle(fieldContext).getPropertyValue('--field-name-height').trim() : ''
    setGeometry({
      fromX: fromRect.left + (fromRect.width - width) / 2,
      fromY: fromRect.top + (fromRect.height - height) / 2,
      toX: toRect.left,
      toY: toRect.top,
      scale: Math.min(fromRect.width / width, fromRect.height / height),
      width,
      height,
      fieldNameHeight: fieldNameHeight || '22px',
    })
  }, [event.actor, event.card, event.destination, event.destination_owner, event.destination_zone, event.field_slot, event.hidden_card, event.source, event.source_owner, event.source_zone, event.type, motionUid])

  if (!motionUid || !geometry) return null
  const style: MotionStyle = {
    '--motion-from-x': `${geometry.fromX}px`,
    '--motion-from-y': `${geometry.fromY}px`,
    '--motion-to-x': `${geometry.toX}px`,
    '--motion-to-y': `${geometry.toY}px`,
    '--motion-from-scale': String(geometry.scale),
    '--motion-width': `${geometry.width}px`,
    '--motion-height': `${geometry.height}px`,
    '--field-name-height': geometry.fieldNameHeight,
  }
  return createPortal(
    <div className={`card-motion-layer motion-${event.type}`} aria-live="polite" aria-atomic="true">
      <div className="card-motion-card" style={style} aria-hidden="true">{hiddenDrawCard
        ? <div className={`game-card card-back source-${hiddenDrawCard.source}`} data-card-uid={hiddenDrawCard.uid}><img className="card-back-image" src={CARD_BACKS[hiddenDrawCard.source]} alt="" draggable={false} /></div>
        : event.card ? <GameCard card={event.card} size="field" decorative /> : null}</div>
      <span className="sr-only">{event.message}</span>
    </div>,
    document.body,
  )
}

function FieldDisplacementMotion({ eventId, displacement }: { eventId: number; displacement: FieldDisplacement }) {
  const [geometry, setGeometry] = useState<MotionGeometry | null>(null)

  useLayoutEffect(() => {
    const field = document.querySelector(`[data-field-owner="${displacement.owner}"]`)
    const uid = CSS.escape(displacement.card.uid)
    const source = field?.querySelector(`[data-card-uid="${uid}"]`)
      || field?.querySelector(`[data-field-slot="${displacement.fromSlot}"]`)
      || null
    const destination = displacement.toSlot === undefined
      ? document.querySelector(`.discard-${displacement.destination?.startsWith('monster') ? 'monster' : 'royal'} .discard-slot`)
      : field?.querySelector(`[data-field-slot="${displacement.toSlot}"]`) || null
    const fromRect = elementRect(source)
    const toRect = elementRect(destination)
    if (!fromRect || !toRect) {
      setGeometry(null)
      return
    }
    const fieldNameHeight = field ? getComputedStyle(field).getPropertyValue('--field-name-height').trim() : ''
    setGeometry({
      fromX: fromRect.left,
      fromY: fromRect.top,
      toX: toRect.left,
      toY: toRect.top,
      scale: Math.min(fromRect.width / toRect.width, fromRect.height / toRect.height),
      width: toRect.width,
      height: toRect.height,
      fieldNameHeight: fieldNameHeight || '22px',
    })
  }, [displacement, eventId])

  if (!geometry) return null
  const style: MotionStyle = {
    '--motion-from-x': `${geometry.fromX}px`,
    '--motion-from-y': `${geometry.fromY}px`,
    '--motion-to-x': `${geometry.toX}px`,
    '--motion-to-y': `${geometry.toY}px`,
    '--motion-from-scale': String(geometry.scale),
    '--motion-width': `${geometry.width}px`,
    '--motion-height': `${geometry.height}px`,
    '--field-name-height': geometry.fieldNameHeight,
  }
  const exitsField = displacement.toSlot === undefined
  return createPortal(
    <div className={`card-motion-layer ${exitsField ? 'motion-field-exit' : 'motion-field-shift'}`} data-motion-kind={exitsField ? 'field-exit' : 'field-shift'} data-motion-card-uid={displacement.card.uid} aria-live="polite" aria-atomic="true">
      <div className="card-motion-card" style={style} aria-hidden="true"><GameCard card={displacement.card} size="field" decorative /></div>
      <span className="sr-only">“{displacement.card.name}”{exitsField ? '同步进入弃牌区' : '同步向右移动一个牌槽'}</span>
    </div>,
    document.body,
  )
}

type CoinGainGeometry = { left: number; top: number; side: 'left' | 'right' }

function CoinGainMotion({ event }: { event: ActionEvent }) {
  const [geometry, setGeometry] = useState<CoinGainGeometry | null>(null)

  useLayoutEffect(() => {
    if (!event.card) {
      setGeometry(null)
      return
    }
    const uid = CSS.escape(event.card.uid)
    const source = document.querySelector(`[data-field-owner] .field-card-layer [data-card-uid="${uid}"]`)
    const rect = elementRect(source)
    if (!rect) {
      setGeometry(null)
      return
    }
    const gap = 18
    const estimatedWidth = 92
    const side = rect.right + gap + estimatedWidth > window.innerWidth ? 'left' : 'right'
    setGeometry({
      left: side === 'right' ? rect.right + gap : rect.left - gap,
      top: rect.top + rect.height / 2,
      side,
    })
  }, [event.card, event.id])

  if (!geometry) return null
  return createPortal(
    <div
      className={`field-coin-gain-feedback is-${geometry.side}`}
      data-motion-kind="coin-gain"
      data-motion-card-uid={event.card?.uid}
      style={{ left: geometry.left, top: geometry.top }}
      aria-live="polite"
      aria-atomic="true"
    >
      <span aria-hidden="true"><Icon name="coin" size={46} />+{event.amount || 1}</span>
      <span className="sr-only">{event.message}</span>
    </div>,
    document.body,
  )
}

function TavernRefillMotion({ event }: { event: ActionEvent }) {
  const [started, setStarted] = useState(false)
  const [geometry, setGeometry] = useState<MotionGeometry | null>(null)
  const replacement = event.replacement_card
  const tavernIndex = tavernSourceIndex(event)

  useEffect(() => {
    if (!replacement || tavernIndex < 0) return
    const timer = window.setTimeout(() => setStarted(true), DRAW_MOTION_DURATION)
    return () => window.clearTimeout(timer)
  }, [event.id, replacement, tavernIndex])

  useLayoutEffect(() => {
    if (!started || !replacement || tavernIndex < 0) {
      setGeometry(null)
      return
    }
    const fromRect = elementRect(document.querySelector('.pile-tavern .pile-stack'))
    const toRect = elementRect(document.querySelector(`[data-tavern-slot="${tavernIndex}"]`))
    if (!fromRect || !toRect) {
      setGeometry(null)
      return
    }
    const width = toRect.width
    const height = toRect.height
    setGeometry({
      fromX: fromRect.left + (fromRect.width - width) / 2,
      fromY: fromRect.top + (fromRect.height - height) / 2,
      toX: toRect.left,
      toY: toRect.top,
      scale: Math.min(fromRect.width / width, fromRect.height / height),
      width,
      height,
    })
  }, [replacement, started, tavernIndex])

  if (!started || !replacement || !geometry) return null
  const style: MotionStyle = {
    '--motion-from-x': `${geometry.fromX}px`,
    '--motion-from-y': `${geometry.fromY}px`,
    '--motion-to-x': `${geometry.toX}px`,
    '--motion-to-y': `${geometry.toY}px`,
    '--motion-from-scale': String(geometry.scale),
    '--motion-width': `${geometry.width}px`,
    '--motion-height': `${geometry.height}px`,
  }
  return createPortal(
    <div className="card-motion-layer motion-tavern-refill" data-motion-kind="tavern-refill" aria-live="polite" aria-atomic="true">
      <div className="card-motion-card" style={style} aria-hidden="true">
        <div className="game-card card-back source-tavern"><img className="card-back-image" src={CARD_BACKS.tavern} alt="" draggable={false} /></div>
      </div>
      <span className="sr-only">酒馆正在补充新的公开牌</span>
    </div>,
    document.body,
  )
}

function ActionEventLayer({ events, index, displacement, skipEvent, effectsEnabled, onAdvance, onComplete }: { events: ActionEvent[]; index: number; displacement?: FieldDisplacement; skipEvent: boolean; effectsEnabled: boolean; onAdvance: (index: number) => void; onComplete: () => void }) {
  const event = events[index]
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  const sound = event ? soundForActionEvent(event) : null

  useEffect(() => {
    if (!effectsEnabled) {
      stopGameSounds()
      return
    }
    if (!skipEvent && sound) playGameSound(sound)
  }, [effectsEnabled, event?.id, skipEvent, sound])

  useEffect(() => {
    if (!event) {
      onComplete()
      return
    }
    if (event.type === 'notice') return
    const hasTavernRefill = event.type === 'draw' && tavernSourceIndex(event) >= 0 && Boolean(event.replacement_card)
    const duration = skipEvent ? 0 : reducedMotion ? 360 : EVENT_DURATION[event.type] + (hasTavernRefill ? TAVERN_REFILL_DURATION : 0)
    const timer = window.setTimeout(() => onAdvance(index + 1), duration)
    return () => window.clearTimeout(timer)
  }, [event, index, onAdvance, onComplete, reducedMotion, skipEvent])

  if (!event || event.type === 'notice' || skipEvent) return null
  const faction = eventFaction(event)
  const phaseLabel = event.phase === 'prepare' ? '准备阶段' : event.phase === 'main' ? '主要阶段' : '结束阶段'
  const banner = event.type === 'phase'
    ? <div className={`action-event-banner actor-${event.actor}`} aria-live="polite" aria-atomic="true"><strong>{phaseLabel}</strong></div>
    : null
  const isCardMotion = CARD_MOTION_EVENTS.has(event.type) && (event.type !== 'draw' || Boolean(event.card || event.hidden_card))
  const isFieldCoinGain = event.type === 'coin' && Boolean(event.card)

  return <>
    {isCardMotion ? <CardMotion key={event.id} event={event} /> : null}
    {displacement ? <FieldDisplacementMotion key={`displacement-${event.id}`} eventId={event.id} displacement={displacement} /> : null}
    {isFieldCoinGain ? <CoinGainMotion key={`coin-${event.id}`} event={event} /> : null}
    {!reducedMotion && event.type === 'draw' && event.replacement_card && tavernSourceIndex(event) >= 0 ? <TavernRefillMotion key={`refill-${event.id}`} event={event} /> : null}
    {event.type === 'tap' ? <span className="sr-only" aria-live="polite" aria-atomic="true">{event.message}</span> : null}
    {event.type !== 'reveal' && event.type !== 'phase' && event.type !== 'tap' && !isCardMotion && !isFieldCoinGain ? <div key={event.id} className={`action-event-layer event-${event.type} actor-${event.actor} source-${faction}`} aria-live="polite" aria-atomic="true">
      <div className="action-event-visual" aria-hidden="true">
        {event.card ? <div className="action-source-card"><GameCard card={event.card} size="field" decorative />{event.type === 'coin' ? <span className="action-event-coin"><Icon name="coin" size={46} />+{event.amount || 1}</span> : null}</div> : event.type === 'coin' ? <span className="action-event-coin"><Icon name="coin" size={46} />+{event.amount || 1}</span> : event.type === 'turn' || event.type === 'starter' ? <span className="action-event-spark"><Icon name="spark" size={48} /></span> : <EventCardBack event={event} />}
      </div>
    </div> : null}
    {banner}
  </>
}

function PlayerSeal({ actor, name, coins, active }: { actor: Actor; name: string; coins: number; active: boolean }) {
  return <div className={`player-seal seal-${actor} ${active ? 'is-active' : ''}`}>
    <span className="seal-avatar" aria-hidden="true"><img className="seal-avatar-image" src={actor === 'ai' ? AI_AVATAR : PLAYER_AVATAR} alt="" draggable={false} /></span>
    <span className="seal-copy"><small>{actor === 'ai' ? '电脑' : '你'}</small><strong>{name}</strong><b><Icon name="coin" size={14} />{coins}</b></span>
  </div>
}

function SharedSupply({ counts, tavern, royalDiscard, monsterDiscard, canDraw, canInspectDiscard, revealingTavern, motionHiddenUids, onDraw, onOpenDiscard, onCueEnter, onCueMove, onCueLeave, onPreviewChange }: {
  counts: Record<string, number>
  tavern: CardData[]
  royalDiscard: CardData | null
  monsterDiscard: CardData | null
  canDraw: boolean
  canInspectDiscard: boolean
  revealingTavern: boolean
  motionHiddenUids: Set<string>
  onDraw: (source: string) => void
  onOpenDiscard: (faction: DiscardFaction) => void
  onCueEnter: (key: string, label: ActionCue['label'], event: ReactMouseEvent<HTMLElement>) => void
  onCueMove: (event: ReactMouseEvent<HTMLElement>) => void
  onCueLeave: (key: string) => void
  onPreviewChange: CardPreviewChange
}) {
  return <aside className="shared-supply" aria-label="抽牌区与弃牌区">
    <section className="supply-panel draw-zone" aria-label="抽牌区">
      <header><i /><span>抽牌区</span><i /></header>
      <div className="draw-pile-row">
        <Pile label="皇室牌库" faction="royal" count={counts.royal_deck} onDraw={() => onDraw('royal')} disabled={!canDraw} onCueEnter={canDraw ? event => onCueEnter('draw:royal', '抽牌', event) : undefined} onCueMove={canDraw ? onCueMove : undefined} onCueLeave={() => onCueLeave('draw:royal')} />
        <Pile label="魔物牌库" faction="monster" count={counts.monster_deck} onDraw={() => onDraw('monster')} disabled={!canDraw} onCueEnter={canDraw ? event => onCueEnter('draw:monster', '抽牌', event) : undefined} onCueMove={canDraw ? onCueMove : undefined} onCueLeave={() => onCueLeave('draw:monster')} />
        <Pile label="酒馆牌库" faction="tavern" count={counts.tavern_deck} disabled />
      </div>
      <div className="tavern-market">
        <span>酒馆公开牌</span>
        <div className={`tavern-faceup ${revealingTavern ? 'is-opening-revealing' : ''}`} aria-label="酒馆公开牌">{tavern.map((card, index) => {
          const source = `tavern:${index}`
          const cueKey = `draw:${source}`
          return <div className="tavern-draw-card" data-tavern-slot={index} key={card.uid} onMouseEnter={canDraw ? event => onCueEnter(cueKey, '抽牌', event) : undefined} onMouseMove={canDraw ? onCueMove : undefined} onMouseLeave={() => onCueLeave(cueKey)}><GameCard card={card} size="field" disabled={!canDraw} motionHidden={motionHiddenUids.has(card.uid)} onPreviewChange={onPreviewChange} onClick={() => onDraw(source)} /></div>
        })}</div>
      </div>
    </section>
    <section className="supply-panel discard-zone" aria-label="弃牌区">
      <header><i /><span>弃牌区</span><i /></header>
      <div className="discard-pile-row">
        <DiscardPile label="皇室弃牌" faction="royal" card={royalDiscard} disabled={!canInspectDiscard} onOpen={() => onOpenDiscard('royal')} onPreviewChange={onPreviewChange} />
        <DiscardPile label="魔物弃牌" faction="monster" card={monsterDiscard} disabled={!canInspectDiscard} onOpen={() => onOpenDiscard('monster')} onPreviewChange={onPreviewChange} />
      </div>
    </section>
  </aside>
}

function GuardResponse({ pending, busy, onResolve }: {
  pending: PendingAction; busy: boolean; onResolve: (choice: string) => void
}) {
  const attackCard = pending.attack_card
  return <ConfirmationDialog title="是否使用卫兵？" message={`电脑打出了${attackCard ? `「${attackCard.name}」` : '攻击牌'}，是否使用「卫兵」无效这次攻击。`} busy={busy} onConfirm={() => onResolve('use')} onCancel={() => onResolve('pass')} />
}

function MageResponse({ pending, busy, hand, onPreviewChange, onResolve }: {
  pending: PendingAction
  busy: boolean
  hand: CardData[]
  onPreviewChange: CardPreviewChange
  onResolve: (choice: 'place' | 'pass', targetUid?: string) => void
}) {
  const [selectedUid, setSelectedUid] = useState<string | null>(null)
  const matches = hand.filter(card => pending.matches?.includes(card.uid))
  const selectedCard = matches.find(card => card.uid === selectedUid)
  return <SelectableCardDialog
    title={`电脑的法师宣言 Lv.${pending.number}`}
    instruction={`选择 1 张 Lv.${pending.number} 手牌放置到你的场上，或放弃并让电脑获得 1 枚金币。`}
    cards={matches}
    selectedUid={selectedUid}
    emptyMessage="当前没有可放置的对应等级手牌。"
    selectionHint={selectedCard ? `已选择「${selectedCard.name}」。` : '请选择要放置的手牌。'}
    actions={<>
      <button className="pixel-button primary" type="button" disabled={busy || !selectedCard} onClick={() => selectedCard && onResolve('place', selectedCard.uid)}>放置</button>
      <button className="pixel-button ghost" type="button" disabled={busy} onClick={() => onResolve('pass')}>放弃（电脑 +1 金）</button>
    </>}
    onSelect={setSelectedUid}
    onPreviewChange={onPreviewChange}
  />
}

function RevealedHandDialog({ cards, onComplete }: { cards: CardData[]; onComplete: () => void }) {
  return <Dialog
    title="查看电脑手牌"
    className="revealed-hand-dialog"
    actions={<button className="pixel-button primary" type="button" onClick={onComplete}>查看完毕</button>}
  >
    <p className="revealed-hand-instruction">这是电脑在场上牌回到手牌前的当前手牌。查看完毕后将继续结算蝙蝠效果。</p>
    {cards.length ? <div className="revealed-hand-list" role="list" aria-label={`电脑当前手牌 ${cards.length} 张`}>
      {cards.map(card => <div className="revealed-hand-card" role="listitem" aria-label={`${card.name}，${card.kind}`} key={card.uid}>
        <GameCard card={card} size="hand" decorative />
      </div>)}
    </div> : <p className="revealed-hand-empty">电脑当前没有手牌。</p>}
  </Dialog>
}

function SelectableCardDialog({ title, instruction, cards, selectedUid, selectedUids, emptyMessage, selectionHint, actions, onSelect, onPreviewChange, onClose }: {
  title: string; instruction?: string; cards: CardData[]; selectedUid?: string | null; selectedUids?: string[]
  emptyMessage: string; selectionHint?: string
  actions: ReactNode; onSelect: (uid: string | null) => void; onPreviewChange: CardPreviewChange; onClose?: () => void
}) {
  return <Dialog title={title} onClose={onClose} className="selectable-card-dialog" actions={<><p className="card-choice-hint" aria-live="polite">{selectionHint || '\u00a0'}</p>{actions}</>}>
    {instruction ? <p className="card-choice-instruction">{instruction}</p> : null}
    {cards.length ? <div className="discard-choice-list"><div className="discard-choice-track">{cards.map(card => {
      const selected = selectedUid === card.uid || Boolean(selectedUids?.includes(card.uid))
      return <div className={`card-choice-option ${selected ? 'is-selected' : ''}`} key={card.uid}>
        <GameCard card={card} size="field" selected={selected} onPreviewChange={onPreviewChange} onClick={() => onSelect(selected ? null : card.uid)} />
      </div>
    })}</div></div> : <p className="muted">{emptyMessage}</p>}
  </Dialog>
}

function DiscardViewerDialog({ faction, cards, onPreviewChange, onClose }: {
  faction: DiscardFaction
  cards: CardData[]
  onPreviewChange: CardPreviewChange
  onClose: () => void
}) {
  const label = faction === 'royal' ? '皇室弃牌区' : '魔物弃牌区'
  const cardsFromTop = [...cards].reverse()
  return <Dialog title={`${label}（${cards.length} 张）`} onClose={onClose} className="discard-viewer-dialog" actions={<button className="pixel-button primary" type="button" onClick={onClose}>确认</button>}>
    <p className="card-choice-instruction">最左侧是当前堆顶，向右依次为更早弃掉的牌。</p>
    {cardsFromTop.length ? <div className="discard-choice-list" role="list" aria-label={`${label}共 ${cards.length} 张牌`}><div className="discard-choice-track">{cardsFromTop.map(card => <div className="card-choice-option" role="listitem" key={card.uid}>
      <GameCard card={card} size="field" onPreviewChange={onPreviewChange} />
    </div>)}</div></div> : <p className="muted">当前弃牌区为空。</p>}
  </Dialog>
}

export function Battle({ game, playerName, busy, events, openingRevealed, musicEnabled, effectsEnabled, onMusicEnabledChange, onEffectsEnabledChange, onEventsComplete, onAction, onOpenRules, onHome }: {
  game: GameState; playerName: string; busy: boolean
  events: ActionEvent[]; openingRevealed: boolean; musicEnabled: boolean; effectsEnabled: boolean
  onMusicEnabledChange: (enabled: boolean) => void; onEffectsEnabledChange: (enabled: boolean) => void; onEventsComplete: () => void
  onAction: (action: Record<string, unknown>) => Promise<void>; onOpenRules: () => void; onHome: () => void
}) {
  const [selected, setSelected] = useState<string | null>(null)
  const [targets, setTargets] = useState<string[]>([])
  const [confirmingCard, setConfirmingCard] = useState<CardData | null>(null)
  const [choice, setChoice] = useState<Choice>(null)
  const [choiceTarget, setChoiceTarget] = useState<string | null>(null)
  const [monkPlayTarget, setMonkPlayTarget] = useState<CardData | null>(null)
  const [earlyEnd, setEarlyEnd] = useState(false)
  const [hoverPreview, setHoverPreview] = useState<PreviewItem | null>(null)
  const [lastPreview, setLastPreview] = useState<PreviewItem | null>(null)
  const [actionCue, setActionCue] = useState<ActionCue | null>(null)
  const [drawer, setDrawer] = useState<'help' | 'log' | null>(null)
  const [discardViewer, setDiscardViewer] = useState<DiscardFaction | null>(null)
  const [discardSelectionTurn, setDiscardSelectionTurn] = useState<number | null>(null)
  const [eventIndex, setEventIndex] = useState(0)
  const actionCueRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => () => stopGameSounds(), [])
  useEffect(() => setEventIndex(0), [events])

  const handlePreviewChange = useCallback<CardPreviewChange>((card) => {
    const next = card ? { kind: 'card' as const, card } : null
    setHoverPreview(next)
    if (next) setLastPreview(next)
  }, [])
  const handleHiddenPreviewChange = useCallback<HiddenCardPreviewChange>((card) => {
    const next = card ? { kind: 'hidden' as const, card } : null
    setHoverPreview(next)
    if (next) setLastPreview(next)
  }, [])

  const openingAnimating = game.opening_pending && !openingRevealed
  const currentEvent = events[eventIndex]
  const actionNotice = currentEvent?.type === 'notice' ? currentEvent : null
  const displacementPlan = useMemo(() => buildFieldDisplacementPlan(game, events), [events, game])
  const currentDisplacement = currentEvent ? displacementPlan.byEventId.get(currentEvent.id) : undefined
  const skipsConcurrentDiscard = Boolean(currentEvent && displacementPlan.concurrentDiscardEventIds.has(currentEvent.id))
  const visibleEvents = useMemo(() => events.slice(0, eventIndex + (currentEvent?.type === 'tap' || skipsConcurrentDiscard ? 1 : 0)), [currentEvent?.type, eventIndex, events, skipsConcurrentDiscard])
  const visualGame = useMemo(() => projectVisualGame(game, visibleEvents), [game, visibleEvents])
  const tapAnimation = currentEvent?.type === 'tap' && currentEvent.card
    ? { uid: currentEvent.card.uid, direction: currentEvent.tapped === false ? 'untap' as const : 'tap' as const }
    : null
  const currentMotionUid = currentEvent?.card?.uid || currentEvent?.hidden_card?.uid
  const keepsResolvedFieldCardVisible = currentEvent?.type === 'move'
    && currentEvent.source_zone === 'resolution'
    && currentEvent.destination_zone === 'field'
  const motionHiddenUids = useMemo(() => {
    const hidden = new Set<string>()
    if (currentMotionUid && currentEvent && CARD_MOTION_EVENTS.has(currentEvent.type) && !keepsResolvedFieldCardVisible) hidden.add(currentMotionUid)
    if (currentDisplacement) hidden.add(currentDisplacement.card.uid)
    return hidden
  }, [currentDisplacement, currentEvent, currentMotionUid, keepsResolvedFieldCardVisible])
  const displayFields = visualGame.fields
  const openingDisplayEnd = eventIndex + (currentEvent?.type === 'reveal' ? 1 : 0)
  const settledOpeningEvents = openingAnimating ? events.slice(0, openingDisplayEnd) : []
  const currentPlayerHandArrival = !openingAnimating && currentEvent?.destination_zone === 'hand' && currentEvent.destination_owner === 'player'
    ? currentEvent.card
    : undefined
  const currentAiHandArrival = !openingAnimating && currentEvent?.destination_zone === 'hand' && currentEvent.destination_owner === 'ai'
    ? currentEvent.hidden_card || (currentEvent.card ? { uid: currentEvent.card.uid, hidden: true as const, source: eventFaction(currentEvent) } : undefined)
    : undefined
  const displayPlayerHand = openingAnimating
    ? settledOpeningEvents.flatMap(event => event.type === 'deal' && event.actor === 'player' && event.card ? [event.card] : [])
    : currentPlayerHandArrival && !visualGame.hands.player.some(card => card.uid === currentPlayerHandArrival.uid) ? [...visualGame.hands.player, currentPlayerHandArrival] : visualGame.hands.player
  const displayAiHand: HiddenCard[] = openingAnimating
    ? settledOpeningEvents.flatMap(event => event.type === 'deal' && event.actor === 'ai'
      ? [{ uid: `opening-deal-${event.id}`, hidden: true as const, source: eventFaction(event) }]
      : [])
    : currentAiHandArrival && !visualGame.hands.ai.some(card => card.uid === currentAiHandArrival.uid) ? [...visualGame.hands.ai, currentAiHandArrival] : visualGame.hands.ai
  const displayTavern = openingAnimating
    ? settledOpeningEvents.flatMap(event => event.type === 'reveal' && event.card ? [event.card] : [])
    : visualGame.tavern_faceup
  const discardViewerCards = discardViewer === 'royal'
    ? visualGame.royal_discard
    : discardViewer === 'monster' ? visualGame.monster_discard : []
  const displayCounts = { ...visualGame.counts }
  if (openingAnimating) {
    for (const event of events.slice(openingDisplayEnd)) {
      if (event.type === 'deal' && (event.source === 'royal' || event.source === 'monster')) displayCounts[`${event.source}_deck`] += 1
      if (event.type === 'reveal') displayCounts.tavern_deck += 1
    }
  }

  const selectedCard = game.hands.player.find(card => card.uid === selected) || null
  const eventCard: PreviewItem | null = currentEvent?.type === 'draw' && currentEvent.actor === 'ai' && currentEvent.hidden_card
    ? { kind: 'hidden', card: currentEvent.hidden_card }
    : currentEvent?.card ? { kind: 'card', card: currentEvent.card } : null
  const guardPending = game.pending?.type === 'guard_trigger' ? game.pending : null
  const magePending = game.pending?.type === 'mage_pick' ? game.pending : null
  const pendingAttack = guardPending?.attack_card || magePending?.attack_card
  const pendingAttackPreview = pendingAttack ? { kind: 'card' as const, card: pendingAttack } : null
  const inspectorPreview: PreviewItem | null = eventCard || pendingAttackPreview || hoverPreview || (selectedCard ? { kind: 'card', card: selectedCard } : null) || lastPreview
  const visualTurn = useMemo(() => {
    let actor: Actor = openingAnimating ? game.starting_player : game.current_player
    let phase: VisualPhase = game.phase === 'discard' ? 'end' : game.phase
    let turnNumber = game.turn_number
    for (const event of events.slice(0, eventIndex + 1)) {
      if (event.actor !== 'system') actor = event.actor
      if (event.type === 'phase' && event.phase) phase = event.phase
      if (event.turn_number !== undefined) turnNumber = event.turn_number
    }
    return { actor, phase, turnNumber }
  }, [eventIndex, events, game.current_player, game.phase, game.starting_player, game.turn_number, openingAnimating])
  const visualPoints = currentEvent?.action_points ?? (openingAnimating ? 0 : game.action_points)
  const displayCoins = visualGame.coins
  const myTurn = !game.opening_pending && game.current_player === 'player' && !game.pending && game.status === 'playing'
  const canChooseDraw = myTurn && game.phase === 'main' && game.action_points > 0
  const hasOptionalAction = game.action_points === 0 && (Object.values(game.legal.playable).some(Boolean) || game.legal.activatable.length > 0)
  const targetIds = selected ? game.legal.targets[selected] || [] : []
  const showGuardResponse = Boolean(guardPending && events.length === 0)
  const showMageResponse = Boolean(magePending && events.length === 0)
  const discardPending = game.pending?.type === 'discard' ? game.pending : null
  const discardSelectionReady = Boolean(discardPending && events.length === 0 && discardSelectionTurn === game.turn_number)
  const monkChoiceCards = game.royal_discard.filter(card => card.level !== 1)
  const selectedMonkCard = monkChoiceCards.find(card => card.uid === choiceTarget) || null
  const selectedSkeletonCard = game.monster_discard.find(card => card.uid === choiceTarget) || null
  const selectedFieldTarget = game.fields.ai.find(card => card.uid === choiceTarget) || null
  const selectedNumber = choice?.type === 'number' && choiceTarget ? Number(choiceTarget) : null
  const selectedMonkNumber = choice?.type === 'monkNumber' && choiceTarget ? Number(choiceTarget) : null
  const selectedWitchName = choice?.type === 'name' ? choiceTarget : null
  const confirmingCanUseHolySword = Boolean(confirmingCard && HERO_KEYS.has(confirmingCard.key) && (game.legal.alternative_targets[confirmingCard.uid]?.length || 0) > 0 && game.fields.player.some(card => card.key === 'holy_sword' && !card.tapped))
  const selectedBlacksmithTargets = selectedCard?.key === 'blacksmith' ? game.hands.player.filter(card => targets.includes(card.uid)) : []
  const selectedMonkBlacksmithTargets = choice?.type === 'monkBlacksmith' ? game.hands.player.filter(card => targets.includes(card.uid)) : []
  const monkHeroTargetIds = monkPlayTarget ? game.legal.monk_targets[monkPlayTarget.uid] || [] : []
  const monkHeroTargets = game.hands.ai.filter(card => monkHeroTargetIds.includes(card.uid))
  const monkHeroAlternativeTargets = monkPlayTarget ? game.legal.monk_alternative_targets[monkPlayTarget.uid] || [] : []
  const monkPlayBlocked = !selectedMonkCard
    || !game.legal.monk_playable?.[selectedMonkCard.uid]

  const instruction = useMemo(() => {
    if (openingAnimating) return '正在按先手顺序逐张发牌…'
    if (events.length) return '正在展示行动结算…'
    if (game.pending) return game.pending.prompt
    if (game.current_player === 'ai') return '电脑正在思考…'
    if (game.phase === 'discard') return '回合结束前，请弃牌至 4 张'
    if (game.fields.player.length >= FIELD_LIMIT) return '你的场上区已满，当前不能打出任何牌'
    if (selectedCard?.key === 'blacksmith') return '再选择 2 张手牌，确认后一起放置'
    if (selectedCard && ['hero4', 'hero5', 'hero_crest'].includes(selectedCard.key)) return '选择一张带金色描边的电脑手牌牌背'
    if (selectedCard?.key === 'dragonfire') return '选择电脑场上的一张合法目标'
    if (selectedCard) return '查看效果并确认；确认前可以取消'
    return '选择手牌打出，或从公共补给带选择牌库抽牌'
  }, [events.length, game, openingAnimating, selectedCard])

  async function submit(action: Record<string, unknown>) {
    await onAction(action)
    setSelected(null)
    setTargets([])
    setConfirmingCard(null)
    setChoice(null)
    setChoiceTarget(null)
    setMonkPlayTarget(null)
  }

  function openChoice(type: NonNullable<Choice>['type'], card: CardData) {
    setChoiceTarget(null)
    setChoice({ type, card })
  }

  function closeChoice() {
    setChoice(null)
    setChoiceTarget(null)
    setMonkPlayTarget(null)
    setTargets([])
  }

  function submitMonkFreePlay(playParams: Record<string, unknown>) {
    if (!choice || !monkPlayTarget) return Promise.resolve()
    return submit({
      type: 'play',
      card_uid: choice.card.uid,
      params: { target_uid: monkPlayTarget.uid, mode: 'play', play_params: playParams },
    })
  }

  function beginMonkFreePlay(monk: CardData, target: CardData) {
    setMonkPlayTarget(target)
    setChoiceTarget(null)
    setTargets([])
    if (target.key === 'mage') return setChoice({ type: 'monkNumber', card: monk })
    if (target.key === 'blacksmith') return setChoice({ type: 'monkBlacksmith', card: monk })
    if (HERO_KEYS.has(target.key)) return setChoice({ type: 'monkHero', card: monk })
    void submit({ type: 'play', card_uid: monk.uid, params: { target_uid: target.uid, mode: 'play' } }).catch(() => undefined)
  }

  function enterTargetSelection(card: CardData) {
    setConfirmingCard(null)
    setSelected(card.uid)
    setTargets([])
  }

  function cancelTargetSelection() {
    setConfirmingCard(null)
    setSelected(null)
    setTargets([])
  }

  function cuePosition(event: ReactMouseEvent<HTMLElement>) {
    return {
      left: Math.min(event.clientX + 14, window.innerWidth - 78),
      top: Math.max(event.clientY - 12, 42),
    }
  }

  function showActionCue(key: string, label: ActionCue['label'], event: ReactMouseEvent<HTMLElement>) {
    setActionCue({ key, label, ...cuePosition(event) })
  }

  function moveActionCue(event: ReactMouseEvent<HTMLElement>) {
    if (!actionCueRef.current) return
    const position = cuePosition(event)
    actionCueRef.current.style.left = `${position.left}px`
    actionCueRef.current.style.top = `${position.top}px`
  }

  function hideActionCue(key: string) {
    setActionCue(current => current?.key === key ? null : current)
  }

  function selectHand(card: CardData) {
    setHoverPreview(null)
    setLastPreview({ kind: 'card', card })
    if (discardPending) {
      const count = discardPending.count || 1
      const nextTargets = targets.includes(card.uid)
        ? targets.filter(id => id !== card.uid)
        : targets.length < count ? [...targets, card.uid] : targets
      if (!targets.includes(card.uid) && nextTargets.length === count) {
        void submit({ type: 'resolve', card_uids: nextTargets }).catch(() => undefined)
      } else {
        setTargets(nextTargets)
      }
      return
    }
    if (selectedCard?.key === 'blacksmith' && card.uid !== selectedCard.uid) {
      setTargets(current => current.includes(card.uid) ? current.filter(id => id !== card.uid) : current.length < 2 ? [...current, card.uid] : current)
      return
    }
  }

  function beginPlay(card: CardData) {
    setActionCue(null)
    setHoverPreview(null)
    setLastPreview({ kind: 'card', card })
    if (!myTurn || game.phase !== 'main' || busy || !game.legal.playable[card.uid]) return

    setSelected(null)
    setTargets([])
    setConfirmingCard(null)
    if (card.key === 'mage') return openChoice('number', card)
    if (card.key === 'witch') return openChoice('name', card)
    if (card.key === 'dragon_egg') return openChoice('egg', card)
    if (card.key === 'monk') return openChoice('monk', card)
    if (card.key === 'skeleton') return openChoice('skeleton', card)
    if (CONFIRMED_TARGET_PLAY_KEYS.has(card.key)) return setConfirmingCard(card)
    void submit({ type: 'play', card_uid: card.uid, params: {} }).catch(() => undefined)
  }

  function handleHandClick(card: CardData) {
    if (selectedCard?.uid === card.uid) {
      cancelTargetSelection()
      return
    }
    if (discardPending) {
      if (!discardSelectionReady || busy) return
      selectHand(card)
      return
    }
    if (selectedCard?.key === 'blacksmith' && card.uid !== selectedCard.uid) {
      selectHand(card)
      return
    }
    if (selectedCard) return
    beginPlay(card)
  }

  function drawFrom(source: string) {
    if (!canChooseDraw || busy) return
    setActionCue(null)
    setHoverPreview(null)
    setSelected(null)
    setTargets([])
    setConfirmingCard(null)
    void submit({ type: 'draw', source }).catch(() => undefined)
  }

  function requestEndTurn() {
    if (!myTurn || game.phase !== 'main' || busy) return
    if (game.action_points > 0) setEarlyEnd(true)
    else void submit({ type: 'end_turn', confirmed: true })
  }

  return <main className="storybook-shell">
    <div className="storybook-background" />

    <header className="story-toolbar">
      <button className="story-brand" onClick={onHome}><span>✦</span><strong>小传说·对决</strong></button>
      <div className="turn-chapter"><span>第 {Math.max(visualTurn.turnNumber, 1)} 回合</span><i /><strong>{openingAnimating ? '开局准备' : visualTurn.phase === 'end' ? '结束阶段' : PHASE_NAME[visualTurn.phase]}</strong><em>{openingAnimating ? '确定先手并发牌' : visualTurn.actor === 'player' ? '你的行动' : '电脑行动'}</em></div>
      <nav><SoundSettings musicEnabled={musicEnabled} effectsEnabled={effectsEnabled} onMusicEnabledChange={onMusicEnabledChange} onEffectsEnabledChange={onEffectsEnabledChange} /><button className={`story-icon-button ${drawer === 'help' ? 'is-active' : ''}`} onClick={() => setDrawer(current => current === 'help' ? null : 'help')} aria-label="当前可以做什么"><Icon name="help" /></button><button className={`story-icon-button ${drawer === 'log' ? 'is-active' : ''}`} onClick={() => setDrawer(current => current === 'log' ? null : 'log')} aria-label="打开战斗日志"><Icon name="log" /></button><button className="story-icon-button" onClick={onOpenRules} aria-label="规则说明" disabled={game.opening_pending || events.length > 0}><Icon name="book" /></button><button className="story-icon-button" onClick={onHome} aria-label="返回首页"><Icon name="home" /></button></nav>
    </header>

    <div className="storybook-layout">
      <section className="duelist-sidebar" aria-label="双方状态与卡牌详情">
        <PlayerSeal actor="ai" name="标准对手" coins={displayCoins.ai} active={!openingAnimating && visualTurn.actor === 'ai'} />
        <CardInspector preview={inspectorPreview} resolving={Boolean(currentEvent?.card || currentEvent?.hidden_card)} />
        <PlayerSeal actor="player" name={playerName} coins={displayCoins.player} active={!openingAnimating && visualTurn.actor === 'player'} />
      </section>
      <PhaseRail actor={visualTurn.actor} phase={visualTurn.phase} points={visualPoints} active={!openingAnimating} canEnd={myTurn && game.phase === 'main' && !busy} recommendEnd={myTurn && game.phase === 'main' && game.action_points === 0 && !busy && !selectedCard && !confirmingCard && !choice} hasOptionalAction={hasOptionalAction} onEnd={requestEndTurn} />
      <section className="unified-battlefield" aria-label="统一魔法战场">
        <div className="arena-vignette" />
        {events.length ? <ActionEventLayer events={events} index={eventIndex} displacement={currentDisplacement} skipEvent={skipsConcurrentDiscard} effectsEnabled={effectsEnabled} onAdvance={setEventIndex} onComplete={onEventsComplete} /> : null}
        {actionNotice ? actionNotice.revealed_cards !== undefined
          ? createPortal(<RevealedHandDialog cards={actionNotice.revealed_cards} onComplete={() => setEventIndex(current => current + 1)} />, document.body)
          : <Dialog title={actionNotice.title || '对方行动'} actions={<button className="pixel-button primary" type="button" onClick={() => setEventIndex(current => current + 1)}>确认</button>}><p>{actionNotice.message}</p></Dialog>
          : null}
        {showGuardResponse && guardPending ? <GuardResponse pending={guardPending} busy={busy} onResolve={choiceValue => submit({ type: 'resolve', choice: choiceValue })} /> : null}

        <div className="opponent-hand-arc" data-hand-owner="ai" aria-label={`电脑手牌 ${displayAiHand.length} 张`}>
          {displayAiHand.map(card => {
            const selectable = Boolean(selectedCard && HERO_KEYS.has(selectedCard.key) && targetIds.includes(card.uid))
            return <div className={`opponent-card-wrap ${openingAnimating ? 'is-opening-dealt' : ''} ${motionHiddenUids.has(card.uid) ? 'is-motion-hidden' : ''}`} key={card.uid}><CardBack card={card} selectable={selectable} onPreviewChange={handleHiddenPreviewChange} onClick={() => selectedCard && targetIds.includes(card.uid) ? submit({ type: 'play', card_uid: selectedCard.uid, params: { target_uid: card.uid } }) : undefined} /></div>
          })}
        </div>

        <section className="field-zone opponent-field-zone" data-field-owner="ai" aria-label="电脑场上区">
          <header><span>电脑场上区</span><i /></header>
          <div className="field-card-row">
            <div className="field-slot-grid" aria-hidden="true">{FIELD_SLOTS.map(slot => <span className="field-slot" data-field-slot={slot} key={slot} />)}</div>
            <div className="field-card-layer">{displayFields.ai.map(card => <GameCard key={card.uid} card={card} size="field" motionHidden={motionHiddenUids.has(card.uid)} coinGaining={currentEvent?.type === 'coin' && currentEvent.card?.uid === card.uid} tapAnimation={tapAnimation?.uid === card.uid ? tapAnimation.direction : undefined} target={selectedCard?.key === 'dragonfire' && targetIds.includes(card.uid)} onPreviewChange={handlePreviewChange} onClick={() => selectedCard?.key === 'dragonfire' && targetIds.includes(card.uid) ? submit({ type: 'play', card_uid: selectedCard.uid, params: { target_uid: card.uid } }) : undefined} />)}</div>
          </div>
        </section>

        <div className="duel-seam" aria-hidden="true"><i /><span /><i /></div>

        <section className="field-zone player-field-zone" data-field-owner="player" aria-label="你的场上区">
          <header><span>你的场上区</span><i /></header>
          <div className="field-card-row">
            <div className="field-slot-grid" aria-hidden="true">{FIELD_SLOTS.map(slot => <span className="field-slot" data-field-slot={slot} key={slot} />)}</div>
            <div className="field-card-layer">{displayFields.player.map(card => <GameCard key={card.uid} card={card} size="field" motionHidden={motionHiddenUids.has(card.uid)} coinGaining={currentEvent?.type === 'coin' && currentEvent.card?.uid === card.uid} tapAnimation={tapAnimation?.uid === card.uid ? tapAnimation.direction : undefined} target={game.legal.activatable.includes(card.uid)} onPreviewChange={handlePreviewChange} onClick={() => game.legal.activatable.includes(card.uid) ? (card.key === 'fire_dragon' ? openChoice('fireDragon', card) : submit({ type: 'activate', card_uid: card.uid, params: {} })) : undefined} />)}</div>
          </div>
        </section>

        <div className="storybook-hand" data-hand-owner="player" aria-label={`你的手牌 ${displayPlayerHand.length} 张`}>{displayPlayerHand.map(card => {
          const canShowPlayCue = myTurn && game.phase === 'main' && !busy && !selectedCard && !confirmingCard && !choice && Boolean(game.legal.playable[card.uid])
          const canSelectForDiscard = Boolean(discardPending && discardSelectionReady && !busy)
          const canSelectForBlacksmith = Boolean(selectedCard?.key === 'blacksmith' && selectedCard.uid !== card.uid && !busy)
          const canCancelTargetSelection = Boolean(selectedCard?.uid === card.uid && !busy)
          const canInteract = canShowPlayCue || canSelectForDiscard || canSelectForBlacksmith || canCancelTargetSelection
          const isHandChoiceSelected = targets.includes(card.uid)
          const isBlacksmithTarget = selectedCard?.key === 'blacksmith' && targetIds.includes(card.uid)
          return <div
            className={`hand-card-wrap ${canInteract ? 'is-interactive' : ''} ${isHandChoiceSelected ? 'is-choice-selected' : ''} ${canShowPlayCue ? 'is-playable' : ''} ${openingAnimating ? 'is-opening-dealt' : ''} ${motionHiddenUids.has(card.uid) ? 'is-motion-hidden' : ''}`}
            key={card.uid}
            data-playable={canShowPlayCue ? 'true' : undefined}
            onMouseEnter={canShowPlayCue ? event => showActionCue(`play:${card.uid}`, '打出', event) : !canInteract ? () => handlePreviewChange(card) : undefined}
            onMouseMove={canShowPlayCue ? moveActionCue : undefined}
            onMouseLeave={() => { hideActionCue(`play:${card.uid}`); if (!canInteract) handlePreviewChange(null) }}
          ><GameCard card={card} selected={selected === card.uid || isHandChoiceSelected} disabled={!canInteract} target={isBlacksmithTarget || isHandChoiceSelected} ariaLabel={discardSelectionReady ? `${card.name}，点击弃置` : undefined} onPreviewChange={handlePreviewChange} onClick={canInteract ? () => handleHandClick(card) : undefined} /></div>
        })}</div>
      </section>
      <SharedSupply counts={displayCounts} tavern={displayTavern} royalDiscard={visualGame.royal_discard_top} monsterDiscard={visualGame.monster_discard_top} canDraw={canChooseDraw && !busy} canInspectDiscard={!busy} revealingTavern={openingAnimating && currentEvent?.type === 'reveal'} motionHiddenUids={motionHiddenUids} onDraw={drawFrom} onOpenDiscard={setDiscardViewer} onCueEnter={showActionCue} onCueMove={moveActionCue} onCueLeave={hideActionCue} onPreviewChange={handlePreviewChange} />
    </div>

    {drawer ? <div className="battle-drawer-backdrop" onClick={() => setDrawer(null)}><aside className={`battle-drawer story-panel drawer-${drawer}`} onClick={event => event.stopPropagation()} aria-label={drawer === 'help' ? '当前可以做什么' : '战斗日志'}><header><div><span>{drawer === 'help' ? '行动提示' : '对局记录'}</span><strong>{drawer === 'help' ? '当前可以做什么' : '战斗日志'}</strong></div><button className="story-icon-button" type="button" onClick={() => setDrawer(null)} aria-label="关闭"><Icon name="close" /></button></header>{drawer === 'help' ? <div className="drawer-help"><p>{instruction}</p><dl><div><dt>当前阶段</dt><dd>{visualTurn.phase === 'end' ? '结束阶段' : PHASE_NAME[visualTurn.phase]}</dd></div><div><dt>行动点</dt><dd>{visualPoints}/2</dd></div><div><dt>结束回合</dt><dd>点击左侧阶段栏的“结束阶段”</dd></div></dl></div> : <div className="drawer-log">{game.log.slice().reverse().map((entry, index) => <p key={`${entry.id}-${index}`} className={`tone-${entry.tone}`}><span>{String(game.log.length - index).padStart(2, '0')}</span>{entry.message}</p>)}</div>}</aside></div> : null}

    {discardPending && events.length === 0 && !discardSelectionReady ? <ConfirmationDialog title="结束阶段" message={discardPending.prompt} busy={busy} confirmLabel="确认" onConfirm={() => setDiscardSelectionTurn(game.turn_number)} /> : null}
    {showMageResponse && magePending ? <MageResponse pending={magePending} busy={busy} hand={game.hands.player} onPreviewChange={handlePreviewChange} onResolve={(response, targetUid) => void submit({ type: 'resolve', choice: response, ...(targetUid ? { target_uid: targetUid } : {}) }).catch(() => undefined)} /> : null}
    {earlyEnd ? <ConfirmationDialog title="是否提前结束回合？" message={`你还有 ${game.action_points} 个行动点，提前结束后将立即进入结束阶段且不能撤销。`} busy={busy} onConfirm={() => { setEarlyEnd(false); void submit({ type: 'end_turn', confirmed: true }) }} onCancel={() => setEarlyEnd(false)} /> : null}
    {confirmingCard ? <ConfirmationDialog
      title={`打出${confirmingCard.name}？`}
      message={confirmingCard.key === 'dragonfire' ? '请选择对手场上一张牌。' : confirmingCard.key === 'blacksmith' ? '请选择两张其他手牌。' : '请选择电脑的一张合法手牌。'}
      busy={busy}
      confirmLabel="确认"
      additionalActions={confirmingCanUseHolySword ? <button className="pixel-button ghost" type="button" disabled={busy} onClick={() => { const card = confirmingCard; setConfirmingCard(null); openChoice('holySword', card) }}>改用圣剑</button> : undefined}
      onConfirm={() => enterTargetSelection(confirmingCard)}
    /> : null}
    {selectedCard?.key === 'blacksmith' && selectedBlacksmithTargets.length === 2 ? <ConfirmationDialog
      title="确认放置？"
      message={`将「${selectedBlacksmithTargets[0].name}」和「${selectedBlacksmithTargets[1].name}」放置到你的场上。`}
      busy={busy}
      confirmLabel="确认"
      onConfirm={() => submit({ type: 'play', card_uid: selectedCard.uid, params: { card_uids: targets } })}
    /> : null}
    {choice?.type === 'number' ? <Dialog title="法师宣言等级" onClose={closeChoice}><div className="mage-choice-content"><p>请选择一个数字。</p><div className="choice-grid mage-number-grid">{[1, 2, 3, 4].map(number => <button className={`choice-button mage-number-choice ${selectedNumber === number ? 'is-selected' : ''}`} type="button" aria-pressed={selectedNumber === number} key={number} onClick={() => setChoiceTarget(String(number))}>{number}</button>)}</div><div className="mage-choice-confirm"><button className="pixel-button primary" type="button" disabled={busy || selectedNumber === null} onClick={() => selectedNumber !== null && submit({ type: 'play', card_uid: choice.card.uid, params: { number: selectedNumber } })}>确认</button><button className="pixel-button ghost" type="button" disabled={busy} onClick={closeChoice}>取消</button></div></div></Dialog> : null}
    {choice?.type === 'monkNumber' ? <Dialog title="法师宣言等级" onClose={closeChoice}><div className="mage-choice-content"><p>请选择一个数字。</p><div className="choice-grid mage-number-grid">{[1, 2, 3, 4].map(number => <button className={`choice-button mage-number-choice ${selectedMonkNumber === number ? 'is-selected' : ''}`} type="button" aria-pressed={selectedMonkNumber === number} key={number} onClick={() => setChoiceTarget(String(number))}>{number}</button>)}</div><div className="mage-choice-confirm"><button className="pixel-button primary" type="button" disabled={busy || selectedMonkNumber === null} onClick={() => selectedMonkNumber !== null && void submitMonkFreePlay({ number: selectedMonkNumber }).catch(() => undefined)}>确认</button><button className="pixel-button ghost" type="button" disabled={busy} onClick={closeChoice}>取消</button></div></div></Dialog> : null}
    {choice?.type === 'name' ? <Dialog title="女巫宣言牌名" onClose={closeChoice} actions={<><button className="pixel-button primary" type="button" disabled={busy || !selectedWitchName} onClick={() => selectedWitchName && submit({ type: 'play', card_uid: choice.card.uid, params: { card_name: selectedWitchName } })}>确认</button><button className="pixel-button ghost" type="button" disabled={busy} onClick={closeChoice}>取消</button></>}><div className="name-grid">{game.card_names.map(name => <button className={`choice-button name-choice ${selectedWitchName === name ? 'is-selected' : ''}`} type="button" aria-pressed={selectedWitchName === name} key={name} onClick={() => setChoiceTarget(name)}>{name}</button>)}</div></Dialog> : null}
    {choice?.type === 'egg' ? <Dialog title="龙蛋搜索" onClose={closeChoice} actions={<><button className="pixel-button ghost" onClick={() => submit({ type: 'play', card_uid: choice.card.uid, params: { source: 'discard' } })}>从弃牌区</button><button className="pixel-button primary" onClick={() => submit({ type: 'play', card_uid: choice.card.uid, params: { source: 'deck' } })}>从魔物牌库</button></>}><p>从主牌库取得龙炎后，系统会重新洗混魔物牌库。</p></Dialog> : null}
    {choice?.type === 'monk' ? <SelectableCardDialog title="僧侣选择皇室弃牌" instruction="先选择要取回的牌，再决定打出或加入手牌。" cards={monkChoiceCards} selectedUid={choiceTarget} emptyMessage="皇室弃牌区暂无可选择的牌；打出僧侣仍会正常结算。" selectionHint={selectedMonkCard ? monkPlayBlocked ? `已选择「${selectedMonkCard.name}」。` : `已选择「${selectedMonkCard.name}」，可以打出或加入手牌。` : undefined} onSelect={setChoiceTarget} onPreviewChange={handlePreviewChange} onClose={closeChoice} actions={<><button className="pixel-button primary" type="button" disabled={busy || monkPlayBlocked} onClick={() => selectedMonkCard && beginMonkFreePlay(choice.card, selectedMonkCard)}>打出</button><button className="pixel-button ghost" type="button" disabled={busy || !selectedMonkCard} onClick={() => selectedMonkCard && submit({ type: 'play', card_uid: choice.card.uid, params: { target_uid: selectedMonkCard.uid, mode: 'hand' } })}>加入手牌</button></>} /> : null}
    {choice?.type === 'monkBlacksmith' ? <SelectableCardDialog title="铁匠选择手牌" instruction="选择两张手牌，确认后由铁匠放置到你的场上。" cards={game.hands.player.filter(card => card.uid !== choice.card.uid)} selectedUids={targets} emptyMessage="当前没有可选择的手牌。" selectionHint={selectedMonkBlacksmithTargets.length ? `已选择 ${selectedMonkBlacksmithTargets.length}/2 张。` : undefined} onSelect={uid => setTargets(current => current.includes(uid || '') ? current.filter(id => id !== uid) : uid && current.length < 2 ? [...current, uid] : current)} onPreviewChange={handlePreviewChange} onClose={closeChoice} actions={<><button className="pixel-button primary" type="button" disabled={busy || selectedMonkBlacksmithTargets.length !== 2} onClick={() => void submitMonkFreePlay({ card_uids: targets }).catch(() => undefined)}>确认</button><button className="pixel-button ghost" type="button" disabled={busy} onClick={closeChoice}>取消</button></>} /> : null}
    {choice?.type === 'monkHero' ? <Dialog title="勇者选择目标" onClose={closeChoice} actions={<><button className="pixel-button primary" type="button" disabled={busy || !choiceTarget} onClick={() => choiceTarget && void submitMonkFreePlay({ target_uid: choiceTarget }).catch(() => undefined)}>确认</button>{monkHeroAlternativeTargets.length ? <button className="pixel-button ghost" type="button" disabled={busy} onClick={() => { setChoiceTarget(null); setChoice({ type: 'monkHolySword', card: choice.card }) }}>改用圣剑</button> : null}<button className="pixel-button ghost" type="button" disabled={busy} onClick={closeChoice}>取消</button></>}><p className="card-choice-instruction">选择电脑的一张合法手牌。</p>{monkHeroTargets.length ? <div className="discard-choice-list"><div className="discard-choice-track">{monkHeroTargets.map(card => <div className={`card-choice-option ${choiceTarget === card.uid ? 'is-selected' : ''}`} key={card.uid}><CardBack card={card} selectable selected={choiceTarget === card.uid} onClick={() => setChoiceTarget(current => current === card.uid ? null : card.uid)} onPreviewChange={handleHiddenPreviewChange} /></div>)}</div></div> : <p className="muted">当前没有可选择的电脑手牌。</p>}</Dialog> : null}
    {choice?.type === 'monkHolySword' ? <SelectableCardDialog title="圣剑改变勇者效果" instruction="选择电脑场上的一张牌；确认后丢弃该牌。" cards={game.fields.ai.filter(card => monkHeroAlternativeTargets.includes(card.uid))} selectedUid={choiceTarget} emptyMessage="电脑场上没有可选择的牌。" selectionHint={selectedFieldTarget ? `已选择「${selectedFieldTarget.name}」。` : undefined} onSelect={setChoiceTarget} onPreviewChange={handlePreviewChange} onClose={closeChoice} actions={<button className="pixel-button primary" type="button" disabled={busy || !selectedFieldTarget} onClick={() => selectedFieldTarget && void submitMonkFreePlay({ use_holy_sword: true, field_target_uid: selectedFieldTarget.uid }).catch(() => undefined)}>确认</button>} /> : null}
    {choice?.type === 'skeleton' ? <SelectableCardDialog title="白骨选择魔物弃牌" instruction="选择一张魔物弃牌，确认后将其放置到你的场上。" cards={game.monster_discard} selectedUid={choiceTarget} emptyMessage="魔物弃牌区为空；打出白骨仍会正常结算。" selectionHint={selectedSkeletonCard ? `已选择「${selectedSkeletonCard.name}」。` : undefined} onSelect={setChoiceTarget} onPreviewChange={handlePreviewChange} onClose={closeChoice} actions={<button className="pixel-button primary" disabled={busy || !selectedSkeletonCard} onClick={() => selectedSkeletonCard && submit({ type: 'play', card_uid: choice.card.uid, params: { target_uid: selectedSkeletonCard.uid } })}>确认</button>} /> : null}
    {choice?.type === 'holySword' ? <SelectableCardDialog title="圣剑改变勇者效果" instruction="选择电脑场上的一张牌；确认后丢弃该牌，勇者不再选择电脑手牌。" cards={game.fields.ai} selectedUid={choiceTarget} emptyMessage="电脑场上没有可选择的牌。" selectionHint={selectedFieldTarget ? `已选择「${selectedFieldTarget.name}」。` : undefined} onSelect={setChoiceTarget} onPreviewChange={handlePreviewChange} onClose={closeChoice} actions={<button className="pixel-button primary" disabled={busy || !selectedFieldTarget} onClick={() => selectedFieldTarget && submit({ type: 'play', card_uid: choice.card.uid, params: { use_holy_sword: true, field_target_uid: selectedFieldTarget.uid } })}>确认</button>} /> : null}
    {choice?.type === 'fireDragon' ? <SelectableCardDialog title="火龙横置" instruction="选择电脑场上的一张牌作为龙炎目标，或直接将龙炎加入手牌。" cards={game.fields.ai} selectedUid={choiceTarget} emptyMessage="电脑场上没有可选择的目标；仍可将龙炎加入手牌。" selectionHint={selectedFieldTarget ? `已选择「${selectedFieldTarget.name}」作为龙炎目标。` : undefined} onSelect={setChoiceTarget} onPreviewChange={handlePreviewChange} onClose={closeChoice} actions={<><button className="pixel-button primary" disabled={busy || !selectedFieldTarget} onClick={() => selectedFieldTarget && submit({ type: 'activate', card_uid: choice.card.uid, params: { mode: 'play', field_target_uid: selectedFieldTarget.uid } })}>打出</button><button className="pixel-button ghost" disabled={busy} onClick={() => submit({ type: 'activate', card_uid: choice.card.uid, params: { mode: 'hand' } })}>加入手牌</button></>} /> : null}
    {discardViewer ? <DiscardViewerDialog faction={discardViewer} cards={discardViewerCards} onPreviewChange={handlePreviewChange} onClose={() => setDiscardViewer(null)} /> : null}
    {actionCue && myTurn && game.phase === 'main' && !busy && (actionCue.label === '抽牌' ? canChooseDraw : Boolean(game.legal.playable[actionCue.key.slice(5)])) ? createPortal(<div ref={actionCueRef} className="play-card-cue" data-action-key={actionCue.key} style={{ left: actionCue.left, top: actionCue.top }} aria-hidden="true"><strong>{actionCue.label}</strong></div>, document.body) : null}
  </main>
}
