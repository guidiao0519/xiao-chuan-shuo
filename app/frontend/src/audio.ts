import type { ActionEvent } from './types'
import backgroundMusicUrl from './assets/audio/witch-layla-bgm.mp3'
import attackUrl from './assets/audio/attack.ogg'
import coinUrl from './assets/audio/coin.ogg'
import defeatUrl from './assets/audio/defeat.ogg'
import discardUrl from './assets/audio/discard.ogg'
import drawUrl from './assets/audio/draw.ogg'
import effectUrl from './assets/audio/effect.ogg'
import playUrl from './assets/audio/play.ogg'
import revealUrl from './assets/audio/reveal.ogg'
import tapUrl from './assets/audio/tap.ogg'
import triggerUrl from './assets/audio/trigger.ogg'
import turnUrl from './assets/audio/turn.ogg'
import victoryUrl from './assets/audio/victory.ogg'

export const SOUND_PREFERENCE_KEY = 'xcs:sound-enabled:v1'
export const MUSIC_PREFERENCE_KEY = 'xcs:music-enabled:v1'

export type GameSound = 'attack' | 'coin' | 'defeat' | 'discard' | 'draw' | 'effect' | 'play' | 'reveal' | 'tap' | 'trigger' | 'turn' | 'victory'

const SOUND_SOURCES: Record<GameSound, string> = {
  attack: attackUrl,
  coin: coinUrl,
  defeat: defeatUrl,
  discard: discardUrl,
  draw: drawUrl,
  effect: effectUrl,
  play: playUrl,
  reveal: revealUrl,
  tap: tapUrl,
  trigger: triggerUrl,
  turn: turnUrl,
  victory: victoryUrl,
}

const SOUND_VOLUMES: Record<GameSound, number> = {
  attack: 0.55,
  coin: 0.4,
  defeat: 0.65,
  discard: 0.38,
  draw: 0.4,
  effect: 0.55,
  play: 0.44,
  reveal: 0.38,
  tap: 0.32,
  trigger: 0.52,
  turn: 0.25,
  victory: 0.65,
}

let gameSoundContext: AudioContext | null = null
const gameSoundBuffers = new Map<GameSound, AudioBuffer>()
const gameSoundLoads = new Map<GameSound, Promise<AudioBuffer>>()
const activeGameSounds = new Set<AudioBufferSourceNode>()
let gameSoundUnlockPromise: Promise<boolean> | null = null
let backgroundMusicPlayer: HTMLAudioElement | null = null

function markMusicState(state: 'blocked' | 'paused' | 'playing') {
  document.documentElement.dataset.musicState = state
}

function backgroundMusicFor() {
  if (backgroundMusicPlayer) return backgroundMusicPlayer
  const player = new Audio(backgroundMusicUrl)
  player.loop = true
  player.preload = 'metadata'
  player.volume = 0.15
  player.dataset.audioRole = 'background-music'
  player.addEventListener('playing', () => markMusicState('playing'))
  player.addEventListener('pause', () => markMusicState('paused'))
  document.body.append(player)
  backgroundMusicPlayer = player
  return player
}

function gameSoundContextFor() {
  if (gameSoundContext) return gameSoundContext
  gameSoundContext = new AudioContext()
  return gameSoundContext
}

function loadGameSound(sound: GameSound) {
  const loaded = gameSoundBuffers.get(sound)
  if (loaded) return Promise.resolve(loaded)
  const pending = gameSoundLoads.get(sound)
  if (pending) return pending

  const context = gameSoundContextFor()
  const loading = fetch(SOUND_SOURCES[sound])
    .then(response => {
      if (!response.ok) throw new Error(`音效加载失败：${response.status}`)
      return response.arrayBuffer()
    })
    .then(data => context.decodeAudioData(data))
    .then(buffer => {
      gameSoundBuffers.set(sound, buffer)
      gameSoundLoads.delete(sound)
      return buffer
    })
    .catch(error => {
      gameSoundLoads.delete(sound)
      throw error
    })
  gameSoundLoads.set(sound, loading)
  return loading
}

export function preloadGameSounds() {
  for (const sound of Object.keys(SOUND_SOURCES) as GameSound[]) {
    void loadGameSound(sound).catch(() => undefined)
  }
}

