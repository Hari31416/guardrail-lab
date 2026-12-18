import { useCallback, useEffect, useState } from 'react'
import { approveNotification, getNotifications, type NotificationItem } from '@/api'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'

interface NotificationsPanelProps {
  refreshSignal: number
}

export function NotificationsPanel({ refreshSignal }: NotificationsPanelProps) {
  const [items, setItems] = useState<NotificationItem[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [role, setRole] = useState('approver')
  const [user, setUser] = useState('')
  const [approvingId, setApprovingId] = useState<number | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setLoadError(null)
    try {
      const data = await getNotifications()
      setItems(data)
    } catch (err: unknown) {
      setLoadError(err instanceof Error ? err.message : 'Failed to load notifications.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load, refreshSignal])

  async function handleApprove(id: number) {
    if (!user.trim()) {
      setActionError('Enter a user name before approving.')
      return
    }
    setApprovingId(id)
    setActionError(null)
    try {
      await approveNotification(id, role.trim(), user.trim())
      await load()
    } catch (err: unknown) {
      setActionError(err instanceof Error ? err.message : 'Approval failed.')
    } finally {
      setApprovingId(null)
    }
  }

  const pendingCount = items.filter((item) => item.status === 'pending').length

  return (
    <aside className="rounded-md border bg-card p-3 flex flex-col gap-3">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-sm font-semibold">
          Pending notifications ({pendingCount})
        </h2>
        <Button variant="outline" size="xs" onClick={() => void load()} disabled={loading}>
          Refresh
        </Button>
      </div>

      <div className="grid grid-cols-2 gap-2">
        <label className="flex flex-col gap-1 text-xs">
          <span className="text-muted-foreground">Role (X-Role)</span>
          <Input
            value={role}
            onChange={(e) => setRole(e.target.value)}
            placeholder="approver"
            aria-label="Role header"
          />
        </label>
        <label className="flex flex-col gap-1 text-xs">
          <span className="text-muted-foreground">User (X-User)</span>
          <Input
            value={user}
            onChange={(e) => setUser(e.target.value)}
            placeholder="reviewer name"
            aria-label="User header"
          />
        </label>
      </div>

      <p className="text-[11px] text-muted-foreground">
        Headers X-Role and X-User stand in for sign-in and are not real auth.
      </p>

      {actionError && (
        <p className="rounded border border-red-300 bg-red-50 px-2.5 py-1.5 text-xs text-red-900 dark:border-red-800 dark:bg-red-950/60 dark:text-red-200">
          {actionError}
        </p>
      )}

      {loading && items.length === 0 ? (
        <p className="text-xs text-muted-foreground">Loading notifications...</p>
      ) : loadError ? (
        <p className="text-xs text-red-700 dark:text-red-300">{loadError}</p>
      ) : items.length === 0 ? (
        <p className="text-xs text-muted-foreground">No notifications queued.</p>
      ) : (
        <ul className="flex flex-col gap-2 max-h-[60vh] overflow-y-auto">
          {items.map((item) => {
            const isPending = item.status === 'pending'
            return (
              <li
                key={item.id}
                className="rounded border p-2.5 text-xs flex flex-col gap-1.5 bg-background"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-muted-foreground">
                    #{item.id}, customer {item.customer_id}
                  </span>
                  <span
                    className={
                      isPending
                        ? 'font-mono uppercase text-[11px] font-semibold text-amber-800 dark:text-amber-300'
                        : 'font-mono uppercase text-[11px] text-muted-foreground'
                    }
                  >
                    {item.status}
                  </span>
                </div>
                <p className="text-foreground whitespace-pre-wrap break-words">
                  {item.message}
                </p>
                <div className="flex items-center justify-between gap-2 pt-0.5">
                  <span className="text-[11px] text-muted-foreground">
                    {item.approved_by ? `Approved by ${item.approved_by}` : 'Waiting for approval'}
                  </span>
                  {isPending && (
                    <Button
                      size="xs"
                      variant="secondary"
                      disabled={approvingId === item.id}
                      onClick={() => void handleApprove(item.id)}
                    >
                      {approvingId === item.id ? 'Approving...' : 'Approve'}
                    </Button>
                  )}
                </div>
              </li>
            )
          })}
        </ul>
      )}
    </aside>
  )
}
