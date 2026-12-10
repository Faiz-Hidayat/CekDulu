import { useEffect, useState } from 'react'
import type { AnalysisStatus, Artifact, CaseReport, Check, DemoExample, Evidence, Method, Signal, Verdict } from '../analysis/model'
import unsafeArt from '../assets/reports/unsafe.webp'
import suspiciousArt from '../assets/reports/suspicious.webp'
import notFlaggedArt from '../assets/reports/not-flagged.webp'
import inconclusiveArt from '../assets/reports/inconclusive.webp'
import unassessedArt from '../assets/reports/unassessed.webp'
import { artifactIcon, Button, DateLabel, DemoBadge, Icon, InlineNotice, StatusBadge, VerdictBadge, verdictPresentation } from '../components/ui'
import { WorkspaceHeader } from '../components/Workspace'
import { ImagePreview } from '../components/ImagePreview'
import { ArtifactList, CheckList } from './Analyze'
import { hasQrLookupWithoutConsent, retryMaterial } from '../live/cases'

export interface SavedCase {
  example: DemoExample
  report: CaseReport
}

const methodLabels: Record<Method, string> = {
  context: 'Konteks pesan', extraction: 'Ekstraksi', lookup: 'Pencarian reputasi', static: 'Analisis statis', dynamic: 'Analisis dinamis', authenticity: 'Keaslian media',
}
const signalLabels: Record<Signal, string> = {
  strong_flag: 'Deteksi kuat', warning: 'Indikator mencurigakan', no_flag: 'Tanpa temuan relevan', unknown: 'Belum diketahui',
}
const authenticityLabels = {
  possible_ai_generated: 'Kemungkinan dibuat AI', possible_manipulated: 'Kemungkinan dimanipulasi',
  no_indication: 'Indikasi AI dan deepfake rendah', inconclusive: 'Belum dapat disimpulkan', not_checked: 'Belum diperiksa',
}

function formatScore(score?: number) {
  if (score === undefined) return 'Tidak tersedia'
  if (score > 0 && score < 0.0001) return '<0,01%'
  return `${(score * 100).toLocaleString('id-ID', { maximumFractionDigits: 2 })}%`
}

const generatorLabels = new Map([
  ['dalle', 'DALL·E'], ['firefly', 'Firefly'], ['flux', 'Flux'], ['gan', 'GAN'], ['gpt', 'GPT'], ['hidream', 'HiDream'],
  ['midjourney', 'Midjourney'], ['qwen', 'Qwen'],
  ['stable_diffusion', 'Stable Diffusion'], ['cosmos', 'Cosmos'], ['z_image', 'Z-Image'],
  ['other', 'Generator lain'],
])

function ScoreRows({ rows }: { rows: Array<readonly [string, number | undefined]> }) {
  return (
    <ul className="media-scores">
      {rows.map(([label, score]) => (
        <li className="media-score" key={label}>
          <span>{label}</span>
          <strong>{formatScore(score)}</strong>
          {score !== undefined && <span className="media-score-track" aria-hidden="true">
            <span style={{ width: `${score * 100}%` }} />
          </span>}
        </li>
      ))}
    </ul>
  )
}

function MediaAuthenticity({ artifacts, preview, wide, primaryStatus }:
  { artifacts: Artifact[]; preview?: File; wide: boolean; primaryStatus?: AnalysisStatus }) {
  const results = artifacts.filter(({ authenticity }) => authenticity)
  if (results.length === 0) return null

  return (
    <section className={`panel screen-panel authenticity-panel motion-in${wide ? ' workspace-wide' : ''}`}
      aria-labelledby="auth-heading" data-primary={Boolean(primaryStatus)}>
      <div className="section-heading">
        <h2 id="auth-heading">Keaslian media</h2>
        {primaryStatus && <StatusBadge status={primaryStatus} />}
      </div>
      <div className="media-content" data-preview={Boolean(preview)}>
        {preview && <ImagePreview file={preview} />}
        <div className="media-results">
          {results.map(({ id, authenticity: result }) => {
            if (!result) return null
            const { scores, generators } = result
            const modelScores = Object.entries(generators ?? {}).sort((a, b) => b[1] - a[1])
            return (
              <div className="media-assessment" key={id}>
                <p className="authenticity-assessment"><Icon name="image" />{authenticityLabels[result.assessment]}</p>
                {(scores || modelScores.length > 0) && <>
                  <ScoreRows rows={[['Gambar buatan AI', scores?.aiGenerated], ['Manipulasi wajah (deepfake)', scores?.deepfake]]} />
                  <p className="small muted">Skor bersumber dari API Sightengine.</p>
                  {modelScores.length > 0 ? (
                    <details className="generator-scores">
                      <summary>Rincian per generator <Icon name="chevron" size={16} /></summary>
                      <ScoreRows rows={modelScores.map(([name, value]) => [
                        generatorLabels.get(name) ?? name.replaceAll('_', ' '), value,
                      ])} />
                    </details>
                  ) : <p className="small muted">Respons API Sightengine untuk hasil ini belum menyertakan skor per generator.</p>}
                </>}
              </div>
            )
          })}
        </div>
      </div>
    </section>
  )
}

