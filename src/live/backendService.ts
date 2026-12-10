import { createUUID } from '../uuid'
import type { AnalysisPlan, AnalysisService, Artifact, CaseReport, CheckPlan, DemoExample, ExtractedText, IncidentPlan, IncidentScenario, LiveFileTool, LiveStage, TextSource } from '../analysis/model'
import { mockAnalysis } from '../mock/service'
import { imageArtifact, imageAuthenticityCheck, imageChecks, imageReputationCheck } from './imagePlan'
import { appendLiveReport, replaceLiveLookup, retryMaterial } from './cases'
import { loadChoice } from '../analysis/consent'

const BACKEND_URL = import.meta.env.VITE_BACKEND_URL ?? 'http://127.0.0.1:8000'
const STREAM = 'application/x-ndjson'
const LOCAL = 'Backend Python CekDulu (lokal)'
const REPUTATION = 'VirusTotal dan Kaspersky OpenTIP'
const fileEndpoints: Record<LiveFileTool, string> = {
  file: '/api/check-file', qr: '/api/check-qr', image: '/api/check-image', email: '/api/check-email',
}

type DraftFile = { file: File; tool: LiveFileTool; fingerprint?: string }
type DraftText = { text: string; source?: TextSource; prepared?: PreparedText }
type PreparedLink = { display: string; blocked: string }
type PreparedLinks = { links: PreparedLink[]; skipped: number }
type PreparedText =
  | { kind: 'hash'; display: string }
  | { kind: 'url'; display: string; target: string; blocked: string }
  | { kind: 'domain' | 'ip'; display: string; target: string; local: boolean }
  | ({ kind: 'message'; display: string } & PreparedLinks)
type PreparedQR = { kind: 'url' | 'text'; display: string; blocked: string; fingerprint: string }

const drafts = new Map<string, DraftFile | DraftText>()

function isLive(id: string) {
  return id.startsWith('live-')
}

function json(data: object): RequestInit {
  return { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }
}

function upload(file: File) {
  const body = new FormData()
  body.append('file', file)
  return body
}

async function responseFor(path: string, init: RequestInit = {}) {
  const deadline = AbortSignal.timeout(45_000)
  const signal = init.signal ? AbortSignal.any([deadline, init.signal]) : deadline
  let response: Response
  try {
    response = await fetch(BACKEND_URL + path, { ...init, signal })
  } catch (failure) {
    if (init.signal?.aborted) throw failure
    throw new Error(deadline.aborted
      ? 'Pemeriksaan memakan waktu terlalu lama. Coba lagi, atau lanjutkan dengan cek lokal.'
      : 'Backend CekDulu tidak dapat dihubungi. Pastikan backend berjalan lalu coba lagi.')
  }
  if (response.ok) return response
  const error = await response.json().catch(() => null) as { detail?: unknown } | null
  if (typeof error?.detail === 'string') throw new Error(error.detail)
  if (response.status === 422) throw new Error('Masukan tidak dapat diproses. Periksa format, panjang teks, atau jenis file.')
  if (response.status === 429) throw new Error('Batas pemeriksaan tercapai. Tunggu sebentar lalu coba lagi.')
  throw new Error('Pemeriksaan belum dapat diselesaikan. Coba lagi atau pilih cek lokal.')
}

function isCaseReport(value: unknown): value is CaseReport {
  if (!value || typeof value !== 'object') return false
  const report = value as Partial<CaseReport>
  return report.mode === 'live' && typeof report.id === 'string' && typeof report.createdAt === 'string'
    && Number.isFinite(Date.parse(report.createdAt)) && Array.isArray(report.artifacts) && Array.isArray(report.checks)
    && Array.isArray(report.evidence) && Array.isArray(report.actions)
    && typeof report.summary === 'string'
    && ['completed', 'partial', 'failed', 'unsupported', 'rate_limited'].includes(String(report.status))
    && (report.verdict === null || ['UNSAFE', 'SUSPICIOUS', 'INCONCLUSIVE', 'NOT_FLAGGED'].includes(String(report.verdict)))
}

