import { useEffect, useId, useRef, useState } from 'react'
import { Icon } from './Icon'

function SettingSwitch({ checked, label, description, onChange }: {
  checked: boolean
  label: string
  description: string
  onChange: (checked: boolean) => void
}) {
  return <button className="sound-setting-row" type="button" role="switch" aria-checked={checked} onClick={() => onChange(!checked)}>
    <span><strong>{label}</strong><small>{description}</small></span>
    <i className={checked ? 'is-on' : ''} aria-hidden="true"><b /></i>
  </button>
}

export function SoundSettings({ musicEnabled, effectsEnabled, onMusicEnabledChange, onEffectsEnabledChange }: {
  musicEnabled: boolean
  effectsEnabled: boolean
  onMusicEnabledChange: (enabled: boolean) => void
  onEffectsEnabledChange: (enabled: boolean) => void
}) {
  const [open, setOpen] = useState(false)
  const rootRef = useRef<HTMLDivElement>(null)
  const panelId = useId()
  const anySoundEnabled = musicEnabled || effectsEnabled

  useEffect(() => {
    if (!open) return
    const onPointerDown = (event: PointerEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false)
    }
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setOpen(false)
    }
    document.addEventListener('pointerdown', onPointerDown)
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('pointerdown', onPointerDown)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [open])

  return <div className="sound-settings" ref={rootRef}>
    <button
      className={`story-icon-button sound-toggle ${anySoundEnabled ? 'is-active' : 'is-muted'}`}
      type="button"
      onClick={() => setOpen(current => !current)}
      aria-label="声音设置"
      aria-controls={panelId}
      aria-expanded={open}
      title="声音设置"
    ><Icon name={anySoundEnabled ? 'volume' : 'volumeOff'} /></button>
    {open ? <section className="sound-settings-panel story-panel" id={panelId} aria-label="声音设置">
      <header><span>声音设置</span></header>
      <SettingSwitch checked={musicEnabled} label="背景音乐" description="循环播放游戏主题音乐" onChange={onMusicEnabledChange} />
      <SettingSwitch checked={effectsEnabled} label="操作音效" description="抽牌、攻击和结算反馈" onChange={onEffectsEnabledChange} />
    </section> : null}
  </div>
}
