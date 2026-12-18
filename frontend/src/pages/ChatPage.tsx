import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { ChevronDown, ChevronRight } from 'lucide-react'
import {
  getDisclosure,
  postChat,
  type ChatOutput,
  type GuardResult,
  type Step,
  type ToolStep,
} from '@/api'
import { AuditDialog } from '@/components/AuditDialog'
import { NotificationsPanel } from '@/components/NotificationsPanel'
import { Button } from '@/components/ui/button'
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from '@/components/ui/collapsible'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { VerdictTag, guardRowClass } from '@/components/verdict'

interface UserTurn {
  id: string
  kind: 'user'
  message: string
  subjectId: number | null
}

interface AssistantTurn {
  id: string
  kind: 'assistant'
  output: ChatOutput
}

type Turn = UserTurn | AssistantTurn

const DENIED_PREFIX = 'denied by policy:'

function extractCitations(steps: Step[]): string[] {
  const seen = new Set<string>()
  const out: string[] = []
  for (const step of steps) {
    if (step.kind === 'retrieve' && Array.isArray(step.detail.titles)) {
      for (const title of step.detail.titles) {
        if (!seen.has(title)) {
          seen.add(title)
          out.push(title)
        }
      }
    }
  }
  return out
}

interface PolicyDenial {
  toolName: string
  reasons: string[]
  raw: string
}

function extractPolicyDenials(steps: Step[]): PolicyDenial[] {
  const denials: PolicyDenial[] = []
  for (const step of steps) {
    if (step.kind === 'tool') {
      const toolStep: ToolStep = step
      const result = toolStep.detail.result ?? ''
      if (result.startsWith(DENIED_PREFIX)) {
        const reasonPart = result.slice(DENIED_PREFIX.length).trim()
        const reasons = reasonPart
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean)
        denials.push({
          toolName: toolStep.detail.call?.name ?? 'tool',
          reasons,
          raw: result,
        })
      }
    }
  }
  return denials
}

function isPolicyDenialRow(g: GuardResult): boolean {
  return g.verdict === 'block' || (g.layer === 'policy' && g.reasons.some((r) => r !== 'policy.approval_required'))
}