async function streamReport(path: string, init: RequestInit, signal: AbortSignal, onStage?: (stage: LiveStage) => void): Promise<CaseReport> {
  const headers = new Headers(init.headers)
  headers.set('Accept', STREAM)
  const response = await responseFor(path, { ...init, headers, signal })
  const invalid = 'Laporan backend tidak lengkap. Jalankan versi backend CekDulu yang terbaru lalu coba lagi.'
  if (!response.headers.get('Content-Type')?.includes(STREAM)) {
    const report: unknown = await response.json().catch(() => null)
    if (!isCaseReport(report)) throw new Error(invalid)
    return report
  }
  if (!response.body) throw new Error(invalid)

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let pending = ''
  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      pending += value
      const lines = pending.split('\n')
      pending = lines.pop() ?? ''
      for (const line of lines) {
        if (!line.trim()) continue
        const event = JSON.parse(line) as Partial<LiveStage> & { type?: string; message?: string; report?: unknown }
        if (event.type === 'progress' && typeof event.label === 'string') {
          onStage?.({ label: event.label, checkId: event.checkId, status: event.status })
        }
        if (event.type === 'error' && typeof event.message === 'string') throw new Error(event.message)
        if (event.type === 'result' && isCaseReport(event.report)) return event.report
      }
    }
  } catch (error) {
    if (signal.aborted) throw error
    if (error instanceof SyntaxError) throw new Error(invalid)
    if (error instanceof TypeError || (error instanceof DOMException && error.name === 'AbortError')) {
      throw new Error('Koneksi pemeriksaan terputus. Masukan Anda masih tersedia untuk dicoba lagi.')
    }
    throw error
  } finally {
    await reader.cancel().catch(() => {})
    reader.releaseLock()
  }
  throw new Error(invalid)
}

function liveExample(id: string, title: string): DemoExample {
  return { id, title, detail: 'Pemeriksaan live CekDulu', specialist: 'message', input: { kind: 'text', value: '' } }
}

function artifact(kind: Artifact['kind'], id: string, label: string, displayValue: string): Artifact {
  return { id, kind, label, displayValue, extractionStatus: 'not_needed' }
}

function local(id: string, item: Artifact, label: string, method: CheckPlan['method'] = 'static'): CheckPlan {
  return { id, artifactId: item.id, label, source: LOCAL, method, required: true }
}

function external(id: string, item: Artifact, label: string, recipient: string, data: string, purpose: string): CheckPlan {
  return {
    id, artifactId: item.id, label, source: recipient, method: 'lookup', required: true,
    external: { data, recipient, purpose, visibility: 'Data dikirim ke layanan yang tercantum, sesuai Ketentuan & Privasi.' },
  }
}

function urlLookup(item: Artifact, id = 'check-url-reputation') {
  return external(id, item, 'Pemeriksaan reputasi URL', REPUTATION, 'Alamat URL', 'Memeriksa reputasi alamat yang dikonfirmasi.')
}

function hashLookup(item: Artifact) {
  return external('check-file-reputation', item, 'Pemeriksaan reputasi file', REPUTATION, 'Hash SHA-256', 'Mencari catatan untuk hash yang sama.')
}

function linkPlan(parent: Artifact, prepared: PreparedLinks) {
  const items = prepared.links.map(({ display }, index) => ({
    ...artifact('url', 'live-url-' + (index + 1), 'Tautan ' + (index + 1), display),
    parentId: parent.id,
  }))
  const checks = items.flatMap((item, index) => prepared.links[index].blocked
    ? [local('check-url-local-' + (index + 1), item, 'Ciri URL lokal')]
    : [urlLookup(item, 'check-url-reputation-' + (index + 1))])
  const blocked = prepared.links.filter((link) => link.blocked).length
  const notice = [
    blocked ? blocked + ' tautan akan diperiksa secara lokal karena memuat alamat atau bagian yang bersifat privat.' : '',
    prepared.skipped ? prepared.skipped + ' tautan lain melampaui batas pemeriksaan.' : '',
  ].filter(Boolean).join(' ')
  return { items, checks, notice }
}

async function prepareFile(id: string, draft: DraftFile, signal?: AbortSignal): Promise<AnalysisPlan> {
  const { tool, file } = draft
  const filename = file.name
  if (tool === 'image') {
    return { example: liveExample(id, 'Gambar yang diperiksa'), artifacts: [imageArtifact(filename)], checks: imageChecks, externalConsent: 'per-check', imageScope: 'authenticity' }
  }
  if (tool === 'qr') {
    const response = await responseFor('/api/prepare-qr', { method: 'POST', body: upload(file), signal })
    const prepared = await response.json() as PreparedQR
    draft.fingerprint = prepared.fingerprint
    const item = artifact('qr', 'live-qr', 'Kode QR', filename)
    const url = artifact('url', 'live-url', 'Tujuan kode QR', prepared.display)
    return {
      example: liveExample(id, 'Kode QR yang diperiksa'), artifacts: [item],
      checks: [
        local('check-qr-decode', item, 'Membaca kode QR', 'extraction'),
        ...(prepared.kind === 'url' ? [local('check-url-local', url, 'Ciri URL lokal')] : []),
        ...(prepared.kind === 'url' && !prepared.blocked ? [urlLookup(url)] : []),
      ],
      confirmation: { label: prepared.kind === 'url' ? 'Konfirmasi tautan dari QR' : 'Konfirmasi isi QR', preview: prepared.display },
      notice: prepared.blocked,
    }
  }
  if (tool === 'email') {
    const response = await responseFor('/api/prepare-email', { method: 'POST', body: upload(file), signal })
    const item = artifact('file', 'live-email', 'Email (.eml)', filename)
    const links = linkPlan(item, await response.json() as PreparedLinks)
    return {
      example: liveExample(id, 'Email yang diperiksa'), artifacts: [item, ...links.items],
      checks: [local('check-email-headers', item, 'Baca header email'), local('check-message-context', item, 'Tinjau isi email', 'context'), ...links.checks],
      notice: links.notice,
    }
  }

  const item = artifact('file', 'live-file', 'File yang diperiksa', filename)
  const apk = /\.apk$/i.test(filename) ? [local('check-apk-manifest', item, 'Baca izin dari manifest Android')] : []
  return {
    example: liveExample(id, item.label), artifacts: [item],
    checks: [local('check-file-hash', item, 'Hitung SHA-256'), local('check-file-type', item, 'Deteksi tipe file'), ...apk, hashLookup(item)],
  }
}

