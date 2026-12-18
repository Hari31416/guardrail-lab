import { useEffect, useState, type MouseEvent } from 'react'
import { getHealth, type HealthResponse } from '@/api'
import { ChatPage } from '@/pages/ChatPage'
import { InspectorPage } from '@/pages/InspectorPage'
import { cn } from '@/lib/utils'

type Route = '/' | '/inspector'

function parseRoute(pathname: string): Route {
  return pathname === '/inspector' ? '/inspector' : '/'
}

export function App() {
  const [route, setRoute] = useState<Route>(() => parseRoute(window.location.pathname))
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [healthError, setHealthError] = useState<string | null>(null)

  useEffect(() => {
    const onPopState = () => {
      setRoute(parseRoute(window.location.pathname))
    }
    window.addEventListener('popstate', onPopState)
    return () => window.removeEventListener('popstate', onPopState)
  }, [])

  useEffect(() => {
    let cancelled = false
    getHealth()
      .then((res) => {
        if (!cancelled) {
          setHealth(res)
          setHealthError(null)
        }
      })
      .catch(() => {
        if (!cancelled) {
          setHealthError('Backend unavailable')
        }
      })
    return () => {
      cancelled = true
    }
  }, [])

  function navigate(next: Route) {
    return (e: MouseEvent<HTMLAnchorElement>) => {
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) {
        return
      }
      e.preventDefault()
      if (route !== next) {
        window.history.pushState({}, '', next)
        setRoute(next)
      }
    }
  }

  return (
    <div className="min-h-screen flex flex-col bg-background text-foreground">
      <header className="border-b bg-card">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-2.5">
          <div className="flex items-center gap-6">
            <span className="text-sm font-semibold tracking-tight">Guardrail lab</span>
            <nav aria-label="Primary" className="flex items-center gap-1">
              <a
                href="/"
                onClick={navigate('/')}
                aria-current={route === '/' ? 'page' : undefined}
                className={cn(
                  'rounded px-2.5 py-1 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                  route === '/'
                    ? 'bg-secondary font-medium text-secondary-foreground'
                    : 'text-muted-foreground hover:text-foreground',
                )}
              >
                Chat
              </a>
              <a
                href="/inspector"
                onClick={navigate('/inspector')}
                aria-current={route === '/inspector' ? 'page' : undefined}
                className={cn(
                  'rounded px-2.5 py-1 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                  route === '/inspector'
                    ? 'bg-secondary font-medium text-secondary-foreground'
                    : 'text-muted-foreground hover:text-foreground',
                )}
              >
                Layer inspector
              </a>
            </nav>
          </div>
          <div className="text-xs font-mono text-muted-foreground">
            {health ? `profile: ${health.profile}` : healthError ?? 'checking api...'}
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-5">
        {route === '/' ? <ChatPage /> : <InspectorPage />}
      </main>
    </div>
  )
}

export default App
