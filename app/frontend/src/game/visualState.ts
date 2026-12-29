import type { ActionEvent, CardData, GameState, HiddenCard, VisualZone } from '../types'

type Actor = 'player' | 'ai'

function removeCard(game: GameState, uid: string) {
  game.hands.player = game.hands.player.filter(card => card.uid !== uid)
  game.hands.ai = game.hands.ai.filter(card => card.uid !== uid)
  game.fields.player = game.fields.player.filter(card => card.uid !== uid)
  game.fields.ai = game.fields.ai.filter(card => card.uid !== uid)
  game.royal_discard = game.royal_discard.filter(card => card.uid !== uid)
  game.monster_discard = game.monster_discard.filter(card => card.uid !== uid)
  game.tavern_faceup = game.tavern_faceup.filter(card => card.uid !== uid)
}

function adjustCount(game: GameState, zone: VisualZone | undefined, amount: number) {
  if (!zone || !(zone in game.counts)) return
  game.counts[zone] = Math.max(0, (game.counts[zone] || 0) + amount)
}

function hiddenDestination(event: ActionEvent, card: CardData): HiddenCard {
  return event.hidden_card || { uid: card.uid, hidden: true, source: card.faction }
}

function insertField(cards: CardData[], card: CardData, slot?: number) {
  const next = cards.filter(item => item.uid !== card.uid)
  next.splice(Math.min(slot ?? next.length, next.length), 0, card)
  return next
}

function addToDestination(game: GameState, event: ActionEvent, card: CardData | undefined) {
  const zone = event.destination_zone || event.destination
  const owner = event.destination_owner || event.source_owner || (event.actor === 'system' ? undefined : event.actor)
  if (!zone) return

  if (zone === 'hand' && owner) {
    if (owner === 'ai') {
      const hidden = event.hidden_card || (card ? hiddenDestination(event, card) : undefined)
      if (hidden && !game.hands.ai.some(item => item.uid === hidden.uid)) game.hands.ai.push(hidden)
    } else if (card && !game.hands.player.some(item => item.uid === card.uid)) {
      game.hands.player.push(card)
    }
  } else if (zone === 'field' && owner && card) {
    game.fields[owner] = insertField(game.fields[owner], card, event.field_slot)
  } else if (zone === 'royal_discard' && card) {
    game.royal_discard.push(card)
  } else if (zone === 'monster_discard' && card) {
    game.monster_discard.push(card)
  }
}

function applyMovement(game: GameState, event: ActionEvent) {
  const card = event.card
  const uid = card?.uid || event.hidden_card?.uid
  if (!uid) return

  removeCard(game, uid)
  adjustCount(game, event.source_zone, -1)
  addToDestination(game, event, card)
  adjustCount(game, event.destination_zone || event.destination, 1)

  if (event.replacement_card) {
    const sourceIndex = event.source?.startsWith('tavern:') ? Number(event.source.split(':')[1]) : game.tavern_faceup.length
    const replacementIndex = Number.isInteger(sourceIndex) ? Math.min(sourceIndex, game.tavern_faceup.length) : game.tavern_faceup.length
    game.tavern_faceup.splice(replacementIndex, 0, event.replacement_card)
    game.counts.tavern_deck = Math.max(0, (game.counts.tavern_deck || 0) - 1)
  }
}

function applyTap(game: GameState, event: ActionEvent) {
  if (!event.card) return
  for (const owner of ['player', 'ai'] as Actor[]) {
    game.fields[owner] = game.fields[owner].map(card => card.uid === event.card!.uid ? { ...card, tapped: event.tapped ?? true } : card)
  }
}

export function projectVisualGame(game: GameState, completedEvents: ActionEvent[]): GameState {
  const projected: GameState = {
    ...game,
    coins: { ...game.coins },
    hands: { player: [...game.hands.player], ai: [...game.hands.ai] },
    fields: { player: [...game.fields.player], ai: [...game.fields.ai] },
    tavern_faceup: [...game.tavern_faceup],
    royal_discard: [...game.royal_discard],
    monster_discard: [...game.monster_discard],
    counts: { ...game.counts },
  }

  const pendingAttack = game.pending && ['guard_trigger', 'mage_pick'].includes(game.pending.type)
    ? game.pending.attack_card
    : undefined
  const pendingAttacker = pendingAttack ? game.current_player : undefined
  if (pendingAttack && pendingAttacker && !projected.fields[pendingAttacker].some(card => card.uid === pendingAttack.uid)) {
    projected.fields[pendingAttacker] = insertField(projected.fields[pendingAttacker], pendingAttack)
  }

  for (const event of completedEvents) {
    if (event.type === 'draw' || event.type === 'play' || event.type === 'discard' || event.type === 'move') {
      applyMovement(projected, event)
    } else if (event.type === 'tap') {
      applyTap(projected, event)
    }
    if (event.type === 'coin' && event.coins) projected.coins = { ...event.coins }
  }

  projected.royal_discard_top = projected.royal_discard.at(-1) || null
  projected.monster_discard_top = projected.monster_discard.at(-1) || null
  return projected
}
