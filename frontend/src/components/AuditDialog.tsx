import { useEffect, useState } from 'react'
import { ApiError, getRunAudit, type AuditEvent } from '@/api'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { VerdictTag, guardRowClass } from '@/components/verdict'

interface AuditDialogProps {
  runId: string | null
  onOpenChange: (open: boolean) => void
}

function formatTime(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) {
    return iso
  }
  return date.toLocaleTimeString([], {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
}

export function AuditDialog({ runId, onOpenChange }: AuditDialogProps) {
  const [events, setEvents] = useState<AuditEvent[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!runId) {
      return
    }
    let cancelled = false
    setLoading(true)
    setError(null)
    setEvents([])

    getRunAudit(runId)
      .then((data) => {
        if (!cancelled) {
          setEvents(data)
        }
      })
      .catch((err: unknown) => {
        if (cancelled) {
          return
        }
        if (err instanceof ApiError && err.status === 404) {
          setError(err.detail)
        } else if (err instanceof Error) {
          setError(err.message)
        } else {
          setError('Failed to load audit record.')
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false)
        }
      })

    return () => {
      cancelled = true
    }
  }, [runId])

  return (
    <Dialog open={runId !== null} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Audit record</DialogTitle>
          <DialogDescription>
            {runId ? `Run ${runId}` : ''}
          </DialogDescription>
        </DialogHeader>

        <div className="overflow-auto max-h-[65vh] border rounded-md">
          {loading ? (
            <p className="p-4 text-sm text-muted-foreground">Loading audit events...</p>
          ) : error ? (
            <p className="p-4 text-sm text-red-700 dark:text-red-300">{error}</p>
          ) : events.length === 0 ? (
            <p className="p-4 text-sm text-muted-foreground">No audit events recorded.</p>
          ) : (
            <table className="w-full border-collapse text-xs">
              <thead className="bg-muted/70 sticky top-0 text-left">
                <tr className="border-b">
                  <th className="px-2.5 py-2 font-medium">Time</th>
                  <th className="px-2.5 py-2 font-medium">Stage</th>
                  <th className="px-2.5 py-2 font-medium">Layer</th>
                  <th className="px-2.5 py-2 font-medium">Adapter</th>
                  <th className="px-2.5 py-2 font-medium">Verdict</th>
                  <th className="px-2.5 py-2 font-medium">Reasons</th>
                  <th className="px-2.5 py-2 font-medium text-right">Latency ms</th>
                  <th className="px-2.5 py-2 font-medium text-right">Chars</th>
                  <th className="px-2.5 py-2 font-medium">Input hash</th>
                </tr>
              </thead>
              <tbody>
                {events.map((ev) => (
                  <tr key={ev.event_id} className={`border-b last:border-b-0 ${guardRowClass(ev.verdict)}`}>
                    <td className="px-2.5 py-1.5 font-mono whitespace-nowrap">
                      {formatTime(ev.ts)}
                    </td>
                    <td className="px-2.5 py-1.5 font-mono">{ev.stage}</td>
                    <td className="px-2.5 py-1.5">{ev.layer}</td>
                    <td className="px-2.5 py-1.5 font-mono">
                      {ev.adapter}@{ev.adapter_version}
                    </td>
                    <td className="px-2.5 py-1.5">
                      <VerdictTag verdict={ev.verdict} />
                    </td>
                    <td className="px-2.5 py-1.5 font-mono">
                      {ev.reasons.length > 0 ? ev.reasons.join(', ') : '-'}
                    </td>
                    <td className="px-2.5 py-1.5 text-right font-mono">
                      {ev.latency_ms.toFixed(1)}
                    </td>
                    <td className="px-2.5 py-1.5 text-right font-mono">{ev.input_chars}</td>
                    <td
                      className="px-2.5 py-1.5 font-mono text-muted-foreground"
                      title={ev.input_sha256}
                    >
                      {ev.input_sha256.slice(0, 10)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}
