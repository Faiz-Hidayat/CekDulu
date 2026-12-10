import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { exampleDraft, isEmailFilename, isImageFilename, matchExample, validateDraft, validationExamples } from './analysis/input'
import type { Draft } from './analysis/input'
import type { AnalysisService, AnalysisStatus, CaseReport, DemoExample, LiveStage, Specialist } from './analysis/model'
import { loadChoice, saveChoice, STORAGE_KEY } from './analysis/consent'
import type { ExternalChoice } from './analysis/consent'
import { DemoBadge } from './components/ui'
import { Analyzer, checksForReview, defaultReview, Progress } from './screens/Analyze'
import type { ReviewState } from './screens/Analyze'
import { Home } from './screens/Home'
import { History } from './screens/History'
import { PasswordCheck } from './screens/Password'
import { Policy } from './screens/Policy'
import { Incident } from './screens/Incident'
import { Result } from './screens/Report'
import type { SavedCase } from './screens/Report'
import { historySnapshot } from './live/cases'

type ReturnView =
  | { name: 'analyzer'; review: ReviewState; previous?: SavedCase }
  | { name: 'result'; record: SavedCase; preview?: File }

type View =
  | { name: 'home' }
  | ReturnView
  | { name: 'progress'; report?: CaseReport; stage?: string; checked?: Record<string, AnalysisStatus | null>; back: ReturnView }
  | { name: 'history' }
  | { name: 'password' }
  | { name: 'policy'; back?: ReturnView | { name: 'home' } | { name: 'password' } }
  | { name: 'incident' }

type Run = (update: (snapshot: CaseReport) => void, signal: AbortSignal, stage: (stage: LiveStage) => void) => Promise<CaseReport>
type Feedback = { message: string; recovery?: 'examples' }

