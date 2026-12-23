import type { ReactNode } from 'react'
import { useEffect, useRef } from 'react'

interface DialogProps {
  title: string
  close: () => void
  children: ReactNode
}

export function Dialog({ title, close, children }: DialogProps) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const shown = dialog.current
    shown?.showModal()
    return () => shown?.close()
  }, [])
  return (
    <dialog
      ref={dialog}
      onCancel={(event) => {
        event.preventDefault()
        close()
      }}
      aria-labelledby="dialog-title"
      className="m-auto w-full max-w-md rounded border border-line bg-surface p-5 text-ink"
    >
      <h2 id="dialog-title" className="mb-3 text-base font-semibold">
        {title}
      </h2>
      {children}
    </dialog>
  )
}