export function unlockGameSounds() {
  const context = gameSoundContextFor()
  if (context.state === 'running') {
    document.documentElement.dataset.soundState = 'ready'
    return Promise.resolve(true)
  }
  if (gameSoundUnlockPromise) return gameSoundUnlockPromise
  gameSoundUnlockPromise = context.resume().then(
    () => {
      const ready = context.state === 'running'
      document.documentElement.dataset.soundState = ready ? 'ready' : `blocked:${context.state}`
      return ready
    },
    (error: unknown) => {
      const errorName = error instanceof DOMException ? error.name : 'Error'
      document.documentElement.dataset.soundState = `blocked:${errorName}`
      return false
    },
  ).finally(() => {
    gameSoundUnlockPromise = null
  })
  return gameSoundUnlockPromise
}

export function preloadBackgroundMusic() {
  backgroundMusicFor().load()
}

export function playBackgroundMusic() {
  const player = backgroundMusicFor()
  if (!player.paused) return Promise.resolve(true)
  return player.play().then(
    () => {
      const root = document.documentElement
      root.dataset.musicPlayCount = String(Number(root.dataset.musicPlayCount || 0) + 1)
      markMusicState('playing')
      return true
    },
    () => {
      markMusicState('blocked')
      return false
    },
  )
}

export function pauseBackgroundMusic() {
  const player = backgroundMusicPlayer
  if (!player) return
  player.pause()
  markMusicState('paused')
}

export function stopGameSounds() {
  for (const source of activeGameSounds) {
    try { source.stop() }
    catch { /* 已结束的音效无需再次停止 */ }
  }
  activeGameSounds.clear()
}

export async function playGameSound(sound: GameSound) {
  const context = gameSoundContextFor()
  if (gameSoundUnlockPromise) await gameSoundUnlockPromise
  if (context.state !== 'running') {
    const root = document.documentElement
    root.dataset.lastSound = `blocked:${sound}`
    root.dataset.soundState = `blocked:${context.state}`
    root.dataset.soundError = 'AudioContextNotRunning'
    return
  }
  try {
    const root = document.documentElement
    root.dataset.lastSound = `loading:${sound}`
    root.dataset.soundState = 'loading'
    const buffer = await loadGameSound(sound)
    const source = context.createBufferSource()
    const gain = context.createGain()
    source.buffer = buffer
    gain.gain.value = SOUND_VOLUMES[sound]
    source.connect(gain)
    gain.connect(context.destination)
    activeGameSounds.add(source)
    source.addEventListener('ended', () => activeGameSounds.delete(source), { once: true })
    source.start()
    const playCount = Number(root.dataset.soundPlayCount || 0) + 1
    root.dataset.lastSound = sound
    root.dataset.soundPlayCount = String(playCount)
    root.dataset.soundState = 'playing'
    delete root.dataset.soundError
  } catch (error: unknown) {
    const root = document.documentElement
    root.dataset.lastSound = `blocked:${sound}`
    root.dataset.soundState = 'blocked'
    root.dataset.soundError = error instanceof DOMException ? error.name : 'Error'
  }
}

export function soundForActionEvent(event: ActionEvent): GameSound | null {
  if (event.type === 'notice') return null
  if (event.type === 'deal' || event.type === 'draw') return 'draw'
  if (event.type === 'reveal') return 'reveal'
  if (event.type === 'play') return 'play'
  if (event.type === 'discard') return 'discard'
  if (event.type === 'effect') return event.card?.kind === 'attack' ? 'attack' : 'effect'
  if (event.type === 'activate') return 'effect'
  if (event.type === 'trigger') return 'trigger'
  if (event.type === 'tap') return 'tap'
  if (event.type === 'coin') return 'coin'
  if (event.type === 'starter' || event.type === 'turn' || event.type === 'phase') return 'turn'
  if (event.type === 'move') {
    if (event.destination_zone === 'hand') return 'draw'
    if (event.destination_zone?.endsWith('_discard')) return 'discard'
    if (event.destination_zone === 'field') return 'play'
    return 'reveal'
  }
  return null
}