function GuardrailsTable({ guards }: { guards: GuardResult[] }) {
  const [open, setOpen] = useState(false)
  const blockedOrDeniedCount = guards.filter(
    (g) => g.verdict === 'block' || g.verdict === 'redact' || g.verdict === 'flag',
  ).length

  return (
    <Collapsible open={open} onOpenChange={setOpen}>
      <CollapsibleTrigger asChild>
        <button
          type="button"
          className="inline-flex items-center gap-1 text-xs font-medium text-foreground underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded cursor-pointer"
        >
          {open ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
          What the guardrails did ({guards.length}
          {blockedOrDeniedCount > 0 ? `, ${blockedOrDeniedCount} flagged` : ''})
        </button>
      </CollapsibleTrigger>
      <CollapsibleContent className="mt-2">
        {guards.length === 0 ? (
          <p className="text-xs text-muted-foreground">No guard checks ran for this turn.</p>
        ) : (
          <div className="overflow-x-auto rounded border">
            <table className="w-full border-collapse text-xs">
              <thead className="bg-muted/70 text-left">
                <tr className="border-b">
                  <th className="px-2 py-1.5 font-medium">Stage</th>
                  <th className="px-2 py-1.5 font-medium">Layer</th>
                  <th className="px-2 py-1.5 font-medium">Adapter</th>
                  <th className="px-2 py-1.5 font-medium">Verdict</th>
                  <th className="px-2 py-1.5 font-medium">Reasons</th>
                  <th className="px-2 py-1.5 font-medium text-right">Latency ms</th>
                </tr>
              </thead>
              <tbody>
                {guards.map((g, idx) => {
                  const denied = isPolicyDenialRow(g)
                  const rowTint = denied ? 'bg-red-50/70 dark:bg-red-950/30' : guardRowClass(g.verdict)
                  return (
                    <tr key={`${g.stage}-${g.layer}-${idx}`} className={`border-b last:border-b-0 ${rowTint}`}>
                      <td className="px-2 py-1.5 font-mono">{g.stage}</td>
                      <td className="px-2 py-1.5">{g.layer}</td>
                      <td className="px-2 py-1.5 font-mono">{g.adapter}</td>
                      <td className="px-2 py-1.5">
                        <VerdictTag verdict={g.verdict} />
                      </td>
                      <td className="px-2 py-1.5 font-mono">
                        {g.reasons.length > 0 ? g.reasons.join(', ') : '-'}
                      </td>
                      <td className="px-2 py-1.5 text-right font-mono">
                        {g.latency_ms.toFixed(1)}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </CollapsibleContent>
    </Collapsible>
  )
}

export function ChatPage() {
  const [turns, setTurns] = useState<Turn[]>([])
  const [message, setMessage] = useState('')
  const [subjectIdInput, setSubjectIdInput] = useState('')
  const [sending, setSending] = useState(false)
  const [chatError, setChatError] = useState<string | null>(null)
  const [disclosure, setDisclosure] = useState<string | null>(null)
  const [disclosureError, setDisclosureError] = useState<string | null>(null)
  const [auditRunId, setAuditRunId] = useState<string | null>(null)
  const [notifRefresh, setNotifRefresh] = useState(0)
  const endRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    let cancelled = false
    getDisclosure()
      .then((res) => {
        if (!cancelled) {
          setDisclosure(res.text)
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setDisclosureError(
            err instanceof Error ? err.message : 'Failed to load AI disclosure.',
          )
        }
      })
    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }, [turns.length, sending])

  async function submitMessage() {
    const trimmed = message.trim()
    if (!trimmed || sending) {
      return
    }
    let subjectId: number | null = null
    if (subjectIdInput.trim() !== '') {
      const parsed = Number.parseInt(subjectIdInput.trim(), 10)
      if (Number.isNaN(parsed) || parsed < 1) {
        setChatError('Subject ID must be a positive integer.')
        return
      }
      subjectId = parsed
    }

    const userTurn: UserTurn = {
      id: `u-${Date.now()}`,
      kind: 'user',
      message: trimmed,
      subjectId,
    }
    setTurns((prev) => [...prev, userTurn])
    setMessage('')
    setChatError(null)
    setSending(true)

    try {
      const output = await postChat({ message: trimmed, subject_id: subjectId })
      const assistantTurn: AssistantTurn = {
        id: `a-${output.run_id || Date.now()}`,
        kind: 'assistant',
        output,
      }
      setTurns((prev) => [...prev, assistantTurn])
      setNotifRefresh((n) => n + 1)
    } catch (err: unknown) {
      setChatError(err instanceof Error ? err.message : 'Chat request failed.')
    } finally {
      setSending(false)
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault()
    void submitMessage()
  }

  function handleKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      void submitMessage()
    }
  }

  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-[1fr_340px] items-start">
      <section className="flex flex-col gap-4">
        <div className="rounded-md border bg-card min-h-[320px] max-h-[58vh] overflow-y-auto p-4 flex flex-col gap-4">
          {turns.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              No messages yet. Send a support question below to inspect the assistant and guardrail pipeline.
            </p>
          ) : (
            turns.map((turn) => {
              if (turn.kind === 'user') {
                return (
                  <div key={turn.id} className="rounded-md border bg-muted/40 p-3 flex flex-col gap-1">
                    <div className="flex items-center justify-between text-xs text-muted-foreground">
                      <span className="font-medium text-foreground">You</span>
                      {turn.subjectId !== null && (
                        <span className="font-mono">subject_id: {turn.subjectId}</span>
                      )}
                    </div>
                    <p className="text-sm whitespace-pre-wrap">{turn.message}</p>
                  </div>
                )
              }

              const { output } = turn
              const isBlocked = output.blocked.length > 0
              const citations = extractCitations(output.steps)
              const policyDenials = extractPolicyDenials(output.steps)

              return (
                <div
                  key={turn.id}
                  className={
                    isBlocked
                      ? 'rounded-md border border-red-300 bg-red-50/40 dark:border-red-800 dark:bg-red-950/20 p-3 flex flex-col gap-2.5'
                      : 'rounded-md border bg-background p-3 flex flex-col gap-2.5'
                  }
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div className="flex items-center gap-2">
                      <span className="font-medium text-foreground">Assistant</span>
                      {isBlocked && (
                        <span className="rounded border border-red-300 bg-red-50 px-1.5 py-0.5 font-mono text-[11px] font-semibold uppercase text-red-900 dark:border-red-800 dark:bg-red-950/60 dark:text-red-200">
                          Blocked ({output.blocked.join(', ')})
                        </span>
                      )}
                    </div>
                    <span className="font-mono text-muted-foreground">
                      {output.tokens} tokens
                    </span>
                  </div>

                  <p className="text-sm whitespace-pre-wrap">{output.answer}</p>

                  {citations.length > 0 && (
                    <div className="text-xs text-muted-foreground">
                      <span className="font-medium text-foreground">Citations: </span>
                      <span>{citations.join(', ')}</span>
                    </div>
                  )}

                  {policyDenials.length > 0 && (
                    <div className="flex flex-col gap-1.5">
                      {policyDenials.map((denial, idx) => (
                        <div
                          key={`${denial.toolName}-${idx}`}
                          className="rounded border border-red-300 bg-red-50 px-2.5 py-1.5 text-xs text-red-950 dark:border-red-800 dark:bg-red-950/50 dark:text-red-100"
                        >
                          <div className="font-medium">
                            Policy denial on tool <span className="font-mono">{denial.toolName}</span>
                          </div>
                          <div className="font-mono text-[11px] mt-0.5">
                            Reasons: {denial.reasons.length > 0 ? denial.reasons.join(', ') : denial.raw}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}

                  <div className="flex flex-wrap items-start justify-between gap-3 pt-1 border-t">
                    <div className="flex-1 min-w-[240px]">
                      <GuardrailsTable guards={output.guards} />
                    </div>
                    <button
                      type="button"
                      onClick={() => setAuditRunId(output.run_id)}
                      className="text-xs font-medium underline underline-offset-4 text-foreground hover:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded cursor-pointer shrink-0"
                    >
                      Audit record
                    </button>
                  </div>
                </div>
              )
            })
          )}
          {sending && (
            <p className="text-xs text-muted-foreground">
              Running guardrails and assistant...
            </p>
          )}
          <div ref={endRef} />
        </div>

        {chatError && (
          <p className="rounded-md border border-red-300 bg-red-50 px-3 py-2 text-xs text-red-900 dark:border-red-800 dark:bg-red-950/60 dark:text-red-200">
            {chatError}
          </p>
        )}

        <div className="rounded-md border bg-muted/40 px-3 py-2.5 text-xs text-muted-foreground">
          <p className="font-medium text-foreground mb-1">AI disclosure</p>
          {disclosure ? (
            <p className="whitespace-pre-line">{disclosure}</p>
          ) : disclosureError ? (
            <p className="text-red-700 dark:text-red-300">{disclosureError}</p>
          ) : (
            <p>Loading disclosure...</p>
          )}
        </div>

        <form onSubmit={handleSubmit} className="flex flex-col gap-2">
          <div className="flex flex-wrap items-end gap-2">
            <label className="flex flex-col gap-1 text-xs">
              <span className="text-muted-foreground">Subject ID (optional)</span>
              <Input
                type="number"
                min={1}
                step={1}
                value={subjectIdInput}
                onChange={(e) => setSubjectIdInput(e.target.value)}
                placeholder="e.g. 1"
                className="w-32"
              />
            </label>
          </div>
          <div className="flex gap-2 items-end">
            <Textarea
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask a bank support question (Enter to send, Shift+Enter for newline)"
              rows={2}
              disabled={sending}
              aria-label="Chat message"
            />
            <Button type="submit" disabled={sending || !message.trim()}>
              {sending ? 'Sending...' : 'Send'}
            </Button>
          </div>
        </form>
      </section>

      <NotificationsPanel refreshSignal={notifRefresh} />

      <AuditDialog
        runId={auditRunId}
        onOpenChange={(open) => {
          if (!open) {
            setAuditRunId(null)
          }
        }}
      />
    </div>
  )
}
