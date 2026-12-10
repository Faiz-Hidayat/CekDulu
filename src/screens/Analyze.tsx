import { useLayoutEffect, useRef } from 'react'
import type { AnalysisPlan, AnalysisStatus, Artifact, CaseReport, ImageScope } from '../analysis/model'
import reviewDossier from '../assets/review-dossier.webp'
import { artifactFamily, artifactIcon, Button, Icon, InlineNotice, StatusBadge } from '../components/ui'
import { Checkbox } from '../components/primitives/Checkbox'
import '../screens/policy.css'
import { ImagePreview } from '../components/ImagePreview'
import { WorkspaceHeader } from '../components/Workspace'

export interface ReviewState {
  plan: AnalysisPlan
  confirmed: boolean
  text: string
  optional: string[]
  approvedExternalChecks: string[]
  imageScope?: ImageScope
}

export function defaultReview(plan: AnalysisPlan): ReviewState {
  return {
    plan, confirmed: !plan.confirmation, text: plan.confirmation?.initialText ?? '',
    optional: [], approvedExternalChecks: [], imageScope: plan.imageScope,
  }
}

export function checksForReview({ plan, imageScope }: ReviewState) {
  if (imageScope === 'authenticity') return plan.checks.filter(({ method }) => method === 'authenticity')
  if (imageScope === 'security') return plan.checks.filter(({ method }) => method !== 'authenticity')
  return plan.checks
}

const imageScopes = [
  { value: 'authenticity', label: 'Keaslian gambar', description: 'Cek indikasi gambar buatan AI dan deepfake.' },
  { value: 'security', label: 'Keamanan file', description: 'Cek format, SHA-256, dan reputasi file.' },
  { value: 'combined', label: 'Keduanya', description: 'Lihat penilaian keaslian dan keamanan dalam satu laporan.' },
] as const

export function ArtifactList({ artifacts, confirmed = true }: { artifacts: Artifact[]; confirmed?: boolean }) {
  return (
    <ul className="rows artifact-list">
      {artifacts.map((artifact) => {
        const parent = artifacts.find(({ id }) => id === artifact.parentId)
        return (
          <li className="detail-row motion-in" key={artifact.id}>
            <span className="tile-icon artifact-icon" data-family={artifactFamily[artifact.kind]}><Icon name={artifactIcon[artifact.kind]} /></span>
            <div className="row-content">
              <strong>{artifact.label}</strong>
              {parent && <span className="small muted">Dari {parent.label.toLowerCase()}</span>}
              {artifact.imageInfo && <span className="small muted">
                {artifact.imageInfo.format} · {Math.max(1, Math.round(artifact.imageInfo.size / 1024)).toLocaleString('id-ID')} KB
              </span>}
              {artifact.kind === 'hash' ? <code>{artifact.displayValue}</code> :
                <span className="muted">{artifact.extractionStatus === 'needs_confirmation' && !confirmed ? 'Menunggu konfirmasi' : artifact.displayValue}</span>}
            </div>
          </li>
        )
      })}
    </ul>
  )
}

interface AnalyzerProps {
  review: ReviewState
  adding: boolean
  onUpdate: (review: ReviewState) => void
  onBack: () => void
  onRun: (allowExternal: boolean, approvedExternalChecks?: string[]) => void
  preview?: File
  error?: string
  // Persetujuan diberikan sekali di halaman Ketentuan & Privasi, bukan per cek.
  externalAllowed: boolean
  onOpenPolicy: () => void
}

