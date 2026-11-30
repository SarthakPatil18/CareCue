const EVENT = 'saathnote-navigate'

export function currentPath(): string {
  return window.location.pathname
}

export function routeOf(pathname: string): '/' | '/app' {
  if (pathname === '/app' || pathname.startsWith('/app/')) return '/app'
  return '/'
}

export function navigate(to: '/' | '/app'): void {
  if (routeOf(window.location.pathname) === to && window.location.pathname === to) return
  window.history.pushState({}, '', to)
  window.dispatchEvent(new Event(EVENT))
}

export function subscribe(listener: () => void): () => void {
  window.addEventListener('popstate', listener)
  window.addEventListener(EVENT, listener)
  return () => {
    window.removeEventListener('popstate', listener)
    window.removeEventListener(EVENT, listener)
  }
}
