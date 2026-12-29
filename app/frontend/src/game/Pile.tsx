import type { CardData } from '../types'
import type { MouseEvent as ReactMouseEvent } from 'react'
import { GameCard } from './Card'
import type { CardPreviewChange } from './Card'
import { CARD_BACKS } from './cardArt'

type SupplyFaction = 'royal' | 'monster' | 'tavern'

export function Pile({ label, faction, count, onDraw, disabled, onCueEnter, onCueMove, onCueLeave }: {
  label: string
  faction: SupplyFaction
  count: number
  onDraw?: () => void
  disabled?: boolean
  onCueEnter?: (event: ReactMouseEvent<HTMLDivElement>) => void
  onCueMove?: (event: ReactMouseEvent<HTMLDivElement>) => void
  onCueLeave?: () => void
}) {
  const interactive = !disabled && Boolean(onDraw) && count > 0
  return <div className={`supply-pile pile-${faction}`} onMouseEnter={interactive ? onCueEnter : undefined} onMouseMove={interactive ? onCueMove : undefined} onMouseLeave={interactive ? onCueLeave : undefined}>
    <button type="button" className="pile-stack" onClick={onDraw} disabled={!interactive} aria-label={`从${label}抽牌`}>
      <img className="pile-back-image" src={CARD_BACKS[faction]} alt="" draggable={false} />
      <span className="pile-copy"><span className="pile-label">{label}</span><strong>{count}</strong></span>
    </button>
  </div>
}

export function DiscardPile({ label, faction, card, disabled = false, onOpen, onPreviewChange }: {
  label: string
  faction: Exclude<SupplyFaction, 'tavern'>
  card: CardData | null
  disabled?: boolean
  onOpen: () => void
  onPreviewChange?: CardPreviewChange
}) {
  return <div className={`discard-pile discard-${faction} ${disabled ? 'is-disabled' : 'is-interactive'}`} aria-label={label}>
    <div className="discard-slot">
      {card
        ? <GameCard card={card} size="field" disabled={disabled} ariaLabel={`查看${label}，堆顶是${card.name}`} onPreviewChange={onPreviewChange} onClick={disabled ? undefined : onOpen} />
        : <button type="button" className="discard-empty" disabled={disabled} onClick={onOpen} aria-label={`查看${label}`}>空</button>}
    </div>
    <strong>{label}</strong>
  </div>
}