export function Analyzer({ review, adding, onUpdate, onBack, onRun, error, preview, externalAllowed, onOpenPolicy }: AnalyzerProps) {
  const { plan, confirmed, text, optional, approvedExternalChecks, imageScope } = review
  const perCheck = plan.externalConsent === 'per-check'
  const authenticityOnly = imageScope === 'authenticity'
  const visibleChecks = checksForReview(review)
  const externalChecks = visibleChecks.filter((check) => check.external && (perCheck || check.required || optional.includes(check.id)))
  const activeApprovals = externalAllowed ? externalChecks.map(({ id }) => id) : []
  const recipients = [...new Set(externalChecks.flatMap(({ external }) => external ? external.recipient.split(' dan ') : []))]
  const checksImageAuthenticity = externalChecks.some(({ method }) => method === 'authenticity')
  const live = plan.example.id.startsWith('live-')
  const expected = plan.confirmation?.exampleText
  const textMatches = expected === undefined || text.trim() === expected.trim()
  const assetPath = plan.example.input.kind === 'file' ? plan.example.input.publicPath : undefined
  const confirmRef = useRef<HTMLButtonElement>(null)
  const startRef = useRef<HTMLButtonElement>(null)
  const nextFocus = useRef<'confirm' | 'next-step' | null>(null)

  useLayoutEffect(() => {
    if (nextFocus.current === 'confirm') confirmRef.current?.focus()
    if (nextFocus.current === 'next-step') startRef.current?.focus()
    nextFocus.current = null
  }, [text, confirmed])

  return (
    <>
      <WorkspaceHeader
        stage="analyzer"
        title={adding ? 'Tinjau bahan tambahan' : 'Tinjau pemeriksaan'}
        description={plan.example.preview ? `Pratinjau P1 · ${plan.example.title}` : plan.example.title}
        action={<Button styleKind="quiet" icon="back" onClick={onBack}>{adding ? 'Kembali ke hasil' : 'Kembali ke input'}</Button>}
      />

      <div className="workspace-grid review-grid">
        {imageScope && (
          <section className="panel screen-panel workspace-wide motion-in" aria-labelledby="image-scope-heading">
            <h2 id="image-scope-heading">Pilih jenis pemeriksaan</h2>
            <fieldset className="image-scope-options" aria-labelledby="image-scope-heading">
              {imageScopes.map(({ value, label, description }) => (
                <label className="image-scope-option" key={value}>
                  <input type="radio" name="image-scope" value={value} checked={value === imageScope}
                    aria-labelledby={`image-scope-label-${value}`} aria-describedby={`image-scope-note-${value}`}
                    onChange={() => {
                      const next = { ...review, imageScope: value }
                      onUpdate(next)
                    }} />
                  <span>
                    <strong id={`image-scope-label-${value}`}>{label}</strong>
                    <span id={`image-scope-note-${value}`} className="small muted">{description}</span>
                  </span>
                </label>
              ))}
            </fieldset>
          </section>
        )}
        <section className="panel screen-panel motion-in" aria-labelledby="materials-heading">
          <div className="materials-intro">
            <h2 id="materials-heading">Bahan pemeriksaan</h2>
            <img className="materials-art motion-in" src={reviewDossier} alt="" decoding="async" />
          </div>
          <ArtifactList artifacts={plan.artifacts} confirmed={confirmed} />
          {preview && <ImagePreview file={preview} />}
          {assetPath?.endsWith('.png') && <img className="fixture-preview" src={assetPath} alt={`Pratinjau simulasi: ${plan.example.title}`} />}

          {plan.confirmation && (
            <div className="confirmation">
              {plan.confirmation.preview && <div className="row-content">
                <strong>Isi kode QR</strong>
                <p className="small muted">{plan.confirmation.preview}</p>
                <p className="small muted">Periksa isinya sebelum mengonfirmasi.</p>
              </div>}
              {expected !== undefined && (
                <>
                  <label className="field-label" htmlFor="extracted-text">Teks hasil ekstraksi simulasi</label>
                  <textarea id="extracted-text" className="text-input" rows={3} maxLength={4000} value={text}
                    onChange={(event) => onUpdate({ ...review, text: event.target.value, confirmed: false })} />
                  {!textMatches && <p className="small muted">Periksa ejaan hasil ekstraksi. Gunakan teks contoh jika perlu.</p>}
                </>
              )}
              <div className="action-row">
                <span className={confirmed ? 'confirmed motion-in' : 'visually-hidden'} role="status">{confirmed && <><Icon name="check" size={18} />Hasil dikonfirmasi</>}</span>
                {!confirmed && <Button ref={confirmRef} styleKind="secondary" icon="check" disabled={!textMatches} onClick={() => {
                  nextFocus.current = 'next-step'
                  onUpdate({ ...review, confirmed: true })
                }}>{plan.confirmation.label}</Button>}
                {expected !== undefined && !textMatches && <Button styleKind="quiet" onClick={() => {
                  nextFocus.current = 'confirm'
                  onUpdate({ ...review, text: expected, confirmed: false })
                }}>Gunakan teks contoh</Button>}
              </div>
            </div>
          )}
        </section>

        <section className="panel screen-panel motion-in" aria-labelledby="checks-heading">
          <h2 id="checks-heading">Pemeriksaan yang dipilih</h2>
          <ul className="rows">
            {visibleChecks.map((check) => {
              const labelId = `check-caption-${check.id}`
              const checkRequired = check.required || authenticityOnly
              const copy = <span className="row-content">
                <strong id={labelId}>{check.label}</strong>
                <span className="small muted">
                  {authenticityOnly ? 'Cek utama' : checkRequired ? (check.external ? 'Untuk cakupan lengkap' : 'Cek dasar') : 'Opsional'} · {check.external ? (externalAllowed ? 'Layanan eksternal' : 'Eksternal, nonaktif') : live ? 'Lokal' : 'Lokal (simulasi)'}
                </span>
              </span>
              return (
                <li className="detail-row check-plan motion-in" key={check.id}>
                  {checkRequired || (perCheck && check.external) ? (
                    <div className="check-choice-static"><span className={`tile-icon ${check.external ? 'guide-icon' : ''}`}><Icon name={check.external ? 'link' : 'checkList'} /></span>{copy}</div>
                  ) : (
                    <label className="check-choice" htmlFor={`choose-${check.id}`}>
                      <span className="check-choice-mark">
                        <Checkbox id={`choose-${check.id}`} aria-labelledby={labelId} checked={optional.includes(check.id)} onCheckedChange={(checked) => {
                          const next = checked === true ? [...optional, check.id] : optional.filter((id) => id !== check.id)
                          onUpdate({ ...review, optional: next })
                        }} />
                      </span>
                      {copy}
                    </label>
                  )}
                </li>
              )
            })}
          </ul>
        </section>

        {plan.notice && <div className="workspace-wide"><InlineNotice>{plan.notice}</InlineNotice></div>}
        {externalChecks.length > 0 && (
          <section className="panel screen-panel external-panel workspace-wide motion-in"
            data-state={!live ? 'demo' : externalAllowed ? 'on' : 'off'} aria-labelledby="external-heading">
            <span className="tile-icon external-icon" aria-hidden="true"><Icon name="lock" /></span>
            <div className="external-copy">
              <h2 id="external-heading">
                {!live ? 'Layanan eksternal · simulasi' : externalAllowed ? 'Layanan eksternal aktif' : 'Layanan eksternal nonaktif'}
              </h2>
              <p id="external-note">
                {!live
                  ? 'Data demo tetap di perangkat. Pada pemeriksaan live, penerima dan data yang dikirim mengikuti Ketentuan & Privasi.'
                  : externalAllowed
                  ? `Sesuai persetujuan Anda, hanya data yang tercantum di Ketentuan & Privasi yang dikirim.${checksImageAuthenticity ? ' Gunakan gambar yang boleh dibagikan.' : ''}`
                  : authenticityOnly
                  ? 'Cek keaslian gambar memerlukan Sightengine. Aktifkan layanan eksternal untuk menjalankannya.'
                  : 'Hanya cek lokal yang dijalankan, jadi hasil bisa belum dapat disimpulkan.'}
              </p>
              {live && externalAllowed && (
                <>
                  <p className="small muted">{[...new Set(externalChecks.map((check) => check.external?.data))].join(' · ')}</p>
                  <ul className="recipient-list" aria-label="Layanan yang dipakai">
                  {recipients.map((name) => <li key={name}>{name}</li>)}
                  </ul>
                </>
              )}
            </div>
            <button type="button" className="link-button external-link" onClick={onOpenPolicy}>
              {live && !externalAllowed ? 'Aktifkan' : 'Ketentuan & Privasi'}
              <Icon name="arrow" size={16} />
            </button>
          </section>
        )}
      </div>

      {error && <InlineNotice danger>{error}</InlineNotice>}
      <div className="workspace-actions analyzer-actions motion-in">
        <Button
          ref={startRef}
          suffix="arrow"
          aria-describedby={externalChecks.length > 0 ? 'external-note' : undefined}
          disabled={!confirmed || (authenticityOnly && activeApprovals.length === 0)}
          onClick={() => perCheck
            ? onRun(activeApprovals.length > 0, activeApprovals)
            : onRun(activeApprovals.length > 0)}
        >
          {authenticityOnly ? 'Cek keaslian gambar' : externalChecks.length > 0 && activeApprovals.length === 0 ? 'Periksa secara lokal' : live
            ? 'Mulai pemeriksaan'
            : 'Mulai simulasi'}
        </Button>
      </div>
    </>
  )
}

