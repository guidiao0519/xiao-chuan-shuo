import type { ReactNode } from 'react'
import { Icon } from './Icon'
export function Dialog({ title, children, onClose, actions, className = '', backdropClassName = '' }: { title: string; children: ReactNode; onClose?: () => void; actions?: ReactNode; className?: string; backdropClassName?: string }) {
  return <div className={`dialog-backdrop ${backdropClassName}`} role="presentation"><section className={`pixel-panel dialog ${className}`} role="dialog" aria-modal="true" aria-labelledby="dialog-title">
    <header><h2 id="dialog-title">{title}</h2>{onClose ? <button className="icon-button" onClick={onClose} aria-label="关闭"><Icon name="close" /></button> : null}</header>
    <div className="dialog-body">{children}</div>{actions ? <footer className="dialog-actions">{actions}</footer> : null}
  </section></div>
}

export function ConfirmationDialog({ title, message, busy = false, confirmLabel = '是', cancelLabel = '否', additionalActions, onConfirm, onCancel }: {
  title: string; message: string; busy?: boolean; confirmLabel?: string; cancelLabel?: string; additionalActions?: ReactNode; onConfirm: () => void; onCancel?: () => void
}) {
  return <Dialog title={title} actions={<>{additionalActions}<button className="pixel-button primary" type="button" disabled={busy} onClick={onConfirm}>{confirmLabel}</button>{onCancel ? <button className="pixel-button ghost" type="button" disabled={busy} onClick={onCancel}>{cancelLabel}</button> : null}</>}><p>{message}</p></Dialog>
}