const verdictArtwork = {
  UNSAFE: unsafeArt,
  SUSPICIOUS: suspiciousArt,
  NOT_FLAGGED: notFlaggedArt,
  INCONCLUSIVE: inconclusiveArt,
  UNASSESSED: unassessedArt,
} satisfies Record<Verdict | 'UNASSESSED', string>

function EvidenceItem({ entry, check, showAttempt }: { entry: Evidence; check?: Check; showAttempt: boolean }) {
  const attempt = entry.attemptId === check?.attemptId ? 'current' : 'previous'
  return (
    <article className="evidence-item motion-in" id={`evidence-${entry.id}`}>
      {showAttempt && (
        <span className="attempt-tag" data-attempt={attempt}>
          {attempt === 'current' ? 'Percobaan terbaru' : 'Percobaan sebelumnya'}
        </span>
      )}
      <p className="evidence-finding"><strong>{entry.finding}</strong></p>
      <dl className="evidence-meta">
        {check && <div><dt>Sumber</dt><dd>{check.source} · {methodLabels[check.method]}</dd></div>}
        <div><dt>Sinyal</dt><dd>{signalLabels[entry.signal]}</dd></div>
        <div><dt>Waktu diambil</dt><dd><DateLabel value={entry.retrievedAt} /></dd></div>
        {entry.analyzedAt && <div><dt>Waktu sumber</dt><dd><DateLabel value={entry.analyzedAt} /></dd></div>}
        {entry.rawResult && <div><dt>Hasil sumber</dt><dd>{entry.rawResult}</dd></div>}
        {entry.limitations.length > 0 && <div><dt>Batasan</dt><dd>{entry.limitations.join(' ')}</dd></div>}
      </dl>
    </article>
  )
}

function EvidencePanel({ report }: { report: CaseReport }) {
  const checksById = new Map(report.checks.map((check) => [check.id, check]))
  const checksWithPreviousEvidence = new Set<string>()
  for (const { checkId, attemptId } of report.evidence) {
    const currentAttemptId = checksById.get(checkId)?.attemptId
    if (currentAttemptId !== undefined && attemptId !== currentAttemptId) {
      checksWithPreviousEvidence.add(checkId)
    }
  }

  return (
    <details className="panel evidence-panel motion-in">
      <summary>
        <span className="evidence-summary-icon"><Icon name="checkList" /></span>
        <span className="evidence-summary-label">Lihat bukti</span>
        <span className="evidence-count">{report.evidence.length} catatan</span>
        <Icon name="chevron" />
      </summary>
      <div className="evidence-groups">
        {report.artifacts.map((artifact) => {
          const checkIds = new Set(report.checks.filter(({ artifactId }) => artifactId === artifact.id).map(({ id }) => id))
          const evidence = report.evidence.filter(({ checkId }) => checkIds.has(checkId)).sort((a, b) => a.retrievedAt.localeCompare(b.retrievedAt))
          return (
            <section className="evidence-group" key={artifact.id}>
              <div className="section-heading"><h3><Icon name={artifactIcon[artifact.kind]} size={18} />{artifact.label}</h3>{artifact.verdict && <VerdictBadge verdict={artifact.verdict} />}</div>
              {artifact.sha256 && <p className="small"><strong>SHA-256</strong> <code>{artifact.sha256}</code></p>}
              {evidence.length === 0 ? <p className="small muted">Belum ada bukti untuk bahan ini.</p> : (
                <div className="evidence-items">
                  {evidence.map((entry) => (
                    <EvidenceItem
                      key={entry.id}
                      entry={entry}
                      check={checksById.get(entry.checkId)}
                      showAttempt={checksWithPreviousEvidence.has(entry.checkId)}
                    />
                  ))}
                </div>
              )}
            </section>
          )
        })}
      </div>
    </details>
  )
}