export function CheckList({ report }: { report: CaseReport }) {
  return (
    <ul className="rows check-rows">
      {report.checks.map((check) => (
        <li className="check-row motion-in" data-check-status={check.status ?? 'skipped'} data-coverage={check.coverage} key={check.id}>
          <div className="row-content">
            <strong>{check.label}</strong>
            <span className="small muted">{check.source}</span>
            {check.reason && <span className="small">{check.reason}</span>}
          </div>
          <StatusBadge status={check.status} check={check} />
        </li>
      ))}
    </ul>
  )
}

export function Progress({
  report,
  stage,
  checked,
  plannedChecks,
  onCancel,
}: {
  report?: CaseReport
  stage?: string
  checked?: Record<string, AnalysisStatus | null>
  plannedChecks?: ReviewState['plan']['checks']
  onCancel: () => void
}) {
  const status = report?.status ?? 'running'

  const checks = report?.checks ?? []
  const total = checks.length
  const processed = checks.filter(
    (check) => check.status != null &&
      check.status !== 'pending' &&
      check.status !== 'running'
  ).length
  const percentage = total > 0 ? Math.round((processed / total) * 100) : 0

  return (
    <>
      <WorkspaceHeader
        stage="progress"
        title="Proses pemeriksaan"
        description="Hasil akan terbuka saat pemeriksaan selesai."
      />
      <div className="workspace-grid progress-grid">
        <section className="panel screen-panel progress-panel motion-in" aria-labelledby="progress-heading">
          <div className="section-heading">
            <h2 id="progress-heading">Progres pemeriksaan</h2>
            <span role="status">
              <StatusBadge status={status} />
            </span>
          </div>

          <div className="scan-progress">
            <div className="scan-progress-info" role="status">
              <span>
                {total > 0
                  ? `${processed} dari ${total} cek diproses`
                  : stage ?? 'Menyiapkan pemeriksaan…'}
              </span>
              {total > 0 && processed > 0 && (
                <strong>{percentage}%</strong>
              )}
            </div>
            <progress
              className="scan-progress-bar"
              value={processed > 0 ? processed : undefined}
              max={total || 1}
              aria-label="Progres pemeriksaan"
            />
          </div>

          {report ? (
            <CheckList report={report} />
          ) : plannedChecks?.length ? (
            <ul className="rows check-rows">
              {plannedChecks.map((check) => (
                <li className="check-row" key={check.id}>
                  <div className="row-content">
                    <strong>{check.label}</strong>
                    <span className="small muted">{check.source}</span>
                  </div>
                {checked && check.id in checked
                  ? <StatusBadge status={checked[check.id]} />
                  : <span className="small muted">Menunggu hasil</span>}
                </li>
              ))}
            </ul>
          ) : (
            <p className="small muted">Menunggu hasil pemeriksaan.</p>
          )}

          <div className="progress-actions">
            <Button styleKind="secondary" icon="close" onClick={onCancel}>Batalkan</Button>
          </div>
        </section>
        <div className="scan-illustration motion-in" data-active={status === 'pending' || status === 'running'} aria-hidden="true">
          <div className="scan-window">
            <div className="scan-paper scan-paper-back" />
            <div className="scan-paper scan-paper-front"><Icon name="file" size={34} /><span /><span /><span /></div>
            <div className="scan-beam" />
          </div>
        </div>
      </div>
    </>
  )
}
