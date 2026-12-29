import avatarPlayerKing from '../assets/pixel-v2/avatar-player-king.png'
import backMonster from '../assets/pixel-v2/card-back-monster.png'
import backRoyal from '../assets/pixel-v2/card-back-royal.png'
import backTavern from '../assets/pixel-v2/card-back-tavern.png'
import bat from '../assets/pixel-v2/cards/bat.png'
import blacksmith from '../assets/pixel-v2/cards/blacksmith.png'
import demonKing from '../assets/pixel-v2/cards/demon_king.png'
import dragonEgg from '../assets/pixel-v2/cards/dragon_egg.png'
import dragonfire from '../assets/pixel-v2/cards/dragonfire.png'
import fireDragon from '../assets/pixel-v2/cards/fire_dragon.png'
import goblin from '../assets/pixel-v2/cards/goblin.png'
import guard from '../assets/pixel-v2/cards/guard.png'
import hero4 from '../assets/pixel-v2/cards/hero4.png'
import hero5 from '../assets/pixel-v2/cards/hero5.png'
import heroCrest from '../assets/pixel-v2/cards/hero_crest.png'
import holyGrail from '../assets/pixel-v2/cards/holy_grail.png'
import holySword from '../assets/pixel-v2/cards/holy_sword.png'
import king from '../assets/pixel-v2/cards/king.png'
import mage from '../assets/pixel-v2/cards/mage.png'
import monk from '../assets/pixel-v2/cards/monk.png'
import princess from '../assets/pixel-v2/cards/princess.png'
import skeleton from '../assets/pixel-v2/cards/skeleton.png'
import witch from '../assets/pixel-v2/cards/witch.png'

export const CARD_ART: Record<string, string> = {
  blacksmith,
  monk,
  mage,
  guard,
  hero4,
  hero5,
  hero_crest: heroCrest,
  king,
  princess,
  holy_sword: holySword,
  holy_grail: holyGrail,
  bat,
  skeleton,
  witch,
  goblin,
  dragonfire,
  dragon_egg: dragonEgg,
  fire_dragon: fireDragon,
  demon_king: demonKing,
}

export const CARD_BACKS = {
  royal: backRoyal,
  monster: backMonster,
  tavern: backTavern,
} as const

export const PLAYER_AVATAR = avatarPlayerKing
export const AI_AVATAR = king

export function cardArtFor(key: string): string {
  return CARD_ART[key] ?? hero4
}