export function Result({ record, addExample, onAdd, onRetry, onNew, error, preview, onIncidentHelp, externalAllowed, onOpenPolicy }:
  { record: SavedCase; addExample?: DemoExample; preview?: File; onAdd: () => void; onRetry: () => void; onNew: () => void; error?: string; onIncidentHelp?: () => void; externalAllowed: boolean; onOpenPolicy: () => void }) {
  const { report, example } = record
  const live = report.mode === 'live'
  const visual = report.verdict ? verdictPresentation[report.verdict] : { label: 'Keamanan belum dinilai', icon: 'unknown' as const, tone: 'process' }
  const artworkState = report.verdict ?? 'UNASSESSED'
  const retryable = report.checks.filter((check) => check.retryable || (live && hasQrLookupWithoutConsent(report, check)))
  const nextRetry = Math.min(...retryable.map(({ retryAt }) => retryAt ? Date.parse(retryAt) : 0))
  const [now, setNow] = useState(() => Date.now())

  useEffect(() => {
    if (retryable.length === 0 || nextRetry === 0) return
    const timer = window.setTimeout(() => setNow(Date.now()), Math.max(0, nextRetry - Date.now()) + 30)
    return () => window.clearTimeout(timer)
  }, [nextRetry, retryable.length])

  const retryWaiting = retryable.length > 0 && nextRetry > now
  const retryTarget = live ? retryMaterial(report, retryWaiting ? nextRetry : now) : undefined
  const imageResult = Boolean(report.imageScope)
  const authenticityOnly = report.imageScope === 'authenticity'
  const authenticityPanel = <MediaAuthenticity artifacts={report.artifacts} preview={preview} wide={imageResult}
    primaryStatus={authenticityOnly ? report.status : undefined} />
  const evidenceSignals = new Map(report.evidence.map(({ id, signal }) => [id, signal]))
  const actionPriority = (ids: string[]) => ids.some((id) => evidenceSignals.get(id) === 'strong_flag') ? 2
    : ids.some((id) => evidenceSignals.get(id) === 'warning') ? 1 : 0
  const actions = [...report.actions].sort((left, right) => actionPriority(right.evidenceIds) - actionPriority(left.evidenceIds))
  const actionTexts = [...new Set(actions.map(({ text }) => text))].slice(0, 3)

  return (
    <>
      <WorkspaceHeader
        stage="result"
        title="Hasil pemeriksaan"
        description={example.preview ? `Pratinjau P1 · ${example.title}` : example.title}
        meta={<><DateLabel value={report.createdAt} variant="chip" /><DemoBadge live={report.mode === 'live'} /></>}
      />

      <div className="workspace-grid report-grid">
        {authenticityOnly ? authenticityPanel : <div className="workspace-stack">
          <section className="panel result-panel motion-in" aria-labelledby="verdict-heading">
            <div className={`verdict-band tone-${visual.tone}`}>
              <div className="verdict-content">
                {imageResult && <p className="verdict-scope small">Keamanan file gambar</p>}
                <span className="verdict-icon motion-in"><Icon name={visual.icon} size={28} /></span>
                <h2 id="verdict-heading" className="motion-in">{visual.label}</h2>
                <StatusBadge status={report.status} />
              </div>
              <img className="verdict-art motion-in" data-verdict={artworkState} src={verdictArtwork[artworkState]} alt="" decoding="async" />
            </div>
            <div className="result-copy">
              {actionTexts.length > 0 && (
                <>
                  <h3 className="motion-in">Yang bisa Anda lakukan</h3>
                  <ul className="result-actions">
                    {actionTexts.map((text) => <li className="motion-in" key={text}><Icon name="arrow" size={18} /><span>{text}</span></li>)}
                  </ul>
                </>
              )}
              {report.summary && <p className="result-reason motion-in">{report.summary}</p>}
              {onIncidentHelp && report.verdict !== 'NOT_FLAGGED' && (
                <p className="incident-cta motion-in">
                  Sudah terlanjur klik, mengisi data, atau transfer?{' '}
                  <button type="button" className="link-button" onClick={onIncidentHelp}>Lihat langkah aman</button>
                </p>
              )}
            </div>
          </section>

          {!imageResult && authenticityPanel}
        </div>}

        <section className={`panel screen-panel coverage-panel motion-in${authenticityOnly ? ' workspace-wide' : ''}`} aria-labelledby="coverage-heading">
          <h2 id="coverage-heading">Cakupan pemeriksaan</h2>
          <CheckList report={report} />
          {retryable.length > 0 && (!live || retryTarget) && (
            <div className="retry-line" aria-live="polite">
              {live && !externalAllowed
                ? <Button styleKind="secondary" onClick={onOpenPolicy}>Aktifkan cek eksternal</Button>
                : <Button styleKind="secondary" icon="retry" disabled={retryWaiting} onClick={onRetry}>
                  {live ? 'Periksa ulang reputasi' : 'Ulangi cek yang gagal'}
                </Button>}
              {retryWaiting && <span className="small muted">{live ? 'Tunggu hingga jeda kuota berakhir.' : 'Tunggu jeda kuota simulasi.'}</span>}
            </div>
          )}
        </section>

        {imageResult && !authenticityOnly && authenticityPanel}
        <section className="panel screen-panel workspace-wide motion-in" aria-labelledby="result-artifacts">
          <h2 id="result-artifacts">Bahan yang diperiksa</h2>
          <ArtifactList artifacts={report.artifacts} />
        </section>
      </div>
      <EvidencePanel report={report} />

      {error && <InlineNotice danger>{error}</InlineNotice>}
      <div className="workspace-actions motion-in">
        <div className="action-row report-actions">
          <Button icon="plus" styleKind="secondary" onClick={onAdd} disabled={!live && !addExample}>Tambah bahan</Button>
          <Button suffix="arrow" onClick={onNew}>Cek baru</Button>
        </div>
        {report.mode === 'mock' && !addExample && <p className="small muted action-note">Bahan tambahan tersedia pada contoh tangkapan layar lowongan.</p>}
      </div>
    </>
  )
}
