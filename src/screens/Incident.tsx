import { useEffect, useRef, useState } from 'react'
import type { AnalysisService, IncidentPlan, IncidentScenario, IncidentUrgency } from '../analysis/model'
import { WorkspaceHeader } from '../components/Workspace'
import { Checkbox } from '../components/primitives/Checkbox'
import { Button, Icon, InlineNotice } from '../components/ui'
import type { IconName } from '../components/ui'
import './incident.css'

const groupIcon: Record<IncidentPlan['groups'][number]['when'], IconName> = {
  sekarang: 'clock', hari_ini: 'calendar', berikutnya: 'checkList',
}

const urgencyPresentation: Record<IncidentUrgency, { label: string; icon: IconName }> = {
  tinggi: { label: 'Mendesak', icon: 'danger' },
  sedang: { label: 'Perlu segera', icon: 'warning' },
  rendah: { label: 'Risiko rendah', icon: 'info' },
}

function hostOf(url: string) {
  try {
    return new URL(url).hostname
  } catch {
    return url
  }
}

function messageOf(failure: unknown) {
  return failure instanceof Error ? failure.message : 'Panduan belum dapat dimuat.'
}

/**
 * Halaman Darurat: pengguna memilih apa yang sudah terjadi, backend menyusun
 * langkah aman (pohon keputusan lokal) dari yang paling mendesak. CekDulu tidak
 * melapor atas nama pengguna; ia hanya menunjukkan kanal resmi.
 */
