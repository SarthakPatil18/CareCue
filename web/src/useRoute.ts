import { useEffect, useState } from 'react'
import { currentPath, routeOf, subscribe } from './nav'

export function useRoute() {
  const [route, setRoute] = useState(() => routeOf(currentPath()))
  useEffect(() => subscribe(() => setRoute(routeOf(currentPath()))), [])
  return route
}
