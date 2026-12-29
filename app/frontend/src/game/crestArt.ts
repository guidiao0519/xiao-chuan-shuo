import flame from '../assets/crests/flame.svg'
import monster from '../assets/crests/monster.svg'
import royal from '../assets/crests/royal.svg'
import type { Crest } from '../types'

export const CREST_ART: Record<Crest, string> = { royal, monster, flame }

export const CREST_LABEL: Record<Crest, string> = {
  royal: '皇室纹章',
  monster: '魔物纹章',
  flame: '火焰纹章',
}