export function App({ service }: { service: AnalysisService }) {
  const [view, setView] = useState<View>({ name: 'home' })
  const [draft, setDraft] = useState<Draft>({ text: '' })
  const [activeTool, setActiveTool] = useState<Specialist>()
  const [cases, setCases] = useState<SavedCase[]>([])
  const [appendTo, setAppendTo] = useState<SavedCase>()
  const [error, setError] = useState<Feedback>()
  const [busy, setBusy] = useState(false)
  const [announcement, setAnnouncement] = useState('')
  const [choice, setChoice] = useState<ExternalChoice | undefined>(loadChoice)
  const externalAllowed = choice === 'granted'
  const mainRef = useRef<HTMLElement>(null)
  const lastView = useRef<View['name']>('home')
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const currentJob = useRef<AbortController | null>(null)
  const preparing = useRef<AbortController | null>(null)
  const liveInput = useRef<string | undefined>(undefined)
  const preparation = useRef(0)
  const examples = [...service.examples, ...validationExamples]

  useEffect(() => {
    if (lastView.current === view.name) return
    lastView.current = view.name
    window.scrollTo(0, 0)
    mainRef.current?.querySelector('h1')?.focus({ preventScroll: true })
  }, [view.name])

  useEffect(() => {
    function synchronize(event: StorageEvent) {
      if (event.key !== STORAGE_KEY && event.key !== null) return
      const next = loadChoice()
      setChoice(next)
      if (next !== 'granted' && currentJob.current && !currentJob.current.signal.aborted) {
        currentJob.current.abort()
        setView((current) => current.name === 'progress' ? current.back : current)
        setAnnouncement('Izin cek eksternal berubah. Pemeriksaan dihentikan.')
      }
    }
    window.addEventListener('storage', synchronize)
    return () => window.removeEventListener('storage', synchronize)
  }, [])

  function releaseInput() {
    if (liveInput.current) service.release?.(liveInput.current)
    liveInput.current = undefined
  }

  function startPreparation() {
    preparing.current?.abort()
    const controller = new AbortController()
    preparing.current = controller
    return { ticket: ++preparation.current, signal: controller.signal }
  }

  function navigate(next: View) {
    currentJob.current?.abort()
    preparing.current?.abort()
    if (next.name !== 'analyzer' && !(next.name === 'policy' && next.back?.name === 'analyzer')) {
      releaseInput()
    }
    preparation.current++
    setBusy(false)
    setError(undefined)
    setView(next)
  }

  function choose(next: ExternalChoice) {
    saveChoice(next)
    setChoice(next)
    setAnnouncement(next === 'granted' ? 'Cek eksternal diaktifkan.' : 'Hanya cek lokal yang dijalankan.')
  }

  function openPolicy() {
    const back = view.name === 'progress' ? view.back : view.name === 'policy' || view.name === 'history' || view.name === 'incident' ? undefined : view
    navigate({ name: 'policy', back })
  }

  // OCR lokal: isi kolom teks dengan hasil baca gambar agar pengguna bisa memeriksa
  // dan mengoreksinya dulu (konfirmasi ekstraksi), lalu lanjut sebagai cek pesan.
  async function extractFromImage() {
    const file = draft.file?.payload
    if (!file || !service.extractText) return
    const validation = validateDraft(draft)
    if (validation) {
      setError({ message: validation })
      return
    }
    const { ticket, signal } = startPreparation()
    setBusy(true)
    setError(undefined)
    try {
      const result = await service.extractText(file, signal)
      if (ticket !== preparation.current) return
      if (result.status === 'completed' && result.text.trim()) {
        setDraft({ text: result.text, source: { kind: 'screenshot', name: file.name } })
        setAnnouncement(`${result.lines} baris teks dibaca dari gambar. Periksa sebelum lanjut.`)
        inputRef.current?.focus()
      } else {
        setError({ message: result.reason || 'Teks pada gambar belum dapat dibaca.' })
      }
    } catch (failure) {
      if (ticket === preparation.current) {
        setError({ message: failure instanceof Error ? failure.message : 'Teks pada gambar belum dapat dibaca.' })
      }
    } finally {
      if (ticket === preparation.current) setBusy(false)
    }
  }

  function newCase() {
    setAppendTo(undefined)
    setDraft({ text: '' })
    setActiveTool(undefined)
    navigate({ name: 'home' })
    if (view.name === 'home') inputRef.current?.focus()
  }

  function changeDraft(next: Draft) {
    preparing.current?.abort()
    releaseInput()
    preparation.current++
    setBusy(false)
    setError(undefined)
    setDraft(next)
  }

  async function submitDraft(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const isPreview = service.examples.some((example) => example.id === draft.exampleId && example.preview)
    const validation = isPreview ? undefined : validateDraft(draft)
    if (validation) {
      setError({ message: validation })
      if (!draft.file) inputRef.current?.focus()
      return
    }

    if (busy) return
    const { ticket, signal } = startPreparation()
    setBusy(true)
    setError(undefined)
    try {
      let example = await matchExample(draft, service.examples)
      if (ticket !== preparation.current) return
      // Pesan bebas yang bukan contoh demo: kirim ke backend Python kalau tersedia.
      if (appendTo && example) {
        setError({ message: 'Pilih bahan untuk pemeriksaan live. Contoh simulasi tersedia lewat Cek baru.' })
        return
      }
      if (!example && !draft.file && service.createLive) example = service.createLive(draft.text.trim(), draft.source)
      if (!example && draft.file?.payload && service.createLiveFile) {
        const image = isImageFilename(draft.file.payload.name)
        if (isEmailFilename(draft.file.payload.name)) {
          // Email .eml: header, isi, tautan, dan lampiran diperiksa bersama.
          example = service.createLiveFile(draft.file.payload, 'email')
        } else if (activeTool === 'message' || (!activeTool && image)) {
          if (!image) {
            setError({ message: 'Untuk cek gambar, pilih JPG, PNG, atau WebP.' })
            return
          }
          example = service.createLiveFile(draft.file.payload, 'image')
        } else if (activeTool === 'file' || !activeTool) {
          // Tanpa pintasan, file non-gambar (PDF, TXT, APK) diperiksa sebagai file.
          example = service.createLiveFile(draft.file.payload, 'file')
        } else if (activeTool === 'url') {
          example = service.createLiveFile(draft.file.payload, 'qr')
        }
      }
      if (!example) {
        setError({ message: 'Bahan ini belum punya hasil simulasi.', recovery: 'examples' })
        return
      }
      if (example.id.startsWith('live-')) liveInput.current = example.id
      const plan = await service.prepare(example.id, signal)
      if (ticket === preparation.current) navigate({ name: 'analyzer', review: defaultReview(plan), previous: appendTo })
    } catch (failure) {
      if (ticket === preparation.current) {
        releaseInput()
        setError({ message: failure instanceof Error ? failure.message : 'Bahan belum dapat disiapkan. Periksa masukan lalu coba lagi.' })
      }
    } finally {
      if (ticket === preparation.current) setBusy(false)
    }
  }

  async function execute(example: DemoExample, back: ReturnView, run: Run) {
    if (currentJob.current && !currentJob.current.signal.aborted) return
    currentJob.current?.abort()
    const job = new AbortController()
    const preview = back.name === 'result' ? back.preview :
      back.review.plan.externalConsent === 'per-check' ? draft.file?.payload : undefined
    currentJob.current = job
    setError(undefined)
    setView({ name: 'progress', back })
    try {
      const report = await run((snapshot) => {
        if (!job.signal.aborted) setView({ name: 'progress', report: snapshot, back })
      }, job.signal, ({ label, checkId, status }) => {
        if (!job.signal.aborted) setView((current) => current.name === 'progress' ? {
          ...current, stage: label,
          checked: checkId && status !== undefined ? { ...current.checked, [checkId]: status } : current.checked,
        } : current)
      })
      if (job.signal.aborted) return
      const record = { example, report }
      setCases((history) => [{ example, report: historySnapshot(report) }, ...history.filter(({ report: old }) => old.id !== report.id)])
      releaseInput()
      setDraft({ text: '' })
      setAppendTo(undefined)
      setView({ name: 'result', record, preview })
    } catch (failure) {
      if (!job.signal.aborted) {
        setView(back)
        setError({ message: failure instanceof Error ? failure.message : 'Pemeriksaan belum selesai. Coba lagi.' })
      }
    } finally {
      if (currentJob.current === job) currentJob.current = null
    }
  }
  async function addMaterial(record: SavedCase, exampleId: string) {
    const ticket = ++preparation.current
    try {
      const plan = await service.prepare(exampleId)
      if (preparation.current === ticket) navigate({ name: 'analyzer', review: defaultReview(plan), previous: record })
    } catch {
      if (preparation.current === ticket) setError({ message: 'Contoh bahan tambahan tidak tersedia.' })
    }
  }

  const addId = view.name === 'result' && !view.record.report.artifacts.some(({ kind }) => kind === 'qr')
    ? service.nextExample(view.record.example.id) : undefined
  const addExample = service.examples.find(({ id }) => id === addId)

  function startAdding(record: SavedCase) {
    if (record.report.mode === 'mock') {
      if (addId) void addMaterial(record, addId)
      return
    }
    setDraft({ text: '' })
    setActiveTool(undefined)
    setAppendTo(record)
    navigate({ name: 'home' })
    inputRef.current?.focus()
  }

  function stopAdding() {
    if (!appendTo) return
    setDraft({ text: '' })
    setAppendTo(undefined)
    navigate({ name: 'result', record: appendTo })
  }

  return (
    <>
      <a className="skip-link" href="#main-content">Lewati ke konten</a>
      <header className="app-header">
        <div className="header-inner">
          <button className="wordmark motion-in" type="button" aria-label="CekDulu, cek baru" onClick={newCase}>Cek<span>Dulu</span></button>
          <nav className="main-nav motion-in" aria-label="Navigasi utama">
            <button type="button" onClick={newCase} aria-current={!['history', 'password', 'policy', 'incident'].includes(view.name) ? 'page' : undefined}>Cek baru</button>
            <button type="button" onClick={() => navigate({ name: 'history' })} aria-current={view.name === 'history' ? 'page' : undefined}>Riwayat</button>
            <button type="button" onClick={() => navigate({ name: 'password' })} aria-label="Cek password" aria-current={view.name === 'password' ? 'page' : undefined}>
              <span className="main-nav-password-prefix">Cek </span>Password
            </button>
            <button type="button" onClick={() => navigate({ name: 'incident' })} aria-current={view.name === 'incident' ? 'page' : undefined}>Darurat</button>
            <button type="button" onClick={openPolicy} aria-current={view.name === 'policy' ? 'page' : undefined}>Privasi</button>
          </nav>
          {view.name === 'result' && (
            <DemoBadge live={view.record.report.mode === 'live'} />
          )}
        </div>
      </header>

      {view.name !== 'home' && view.name !== 'password' && <div className="workspace-backdrop" data-scene={view.name} key={`backdrop-${view.name}`} aria-hidden="true" />}
      <main id="main-content" className="screen-motion" data-view={view.name} key={view.name} ref={mainRef} tabIndex={-1}>
        {view.name === 'home' && <Home draft={draft} activeTool={activeTool} examples={examples} inputRef={inputRef}
          error={error?.message} recoverWithExample={error?.recovery === 'examples'} busy={busy}
          choice={choice} onChoose={choose} onOpenPolicy={openPolicy}
          onCancelAdding={appendTo ? stopAdding : undefined}
          onExtractText={service.extractText ? () => { void extractFromImage() } : undefined}
          onDraft={changeDraft} onExample={(id) => {
            const chosen = examples.find((example) => example.id === id)
            changeDraft(chosen ? exampleDraft(chosen) : { text: '' })
          }} onTool={(tool) => {
            setActiveTool(activeTool === tool ? undefined : tool)
            const selected = examples.find(({ id }) => id === draft.exampleId)
            if (selected && selected.specialist !== tool) changeDraft({ text: '' })
          }} onSubmit={submitDraft} />}

        {view.name === 'analyzer' && <Analyzer review={view.review} adding={Boolean(view.previous)} error={error?.message}
          externalAllowed={externalAllowed} onOpenPolicy={openPolicy}
          preview={view.review.plan.externalConsent === 'per-check' ? draft.file?.payload : undefined}
          onUpdate={(review) => setView({ ...view, review })}
          onBack={() => navigate(view.previous?.report.mode === 'mock' ? { name: 'result', record: view.previous } : { name: 'home' })}
          onRun={(allowExternal, approvedExternalChecks) => {
            const { plan, confirmed, optional, imageScope } = view.review
            void execute(view.previous?.example ?? plan.example, view, (update, signal, stage) => service.run({
              exampleId: plan.example.id, allowExternal, approvedExternalChecks, imageScope,
              optionalChecks: optional, confirmed, existing: view.previous?.report,
            }, update, signal, stage))
          }} />}

        {view.name === 'progress' && <Progress
          report={view.report}
          stage={view.stage}
          checked={view.checked}
          plannedChecks={view.back.name === 'analyzer' ? checksForReview(view.back.review) : undefined}
          onCancel={() => {
            const back = view.back
            const live = back.name === 'result' ? back.record.report.mode === 'live' : back.review.plan.example.id.startsWith('live-')
            setAnnouncement(live ? 'Pemeriksaan dibatalkan.' : 'Simulasi dibatalkan.')
            navigate(back.name === 'analyzer' && back.previous?.report.mode === 'mock' ? { name: 'result', record: back.previous } : back)
          }} />}

        {view.name === 'result' && <Result key={view.record.report.id} record={view.record} preview={view.preview} addExample={addExample} error={error?.message}
          externalAllowed={externalAllowed} onOpenPolicy={openPolicy}
          onNew={newCase} onAdd={() => startAdding(view.record)} onIncidentHelp={() => navigate({ name: 'incident' })}
          onRetry={() => { void execute(view.record.example, view, (update, signal, stage) => service.retry(view.record.example.id, view.record.report, update, signal, stage, externalAllowed)) }} />}

        {view.name === 'history' && <History cases={cases} onNew={newCase} onOpen={(record) => navigate({ name: 'result', record })}
          onDelete={(record) => {
            setCases((history) => history.filter(({ report }) => report.id !== record.report.id))
            setAnnouncement(record.report.mode === 'live' ? 'Entri pemeriksaan dihapus.' : 'Entri simulasi dihapus.')
            mainRef.current?.querySelector('h1')?.focus({ preventScroll: true })
          }} />}
      {view.name === 'password' && <PasswordCheck externalAllowed={externalAllowed} onOpenPolicy={openPolicy} />}
      {view.name === 'policy' && <Policy choice={choice} onChoose={choose} onBack={view.back ? () => { if (view.back) navigate(view.back) } : undefined} />}
      {view.name === 'incident' && <Incident service={service} />}
      </main>
      <span className="visually-hidden" role="status">{announcement}</span>
    </>
  )
}
