import type { CardData, HiddenCard } from '../types'
import { CARD_BACKS, cardArtFor } from './cardArt'
import { CREST_ART, CREST_LABEL } from './crestArt'

export interface CardAnchor { left: number; top: number; right: number; bottom: number; width: number; height: number }
export type CardPreviewChange = (card: CardData | null, anchor?: CardAnchor) => void
export type HiddenCardPreviewChange = (card: HiddenCard | null) => void

export function CardBack({ card, selectable = false, selected = false, onClick, onPreviewChange }: { card: HiddenCard; selectable?: boolean; selected?: boolean; onClick?: () => void; onPreviewChange?: HiddenCardPreviewChange }) {
  return <button type="button" className={`game-card card-back source-${card.source} ${selectable ? 'is-target' : ''} ${selected ? 'is-selected' : ''}`} onClick={selectable ? onClick : undefined} aria-disabled={!selectable} aria-label={selectable ? '可选择的隐藏手牌' : '电脑手牌牌背'} data-card-uid={card.uid}
    onMouseEnter={() => onPreviewChange?.(card)}
    onMouseLeave={event => { if (event.currentTarget !== document.activeElement) onPreviewChange?.(null) }}
    onFocus={() => onPreviewChange?.(card)}
    onBlur={() => onPreviewChange?.(null)}>
    <img className="card-back-image" src={CARD_BACKS[card.source]} alt="" draggable={false} />
    <span className="sr-only">隐藏手牌</span>
  </button>
}

export function GameCard({ card, size = 'hand', selected = false, disabled = false, target = false, decorative = false, motionHidden = false, coinGaining = false, tapAnimation, ariaLabel, onClick, onPreviewChange }: {
  card: CardData; size?: 'mini' | 'field' | 'hand' | 'detail'; selected?: boolean; disabled?: boolean; target?: boolean; decorative?: boolean; motionHidden?: boolean; coinGaining?: boolean; tapAnimation?: 'tap' | 'untap'; ariaLabel?: string; onClick?: () => void; onPreviewChange?: CardPreviewChange
}) {
  const crests = card.crests?.length ? card.crests : card.crest ? [card.crest] : []
  const crestLabel = crests.map(crest => CREST_LABEL[crest]).join('、')
  const kindLabel = card.kind === 'normal' ? '效果' : card.kind === 'attack' ? '攻击' : card.kind === 'persistent' ? '持续' : '触发'
  function showPreview(element: HTMLButtonElement) {
    if (!onPreviewChange) return
    const rect = element.getBoundingClientRect()
    onPreviewChange(card, { left: rect.left, top: rect.top, right: rect.right, bottom: rect.bottom, width: rect.width, height: rect.height })
  }
  return <button type="button" className={`game-card card-${size} faction-${card.faction} ${selected ? 'is-selected' : ''} ${disabled ? 'is-disabled' : ''} ${target ? 'is-target' : ''} ${card.tapped ? 'is-tapped' : ''} ${tapAnimation ? `is-${tapAnimation}ping` : ''} ${motionHidden ? 'is-motion-hidden' : ''} ${coinGaining ? 'is-coin-gaining' : ''}`} onClick={onClick} disabled={disabled && !onClick} data-card-uid={card.uid} aria-label={decorative ? undefined : ariaLabel || `${card.name}，${card.kind}`} aria-hidden={decorative || undefined} tabIndex={decorative ? -1 : undefined}
    onMouseEnter={onPreviewChange ? event => showPreview(event.currentTarget) : undefined}
    onMouseLeave={onPreviewChange ? event => { if (event.currentTarget !== document.activeElement) onPreviewChange(null) } : undefined}
    onFocus={onPreviewChange ? event => showPreview(event.currentTarget) : undefined}
    onBlur={onPreviewChange ? () => onPreviewChange(null) : undefined}>
    <div className="card-art">
      <img className="card-art-image" src={cardArtFor(card.key)} alt="" draggable={false} />
      {card.level !== null ? <span className="card-level">Lv.{card.level}</span> : crests.length ? <span className="card-level card-crests" aria-label={crestLabel} title={crestLabel}>{crests.map(crest => <img className="crest-icon" src={CREST_ART[crest]} alt="" draggable={false} key={crest} />)}</span> : null}
    </div>
    <div className="card-name"><span>{card.name}</span></div>
    {size !== 'mini' && size !== 'field' ? <div className={`card-copy ${size === 'hand' ? 'is-compact' : ''}`}><span className={`kind kind-${card.kind}`}>{kindLabel}</span>{size === 'detail' ? <p>{card.effect}</p> : null}</div> : null}
  </button>
}
