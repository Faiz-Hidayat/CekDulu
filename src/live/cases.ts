import type { Artifact, CaseReport, Check, Signal } from '../analysis/model'

const snapshotFindings: Record<Signal, string> = {
  strong_flag: 'Pemeriksaan ini menemukan indikasi kuat.',
  warning: 'Pemeriksaan ini menemukan indikasi yang perlu ditinjau.',
  no_flag: 'Pemeriksaan ini tidak menemukan indikasi relevan.',
  unknown: 'Detail bahan telah dilepas dari riwayat.',
}

export function historySnapshot(report: CaseReport): CaseReport {
  if (report.mode === 'mock') return report
  return {
    ...report,
    artifacts: report.artifacts.map(({ sha256, ...artifact }) => ({
      ...artifact,
      displayValue: 'Detail bahan disamarkan dalam riwayat.',
    })),
    checks: report.checks.map(({ retryable, retryAt, ...check }) => check),
    evidence: report.evidence.map(({ rawResult, ...evidence }) => ({
      ...evidence,
      finding: snapshotFindings[evidence.signal],
    })),
  }
}

export function appendLiveReport(old: CaseReport, added: CaseReport): CaseReport {
  const key = (id: string) => added.id + '/' + id
  return {
    ...old,
    imageScope: undefined,
    artifacts: [
      ...old.artifacts,
      ...added.artifacts.map((artifact) => ({
        ...artifact,
        id: key(artifact.id),
        parentId: artifact.parentId ? key(artifact.parentId) : undefined,
        authenticity: artifact.authenticity && {
          ...artifact.authenticity,
          evidenceIds: artifact.authenticity.evidenceIds.map(key),
        },
      })),
    ],
    checks: [...old.checks, ...added.checks.map((check) => ({ ...check, id: key(check.id), artifactId: key(check.artifactId) }))],
    evidence: [...old.evidence, ...added.evidence.map((entry) => ({ ...entry, id: key(entry.id), checkId: key(entry.checkId) }))],
    actions: [...old.actions, ...added.actions.map((action) => ({ ...action, evidenceIds: action.evidenceIds.map(key) }))],
  }
}

export function retryMaterial(report: CaseReport, now: number) {
  for (const check of report.checks) {
    if ((!check.retryable && !hasQrLookupWithoutConsent(report, check)) || (check.retryAt && Date.parse(check.retryAt) > now)) continue
    const artifact = report.artifacts.find(({ id }) => id === check.artifactId)
    if (artifact?.sha256) return { artifact, path: '/api/check-hash', data: { sha256: artifact.sha256 } }
    if (artifact?.kind === 'hash' && /^[a-f\d]{64}$/i.test(artifact.displayValue)) {
      return { artifact, path: '/api/check-hash', data: { sha256: artifact.displayValue } }
    }
    if (artifact?.kind === 'url') {
      if (/^https?:\/\//i.test(artifact.displayValue)) {
        return { artifact, path: '/api/check-url', data: { url: artifact.displayValue } }
      }
      if (localCheckId(check).startsWith('check-host-')) {
        return { artifact, path: '/api/check-host', data: { target: artifact.displayValue } }
      }
    }
  }
  return undefined
}

export function hasQrLookupWithoutConsent(report: CaseReport, check: Check): boolean {
  if (localCheckId(check) !== 'check-url-reputation' || check.reason !== 'Pengguna belum memberikan izin.') return false
  const url = report.artifacts.find(({ id }) => id === check.artifactId)
  return Boolean(url && /^https?:\/\//i.test(url.displayValue)
    && report.artifacts.some(({ id, kind }) => kind === 'qr' && id === url.parentId))
}

function localCheckId(check: Check): string {
  return (check.id.split('/').at(-1) ?? check.id).replace(/-\d+$/, '')
}

export function replaceLiveLookup(old: CaseReport, artifact: Artifact, update: CaseReport): CaseReport {
  const currentChecks = old.checks.filter((check) => check.artifactId === artifact.id && check.method === 'lookup')
  const checkIds = new Map<string, string>()
  const replacements = new Map<string, Check>()
  const newChecks: Check[] = []
  for (const check of update.checks.filter((check) => check.method === 'lookup')) {
    const previous = currentChecks.find((entry) => localCheckId(entry) === localCheckId(check))
    const id = previous?.id ?? update.id + '/' + check.id
    checkIds.set(check.id, id)
    const current = { ...check, id, artifactId: artifact.id }
    if (previous) {
      replacements.set(id, current)
    } else {
      newChecks.push(current)
    }
  }
  const freshEvidence = update.evidence.flatMap((entry) => {
    const id = checkIds.get(entry.checkId)
    return id ? [{ ...entry, id: update.id + '/' + entry.id, checkId: id }] : []
  })
  const verdict = artifact.verdict === 'UNSAFE' || artifact.verdict === 'SUSPICIOUS' ? artifact.verdict : update.verdict
  const parent = old.artifacts.find(({ id }) => id === artifact.parentId)
  return {
    ...old,
    artifacts: old.artifacts.map((entry) => {
      if (entry.id === artifact.id || (parent?.kind === 'qr' && entry.id === parent.id)) {
        return { ...entry, verdict: verdict ?? undefined }
      }
      if (parent?.kind === 'message' && entry.id === parent.id && entry.verdict === 'INCONCLUSIVE' && verdict === 'NOT_FLAGGED') {
        return { ...entry, verdict: undefined }
      }
      return entry
    }),
    checks: [...old.checks.map((check) => replacements.get(check.id) ?? check), ...newChecks],
    evidence: [...old.evidence, ...freshEvidence],
  }
}