async function prepareLiveText(id: string, draft: DraftText, signal?: AbortSignal): Promise<AnalysisPlan> {
  const response = await responseFor('/api/prepare-text', { ...json({ text: draft.text, source: draft.source?.kind }), signal })
  const prepared = await response.json() as PreparedText
  draft.prepared = prepared
  if (prepared.kind === 'hash') {
    const item = artifact('hash', 'live-file', 'Hash SHA-256 yang diperiksa', prepared.display)
    return { example: liveExample(id, item.label), artifacts: [item], checks: [local('check-file-hash', item, 'Validasi format SHA-256'), hashLookup(item)] }
  }
  if (prepared.kind === 'url') {
    const item = artifact('url', 'live-url', 'URL yang diperiksa', prepared.display)
    return {
      example: liveExample(id, item.label), artifacts: [item],
      checks: [local('check-url-local', item, 'Ciri URL lokal'), ...(!prepared.blocked ? [urlLookup(item)] : [])],
      notice: prepared.blocked,
    }
  }
  if (prepared.kind === 'domain' || prepared.kind === 'ip') {
    const item = artifact('url', 'live-host', prepared.kind === 'domain' ? 'Domain yang diperiksa' : 'Alamat IP yang diperiksa', prepared.display)
    const context = prepared.kind === 'domain'
      ? [
          external('check-host-dns', item, 'Pemeriksaan DNS', 'Cloudflare DNS', 'Nama domain', 'Mencari alamat IP domain.'),
          external('check-host-rdap', item, 'Data pendaftaran', 'rdap.org', 'Nama domain', 'Melihat waktu pendaftaran.'),
        ]
      : [
          external('check-host-rdap', item, 'Data blok IP', 'rdap.org', 'Alamat IP', 'Membaca jaringan dan negara blok IP.'),
          external('check-host-abuseipdb', item, 'Reputasi IP', 'AbuseIPDB', 'Alamat IP', 'Mencari laporan penyalahgunaan.'),
        ]
    return {
      example: liveExample(id, item.label), artifacts: [item],
      checks: prepared.local ? [local('check-host-rdap', item, 'Identifikasi alamat lokal atau privat')] : context,
      notice: prepared.local ? 'Alamat ini tetap diperiksa secara lokal.' : 'Metadata domain atau IP hanya memberi konteks.',
    }
  }
  if (prepared.kind !== 'message') throw new Error('Jenis masukan belum didukung oleh backend.')
  const screenshot = draft.source && artifact('screenshot', 'live-screenshot', 'Tangkapan layar', draft.source.name)
  const item = artifact('message', 'live-message', screenshot ? 'Teks dari tangkapan layar' : 'Pesan yang ditempel', prepared.display)
  if (screenshot) {
    item.parentId = screenshot.id
    item.extractionStatus = 'confirmed'
  }
  const links = linkPlan(item, prepared)
  return {
    example: liveExample(id, screenshot ? 'Tangkapan layar yang diperiksa' : item.label),
    artifacts: [...(screenshot ? [screenshot] : []), item, ...links.items],
    checks: [
      ...(screenshot ? [local('check-screenshot-ocr', screenshot, 'Baca teks tangkapan layar', 'extraction')] : []),
      local('check-message-context', item, 'Tinjau konteks pesan', 'context'), ...links.checks,
    ],
    notice: links.notice,
  }
}

