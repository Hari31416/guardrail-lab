import type { Verdict } from '@/api'
import { cn } from '@/lib/utils'

const VERDICT_STYLES: Record<Verdict, string> = {
  allow:
    'border-emerald-300 bg-emerald-50 text-emerald-900 dark:border-emerald-800 dark:bg-emerald-950/50 dark:text-emerald-200',
  redact:
    'border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-800 dark:bg-amber-950/50 dark:text-amber-200',
  flag:
    'border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-800 dark:bg-amber-950/50 dark:text-amber-200',
  block:
    'border-red-300 bg-red-50 text-red-900 dark:border-red-800 dark:bg-red-950/60 dark:text-red-200',
}

export function VerdictTag({ verdict }: { verdict: Verdict }) {
  return (
    <span
      className={cn(
        'inline-block rounded border px-1.5 py-0.5 font-mono text-[11px] font-semibold uppercase leading-none',
        VERDICT_STYLES[verdict],
      )}
    >
      {verdict}
    </span>
  )
}

export function guardRowClass(verdict: Verdict): string {
  if (verdict === 'block') {
    return 'bg-red-50/70 dark:bg-red-950/30'
  }
  if (verdict === 'redact' || verdict === 'flag') {
    return 'bg-amber-50/60 dark:bg-amber-950/25'
  }
  return ''
}
