import { useEffect } from 'react'
import { Dashboard } from './pages/Dashboard'
import { Landing } from './pages/Landing'
import { useRoute } from './useRoute'

export default function App() {
  const route = useRoute()

  useEffect(() => {
    const root = document.documentElement
    const sync = () => root.classList.toggle('page-hidden', document.hidden)
    sync()
    document.addEventListener('visibilitychange', sync)
    return () => document.removeEventListener('visibilitychange', sync)
  }, [])

  return (
    <>
      <a className="skip" href={route === '/app' ? '#workspace' : '#enter'}>
        Skip to content
      </a>
      <div className="route" key={route}>
        {route === '/app' ? <Dashboard /> : <Landing />}
      </div>
    </>
  )
}