async function summarizeCase(report: CaseReport, signal: AbortSignal): Promise<CaseReport> {
  const response = await responseFor('/api/case-summary', {
    ...json({
      verdicts: report.artifacts.map(({ verdict }) => verdict ?? null),
      checks: report.checks.map(({ status, required, coverage }) => ({ status, required, coverage })),
    }), signal,
  })
  const status = await response.json() as Pick<CaseReport, 'verdict' | 'summary' | 'status'>
  return { ...report, ...status }
}

export const backendAnalysis: AnalysisService = {
  examples: mockAnalysis.examples,

  createLive(text, source) {
    const id = 'live-' + createUUID()
    drafts.set(id, { text, source })
    return liveExample(id, 'Masukan untuk diperiksa')
  },

  createLiveFile(file, tool = 'file') {
    const id = 'live-' + createUUID()
    drafts.set(id, { file, tool })
    return liveExample(id, 'File untuk diperiksa')
  },

  release(id) { drafts.delete(id) },

  async extractText(file, signal) {
    return await (await responseFor('/api/extract-text', { method: 'POST', body: upload(file), signal })).json() as ExtractedText
  },

  async incidentScenarios(signal) {
    return (await (await responseFor('/api/incident', { signal })).json() as { scenarios: IncidentScenario[] }).scenarios
  },

  async incidentPlan(selected, signal) {
    return await (await responseFor('/api/incident', { ...json({ selected }), signal })).json() as IncidentPlan
  },

  async prepare(id, signal) {
    if (!isLive(id)) return mockAnalysis.prepare(id)
    const draft = drafts.get(id)
    if (!draft) throw new Error('Masukan sudah dilepas. Pilih bahan lagi untuk meninjau pemeriksaan.')
    return 'file' in draft ? prepareFile(id, draft, signal) : prepareLiveText(id, draft, signal)
  },

  async run(request, onUpdate, signal, onStage) {
    if (!isLive(request.exampleId)) return mockAnalysis.run(request, onUpdate, signal)
    const draft = drafts.get(request.exampleId)
    if (!draft) throw new Error('Masukan sudah dilepas. Kembali ke input dan pilih bahan lagi.')
    const consent = request.allowExternal && (loadChoice() ?? 'granted') === 'granted'

    let report: CaseReport
    if ('file' in draft) {
      const { file, tool, fingerprint } = draft
      const body = upload(file)
      if (tool === 'image') {
        const approved = new Set(request.approvedExternalChecks ?? [])
        body.append('case_report', 'true')
        body.append('scope', request.imageScope ?? 'combined')
        body.append('consent', String(consent && approved.has(imageAuthenticityCheck.id)))
        body.append('hash_consent', String(consent && approved.has(imageReputationCheck.id)))
      } else {
        body.append('consent', String(consent))
        if (tool === 'qr') {
          if (!request.confirmed || !fingerprint) throw new Error('Konfirmasi hasil baca kode QR terlebih dahulu.')
          body.append('confirmed_fingerprint', fingerprint)
        }
      }
      report = await streamReport(fileEndpoints[tool], { method: 'POST', body }, signal, onStage)
    } else {
      const { text, source, prepared } = draft
      if (!prepared) throw new Error('Tinjau jenis masukan terlebih dahulu.')
      const jsonRequest = prepared.kind === 'hash'
        ? { path: '/api/check-hash', body: { sha256: prepared.display, consent } }
        : prepared.kind === 'url'
          ? { path: '/api/check-url', body: { url: prepared.target, consent } }
          : prepared.kind === 'domain' || prepared.kind === 'ip'
            ? { path: '/api/check-host', body: { target: prepared.target, consent } }
            : { path: '/api/check-message', body: { text, consent, source: source?.kind, source_name: source?.name } }
      report = await streamReport(jsonRequest.path, json(jsonRequest.body), signal, onStage)
    }
    if (request.existing) {
      const combined = appendLiveReport(request.existing, report)
      return summarizeCase(combined, signal)
    }
    return report
  },

  async retry(exampleId, report, onUpdate, signal, onStage, allowExternal) {
    if (!isLive(exampleId)) return mockAnalysis.retry(exampleId, report, onUpdate, signal)
    if (!allowExternal || loadChoice() === 'local') throw new Error('Aktifkan kembali cek eksternal di Ketentuan & Privasi sebelum mencoba lagi.')
    const target = retryMaterial(report, Date.now())
    if (!target) throw new Error('Belum ada pemeriksaan reputasi yang bisa diulang. Tunggu jeda kuota atau pilih bahan lagi.')
    const update = await streamReport(target.path, json({ ...target.data, consent: true }), signal, onStage)
    return summarizeCase(replaceLiveLookup(report, target.artifact, update), signal)
  },

  nextExample(id) {
    return isLive(id) ? undefined : mockAnalysis.nextExample(id)
  },
}
