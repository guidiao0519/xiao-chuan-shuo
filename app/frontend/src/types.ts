export type Faction = 'royal' | 'monster'
export type Crest = 'royal' | 'monster' | 'flame'
export type CardBackSource = Faction | 'tavern'
export type Phase = 'prepare' | 'main' | 'discard'
export type Difficulty = 'easy' | 'hard'

export interface CardData {
  uid: string; key: string; name: string; faction: Faction; copies: number
  kind: 'normal' | 'attack' | 'persistent' | 'trigger'; level: number | null
  crests: Crest[]; crest: Crest | null; effect: string; art_index: number; persistent: boolean
  tapped: boolean; hidden?: boolean
}
export interface HiddenCard { uid: string; hidden: true; source: CardBackSource }
export type ActionEventType = 'deal' | 'reveal' | 'starter' | 'draw' | 'play' | 'effect' | 'notice' | 'discard' | 'move' | 'tap' | 'coin' | 'activate' | 'turn' | 'trigger' | 'phase'
export type VisualZone = 'hand' | 'field' | 'royal_deck' | 'monster_deck' | 'tavern_faceup' | 'royal_discard' | 'monster_discard' | 'resolution'
export interface ActionEvent {
  id: number; type: ActionEventType; actor: 'player' | 'ai' | 'system'; message: string
  title?: string
  source?: string; card?: CardData; amount?: number; starter?: 'player' | 'ai'; phase?: 'prepare' | 'main' | 'end'; skippable?: boolean
  field_slot?: number; source_owner?: 'player' | 'ai'; destination?: 'royal_discard' | 'monster_discard'
  source_zone?: VisualZone; destination_zone?: VisualZone; destination_owner?: 'player' | 'ai'
  hidden_card?: HiddenCard; replacement_card?: CardData; revealed_cards?: CardData[]; tapped?: boolean
  action_points?: number; turn_number?: number; coins?: { player: number; ai: number }
}
export interface PendingAction {
  type: string; prompt: string; count?: number
  options?: { value: string; label: string }[]; attack_card?: CardData
  number?: number; matches?: string[]
}
export interface GameState {
  version: number; difficulty: Difficulty; status: 'playing' | 'finished'; winner: 'player' | 'ai' | null
  result_reason: string | null; starting_player: 'player' | 'ai'; current_player: 'player' | 'ai'
  turn_number: number; phase: Phase; action_points: number; opening_pending: boolean
  coins: { player: number; ai: number }; hands: { player: CardData[]; ai: HiddenCard[] }
  fields: { player: CardData[]; ai: CardData[] }; tavern_faceup: CardData[]
  royal_discard_top: CardData | null; monster_discard_top: CardData | null
  royal_discard: CardData[]; monster_discard: CardData[]
  counts: Record<string, number>; card_names: string[]
  pending: PendingAction | null
  legal: {
    playable: Record<string, boolean>
    targets: Record<string, string[]>
    alternative_targets: Record<string, string[]>
    monk_playable: Record<string, boolean>
    monk_targets: Record<string, string[]>
    monk_alternative_targets: Record<string, string[]>
    activatable: string[]
  }
  log: { id: number; message: string; tone: string }[]
}
export interface GameResponse { gameId: string; game: GameState; events: ActionEvent[] }

export interface UserProfile {
  userId: string
  displayName: string
  accountType: 'guest' | 'account'
  loginName: string | null
  isAdmin: boolean
}

export interface AccountCreated {
  profile: UserProfile
  recoveryCode: string
}

export interface RankingItem {
  rank: number
  userId: string
  displayName: string
  gameCount: number
  winCount: number
  lossCount: number
  drawCount: number
  winRate: number
}

export interface RankingResponse {
  items: RankingItem[]
  page: number
  limit: number
  total: number
  myRank: number | null
}

export interface AdminSummary {
  userCount: number
  visitCount: number
  todayVisitCount: number
  activeUserCount: number
  completedGameCount: number
}

export interface AdminUser {
  userId: string
  displayName: string
  firstVisitAt: string | null
  lastVisitAt: string | null
  visitCount: number
  gameCount: number
  winCount: number
  winRate: number
}

export interface AdminVisit {
  visitId: string
  entryPath: string
  visitedAt: string
}

export interface PagedAdminUsers {
  items: AdminUser[]
  page: number
  limit: number
  total: number
}

export interface PagedAdminVisits {
  items: AdminVisit[]
  page: number
  limit: number
  total: number
}
