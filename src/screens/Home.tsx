import { Fragment, useRef, useState } from 'react'
import type { ExternalChoice } from '../analysis/consent'
import { TermsCheckbox } from './Policy'
import './ocr.css'
import type { FormEvent, RefObject } from 'react'
import { flushSync } from 'react-dom'
import scanBackdrop from '../assets/cekdulu-scan-backdrop.webp'
import { ACCEPTED_FILES, ACCEPTED_IMAGES, FILE_HINT, isImageFilename, validationExamples } from '../analysis/input'
import type { Draft } from '../analysis/input'
import type { DemoExample, Specialist } from '../analysis/model'
import { LayoutReveal } from '../components/LayoutReveal'
import { Button, Icon, InlineNotice } from '../components/ui'
import type { IconName } from '../components/ui'
import { Select, SelectContent, SelectGroup, SelectItem, SelectLabel, SelectSeparator, SelectTrigger, SelectValue } from '../components/primitives/Select'

const tools: { id: Specialist; label: string; icon: IconName; hint: string }[] = [
  { id: 'message', label: 'Pesan & tangkapan layar', icon: 'message', hint: 'Tempel pesan atau pilih gambar untuk cek keamanan dan keaslian.' },
  { id: 'url', label: 'Tautan & QR', icon: 'qr', hint: 'Tempel URL, domain, atau alamat IP, atau pilih gambar QR.' },
  { id: 'file', label: 'File & hash', icon: 'file', hint: 'Tempel SHA-256 atau pilih file contoh.' },
]

const clearExample = 'clear-example'
const validationIds = new Set(validationExamples.map(({ id }) => id))
const inputHints = [{ id: 'all', hint: 'Tempel pesan, tautan, domain, atau hash file di sini…' }, ...tools]

interface HomeProps {
  draft: Draft
  activeTool?: Specialist
  examples: readonly DemoExample[]
  inputRef: RefObject<HTMLTextAreaElement | null>
  error?: string
  recoverWithExample: boolean
  busy: boolean
  onDraft: (draft: Draft) => void
  onExample: (id: string) => void
  onTool: (tool: Specialist) => void
  onSubmit: (event: FormEvent<HTMLFormElement>) => void
  choice?: ExternalChoice
  onChoose: (choice: ExternalChoice) => void
  onOpenPolicy: () => void
  /** Baca teks dari gambar terlampir dengan OCR lokal (hanya untuk file nyata, bukan contoh). */
  onExtractText?: () => void
  onCancelAdding?: () => void
}