export function Incident({ service }: { service: AnalysisService }) {
  const [scenarios, setScenarios] = useState<IncidentScenario[]>()
  const [selected, setSelected] = useState<string[]>([])
  const [plan, setPlan] = useState<IncidentPlan>()
  const [error, setError] = useState<string>()
  const [attempt, setAttempt] = useState(0)
  const planHeading = useRef<HTMLHeadingElement>(null)

  useEffect(() => {
    if (!service.incidentScenarios) {
      setError('Panduan darurat memerlukan backend CekDulu.')
      return
    }
    const controller = new AbortController()
    service.incidentScenarios(controller.signal)
      .then((items) => { if (!controller.signal.aborted) setScenarios(items) })
      .catch((failure: unknown) => { if (!controller.signal.aborted) setError(messageOf(failure)) })
    return () => controller.abort()
  }, [service, attempt])

  useEffect(() => {
    if (!selected.length || !service.incidentPlan) {
      setPlan(undefined)
      return
    }
    const controller = new AbortController()
    service.incidentPlan(selected, controller.signal)
      .then((next) => { if (!controller.signal.aborted) setPlan(next) })
      .catch((failure: unknown) => { if (!controller.signal.aborted) setError(messageOf(failure)) })
    return () => controller.abort()
  }, [service, selected, attempt])

  function toggle(id: string, on: boolean) {
    setError(undefined)
    setPlan(undefined)
    setSelected((current) => on ? [...current, id] : current.filter((item) => item !== id))
  }

  const groups = plan?.urgency ? plan.groups : []
  const offsets = groups.map((_, index) => groups.slice(0, index).reduce((sum, group) => sum + group.steps.length, 0))
  const total = groups.reduce((sum, group) => sum + group.steps.length, 0)
  const urgency = plan?.urgency ? urgencyPresentation[plan.urgency] : undefined

  return (
    <div className="incident-screen">
      <WorkspaceHeader
        stage="history"
        title="Sudah terlanjur bertindak?"
        description="Pilih apa saja yang sudah terjadi. CekDulu menyusun langkah aman dari yang paling mendesak, beserta kanal resmi untuk melapor."
      />

      {error && (
        <div className="incident-error motion-in">
          <InlineNotice danger>{error} Bila uang Anda berisiko, hubungi bank dari perangkat tepercaya lewat kanal resminya.</InlineNotice>
          <Button styleKind="secondary" onClick={() => { setError(undefined); setPlan(undefined); setAttempt((count) => count + 1) }}>Coba lagi</Button>
        </div>
      )}

      <div className="incident-layout">
        <section className="panel incident-panel motion-in" aria-labelledby="incident-choose">
          <h2 id="incident-choose">Apa yang sudah terjadi?</h2>
          <p className="small muted">Boleh pilih lebih dari satu. Pilihan hanya dipakai untuk menyusun langkah dan tidak disimpan.</p>
          {scenarios ? (
            <ul className="incident-options" role="list">
              {scenarios.map(({ id, label }) => {
                const checked = selected.includes(id)
                return (
                  <li className="incident-option" key={id} data-checked={checked || undefined}>
                    <Checkbox id={`incident-${id}`} checked={checked} aria-labelledby={`incident-${id}-label`}
                      onCheckedChange={(value) => toggle(id, value === true)} />
                    <label id={`incident-${id}-label`} htmlFor={`incident-${id}`}>{label}</label>
                  </li>
                )
              })}
            </ul>
          ) : !error && <p className="small muted" role="status">Memuat pilihan…</p>}
          {total > 0 && (
            <button type="button" className="link-button incident-jump" onClick={() => {
              planHeading.current?.scrollIntoView({ block: 'start' })
              planHeading.current?.focus({ preventScroll: true })
            }}>
              Lihat {total} langkah <Icon name="arrow" size={16} />
            </button>
          )}
        </section>

        <section className="panel incident-panel incident-plan motion-in" aria-labelledby="incident-plan-heading">
          <h2 id="incident-plan-heading" ref={planHeading} tabIndex={-1}>Langkah aman</h2>
          {plan && urgency ? (
            <>
              <p className="incident-urgency" data-level={plan.urgency} key={plan.urgency}>
                <Icon name={urgency.icon} size={18} />{urgency.label}
              </p>
              <p className="incident-summary" key={plan.summary}>{plan.summary}</p>
              {groups.map((group, index) => (
                <section className="incident-group" key={group.when} aria-labelledby={`incident-${group.when}`}>
                  <h3 id={`incident-${group.when}`}><Icon name={groupIcon[group.when]} size={18} />{group.label}</h3>
                  <ol className="incident-steps" start={offsets[index] + 1}>
                    {group.steps.map((step, position) => (
                      <li className="incident-step" key={step.id}>
                        <span className="incident-number" aria-hidden="true">{offsets[index] + position + 1}</span>
                        <div>
                          <p className="incident-text">{step.text}</p>
                          {step.why && <p className="small muted">{step.why}</p>}
                          {step.refs.length > 0 && (
                            <p className="incident-refs">
                              {step.refs.map((ref) => (
                                <a key={ref.url} href={ref.url} target="_blank" rel="noopener noreferrer">
                                  {ref.label}<span className="incident-host">{hostOf(ref.url)}</span>
                                </a>
                              ))}
                            </p>
                          )}
                        </div>
                      </li>
                    ))}
                  </ol>
                </section>
              ))}
              <p className="small muted incident-footnote">
                <Icon name="lock" size={16} />
                CekDulu tidak mengirim laporan atas nama Anda. Cari nomor resmi sendiri; jangan memakai kontak dari pesan yang mencurigakan.
              </p>
            </>
          ) : selected.length > 0 && !error ? (
            <p className="small muted" role="status">Menyusun langkah untuk pilihan Anda…</p>
          ) : (
            <div className="incident-empty">
              <p>Pilih satu atau lebih kejadian. Langkahnya muncul di sini, diurutkan dari yang paling mendesak.</p>
              <p className="small muted">Jangan menghubungi “petugas” dari nomor atau tautan di pesan. Gunakan kontak di kartu ATM, aplikasi resmi, atau situs resmi.</p>
            </div>
          )}
          <span className="visually-hidden" role="status">
            {plan && urgency ? `${urgency.label}. ${total} langkah disusun.` : ''}
          </span>
        </section>
      </div>
    </div>
  )
}
