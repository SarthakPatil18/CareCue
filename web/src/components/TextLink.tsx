import type { ReactNode } from 'react'
import { navigate } from '../nav'

type TextLinkProps = {
  to: '/' | '/app'
  className?: string
  id?: string
  children: ReactNode
}

export function TextLink({ to, className, id, children }: TextLinkProps) {
  return (
    <a
      id={id}
      href={to}
      className={className}
      onClick={(event) => {
        if (event.defaultPrevented || event.button !== 0) return
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
        event.preventDefault()
        navigate(to)
      }}
    >
      {children}
    </a>
  )
}