export function Home({ draft, activeTool, examples, inputRef, error, recoverWithExample, busy, onDraft, onExample, onTool, onSubmit, choice, onChoose, onOpenPolicy, onExtractText, onCancelAdding }: HomeProps) {
  const fileRef = useRef<HTMLInputElement>(null)
  const exampleRef = useRef<HTMLButtonElement>(null)
  const [exampleOpen, setExampleOpen] = useState(false)
  const [lastTool, setLastTool] = useState<Specialist>('message')
  const current = examples.find(({ id }) => id === draft.exampleId)
  const visibleExamples = activeTool ? examples.filter(({ specialist }) => specialist === activeTool) : examples
  const exampleGroups = [
    { title: 'Skenario demo', examples: visibleExamples.filter(({ id, preview }) => !preview && !validationIds.has(id)) },
    { title: 'Validasi input', examples: visibleExamples.filter(({ id }) => validationIds.has(id)) },
    { title: 'Pratinjau P1', examples: visibleExamples.filter(({ preview }) => preview) },
  ].filter((group) => group.examples.length > 0)
  const currentAsset = current?.input.kind === 'file' ? current.input.publicPath : undefined
  const inputContext = `${activeTool ?? 'all'}:${current?.id ?? ''}`
  const activeHint = activeTool ?? 'all'
  const placeholder = inputHints.find(({ id }) => id === activeHint)?.hint
  const imagePicker = activeTool === 'message'

  function selectFile(file: File) {
    onDraft({ text: '', file: { name: file.name, size: file.size, payload: file } })
  }

  function changeExampleOpen(open: boolean) {
    if (open) {
      setExampleOpen(true)
      return
    }
    // Dismiss the focus trap before restoring the trigger for the next Tab.
    flushSync(() => setExampleOpen(false))
    exampleRef.current?.focus({ preventScroll: true })
  }

  return (
    <>
      <header className="home-hero">
        <h1 tabIndex={-1}>
          {onCancelAdding ? 'Tambah bahan' : <>
            <span className="hero-line"><span className="motion-in">Sebelum klik,</span></span>{' '}
            <span className="hero-line"><em className="motion-in">cek dulu.</em></span>
          </>}
        </h1>
        <p className="motion-in">{onCancelAdding ? 'Periksa bahan tambahan dan gabungkan hasilnya dengan kasus ini.' : 'Periksa pesan, tautan, QR, atau file yang meragukan sebelum Anda bertindak.'}</p>
      </header>

      <div className="check-stage motion-in">
        <div className="home-art" aria-hidden="true">
          <img src={scanBackdrop} alt="" width={1440} height={960} decoding="async" />
        </div>
        <div className="stage-workspace">
          {!onCancelAdding && <section className="example-strip" aria-labelledby="demo-label">
            <div className="example-heading motion-in">
              <span className="tile-icon"><Icon name="flask" /></span>
              <div>
                <label id="demo-label" htmlFor="demo-example">Pilih contoh simulasi</label>
                <p id="demo-hint" className="small">Hasil demo tersedia untuk bahan contoh sintetis.</p>
              </div>
            </div>
            <div className="example-options motion-in">
              <Select open={exampleOpen} onOpenChange={changeExampleOpen} value={draft.exampleId ?? ''} onValueChange={(value) => onExample(value === clearExample ? '' : value)}>
                <SelectTrigger ref={exampleRef} id="demo-example" aria-labelledby="demo-label" aria-describedby="demo-hint">
                  <SelectValue placeholder={<span className="selected-scenario">Pilih skenario</span>}>
                    {current && <span className="selected-scenario" key={current.id}>{current.title}</span>}
                  </SelectValue>
                </SelectTrigger>
                <SelectContent aria-labelledby="demo-label" onCloseAutoFocus={(event) => {
                  if (document.activeElement !== document.body) event.preventDefault()
                }}>
                  {exampleGroups.map(({ title, examples }, index) => (
                    <Fragment key={title}>
                      {index > 0 && <SelectSeparator />}
                      <SelectGroup>
                        <SelectLabel>{title}</SelectLabel>
                        {examples.map((example) => (
                          <SelectItem key={example.id} value={example.id} data-fixture-id={example.id}>{example.title}</SelectItem>
                        ))}
                      </SelectGroup>
                    </Fragment>
                  ))}
                  {current && <><SelectSeparator /><SelectItem value={clearExample}>Kosongkan pilihan</SelectItem></>}
                </SelectContent>
              </Select>
              <LayoutReveal sizeKey={current?.id ?? ''}>
                {current && (
                  <div className="scenario-detail motion-in" key={current.id}>
                    <p className="example-detail small">{current.detail}</p>
                    {currentAsset && <a className="text-link download-link" href={currentAsset} download><Icon name="download" size={16} /> Unduh file contoh</a>}
                  </div>
                )}
              </LayoutReveal>
            </div>
          </section>}

          <form className="entry-panel" onSubmit={onSubmit} noValidate
            onDragOver={(event) => {
              if (event.dataTransfer.types.includes('Files')) event.preventDefault()
            }}
            onDrop={(event) => {
              const file = event.dataTransfer.files[0]
              if (!file) return
              event.preventDefault()
              selectFile(file)
            }}
            onPaste={(event) => {
              const image = Array.from(event.clipboardData.files).find(({ name }) => isImageFilename(name))
              if (!image) return
              event.preventDefault()
              selectFile(image)
            }}>
            <label className="field-label motion-in" htmlFor="check-input">Pesan, tautan, atau SHA-256</label>
            <div className="input-frame motion-in">
              <textarea
                ref={inputRef} id="check-input" className="text-input" rows={3} maxLength={4000}
                placeholder={placeholder}
                value={draft.text} onChange={(event) => onDraft({ text: event.target.value, source: event.target.value ? draft.source : undefined })}
                aria-invalid={error && !draft.file ? true : undefined}
                aria-describedby={error ? 'draft-error' : onCancelAdding ? undefined : 'demo-hint'}
              />
              <span className="input-prompts" aria-hidden="true">
                {inputHints.map(({ id, hint }) => <span key={id} data-active={id === activeHint}>{hint}</span>)}
              </span>
              <span key={inputContext} className="input-selection-cue" data-family={activeTool ?? current?.specialist} aria-hidden="true" />
            </div>

            <LayoutReveal sizeKey={JSON.stringify([imagePicker, draft.file?.name, draft.source?.name, error, recoverWithExample])}>
              <div className="file-line motion-in">
                <input ref={fileRef} type="file" accept={imagePicker ? ACCEPTED_IMAGES : ACCEPTED_FILES} aria-label="File pemeriksaan" id="check-file" hidden
                  onChange={(event) => {
                    const file = event.target.files?.[0]
                    if (file) selectFile(file)
                    event.target.value = ''
                  }} />
                <Button styleKind="secondary" icon="paperclip" onClick={() => fileRef.current?.click()}>
                  {imagePicker ? 'Pilih gambar' : 'Pilih file'}
                </Button>
                <span className="muted small">{imagePicker ? 'PNG, JPG, WebP · maks. 5 MB. Bisa diseret atau ditempel ke formulir.' : FILE_HINT}</span>
              </div>

              {draft.file && (
                <div className="file-selection motion-in" key={draft.file.name} aria-live="polite">
                  <Icon name="file" /><span><strong>{draft.file.name}</strong><span className="small muted">{current ? 'File contoh simulasi' : 'File dipilih di perangkat'}</span></span>
                  {onExtractText && !current && isImageFilename(draft.file.name) && (
                    <Button styleKind="quiet" icon="message" className="file-action" disabled={busy} onClick={onExtractText}>
                      {busy ? 'Membaca…' : 'Baca teks'}
                    </Button>
                  )}
                  <Button styleKind="quiet" icon="close" aria-label="Lepas file" onClick={() => onDraft({ text: '' })} />
                </div>
              )}
              {draft.source && !draft.file && (
                <InlineNotice>
                  Teks dibaca dari <strong>{draft.source.name}</strong> di server CekDulu, tanpa dikirim ke layanan lain.
                  Periksa dan perbaiki salah baca sebelum lanjut.
                </InlineNotice>
              )}
              {error && (recoverWithExample ? (
                <div className="example-recovery motion-in">
                  <InlineNotice id="draft-error" danger>{error}</InlineNotice>
                  <Button styleKind="quiet" icon="flask" onClick={() => exampleRef.current?.focus()}>Pilih contoh simulasi</Button>
                </div>
              ) : <InlineNotice id="draft-error" danger>{error}</InlineNotice>)}
            </LayoutReveal>

            <div className="terms-row motion-in">
              <TermsCheckbox id="terms-home" choice={choice} onChoose={onChoose} onOpenPolicy={onOpenPolicy} />
            </div>

            <div className="entry-actions motion-in">
              {onCancelAdding
                ? <Button styleKind="quiet" icon="back" onClick={onCancelAdding}>Kembali ke hasil</Button>
                : <span className="local-note"><Icon name="lock" size={17} /> Data simulasi tetap di perangkat.</span>}
              <Button type="submit" suffix="arrow" disabled={busy}>{busy ? 'Menyiapkan pemeriksaan…' : 'Tinjau pemeriksaan'}</Button>
            </div>
          </form>
        </div>
      </div>

      <nav className="tool-section" aria-labelledby="tool-heading">
        <h2 id="tool-heading" className="motion-in">Pintasan pemeriksaan</h2>
        <div className="tool-list">
          <span className="tool-selection" data-family={activeTool ?? lastTool} data-visible={activeTool !== undefined} aria-hidden="true" />
          {tools.map(({ id, label, icon }) => (
            <button type="button" key={id} className="tool-entry motion-in" data-family={id} aria-controls="check-input" aria-pressed={activeTool === id} onClick={() => {
              setLastTool(id)
              onTool(id)
            }}>
              <span className="tool-icon"><Icon name={icon} /></span>
              <span className="tool-label">{label}</span>
              <span className="tool-marker" aria-hidden="true"><Icon name="arrow" size={16} /><Icon name="check" size={16} /></span>
            </button>
          ))}
        </div>
      </nav>
    </>
  )
}
