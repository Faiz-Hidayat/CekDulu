import { createUUID } from '../uuid'
import type { AnalysisPlan, AnalysisService, CaseReport, DemoExample, ExtractedText, IncidentPlan, IncidentScenario, LiveFileTool, TextSource } from '../analysis/model'
import { mockAnalysis } from '../mock/service'
import { imageArtifact, imageAuthenticityCheck, imageChecks, imageReputationCheck } from './imagePlan'

// Alamat backend Python (FastAPI). Bisa diganti lewat file .env: VITE_BACKEND_URL=...
const BACKEND_URL = import.meta.env.VITE_BACKEND_URL ?? 'http://127.0.0.1:8000'
const LIVE_PREFIX = 'live-'

// Teks pesan yang sedang diperiksa, disimpan per id kasus live.
const liveTexts = new Map<string, string>()
// Asal teks (mis. OCR tangkapan layar), agar laporan menunjukkan Tangkapan layar → Teks.
const liveSources = new Map<string, TextSource>()
const liveFiles = new Map<string, File>()
const liveFileTools = new Map<string, LiveFileTool>()
const fileEndpoints: Record<LiveFileTool, string> = {
  file: '/api/check-file',
  qr: '/api/check-qr',
  image: '/api/check-image',
  email: '/api/check-email',
}

// Panduan Darurat dihitung backend (pohon keputusan lokal), jadi tetap bisa dipakai tanpa kunci API.
async function fetchIncident(init: RequestInit = {}): Promise<Response> {
  let response: Response
  try {
    response = await fetch(`${BACKEND_URL}/api/incident`, init)
  } catch (failure) {
    if (init.signal?.aborted) throw failure
    throw new Error('Panduan belum dapat dimuat karena backend CekDulu tidak dapat dihubungi.')
  }
  if (!response.ok) throw new Error('Panduan belum dapat dimuat. Coba lagi.')
  return response
}

function isLive(id: string) {
  return id.startsWith(LIVE_PREFIX)
}

// Sama dengan LINK_PATTERN di backend/cekdulu/analyzers/message.py.
const LINK_PATTERN = /(https?:\/\/\S+|\b[\w-]+(\.|\[\.\])(com|id|co\.id|net|org|example|xyz|info|ly)(\/\S*)?)/gi
const MAX_LINKS = 5

function findLinks(text: string): string[] {
  const links: string[] = []
  for (const match of text.matchAll(LINK_PATTERN)) {
    const link = match[0].replace(/[.,!?)]+$/, '')
    if (!links.includes(link)) links.push(link)
  }
  return links
}

const SHA256_PATTERN = /^[0-9a-f]{64}$/i

function isSha256(text: string): boolean {
  return SHA256_PATTERN.test(text.trim())
}

// Sama dengan DOMAIN_PATTERN di backend/cekdulu/analyzers/host.py.
const DOMAIN_PATTERN = /^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/i
const IPV4_PATTERN = /^(25[0-5]|2[0-4]\d|1?\d?\d)(\.(25[0-5]|2[0-4]\d|1?\d?\d)){3}$/

type HostTarget = { kind: 'domain' | 'ip'; value: string; local: boolean }

// IPv4 yang tidak diperiksa ke layanan luar (privat, lokal, dokumentasi).
function isLocalIPv4(ip: string): boolean {
  const [a, b, c] = ip.split('.').map(Number)
  return a === 10 || a === 127 || a === 0 ||
    (a === 172 && b >= 16 && b <= 31) || (a === 192 && b === 168) ||
    (a === 169 && b === 254) || (a === 100 && b >= 64 && b <= 127) ||
    (a === 192 && b === 0 && c === 2) || (a === 198 && b === 51 && c === 100) ||
    (a === 203 && b === 0 && c === 113)
}

function isIPv6(text: string): boolean {
  if (!text.includes(':') || !/^[0-9a-f:.]+$/i.test(text)) return false
  try {
    new URL(`http://[${text}]/`)
    return true
  } catch {
    return false
  }
}

/** Domain atau alamat IP saja (tanpa skema, path, atau spasi). Selain itu null. */
function parseHost(text: string): HostTarget | null {
  const value = text.trim().replace(/\.$/, '').toLowerCase()
  if (IPV4_PATTERN.test(value)) return { kind: 'ip', value, local: isLocalIPv4(value) }
  if (isIPv6(value)) return { kind: 'ip', value, local: value === '::1' || /^f[cd]|^fe80/.test(value) }
  if (DOMAIN_PATTERN.test(value)) return { kind: 'domain', value, local: false }
  return null
}

function isUrl(text: string): boolean {
  try {
    const url = new URL(text.trim())

    return url.protocol === 'http:' ||
           url.protocol === 'https:'
  } catch {
    return false
  }
}

function liveExample(id: string, text: string, source?: TextSource): DemoExample {
  return {
    id,
    title: source
      ? 'Tangkapan layar yang diperiksa'
      : isSha256(text)
      ? 'Hash SHA-256 yang diperiksa'
      : isUrl(text)
        ? 'URL yang diperiksa'
        : parseHost(text)?.kind === 'domain'
          ? 'Domain yang diperiksa'
          : parseHost(text)
            ? 'Alamat IP yang diperiksa'
            : 'Pesan yang ditempel',
    detail: 'LIVE · Dianalisis oleh backend Python lokal.',
    specialist: 'message',
    input: { kind: 'text', value: text },
  }
}
function liveFileExample(
  id: string,
  file: File,
  tool: LiveFileTool = 'file'
): DemoExample {
  return {
    id,
    title: tool === 'qr'
      ? 'QR Code yang diperiksa'
      : tool === 'image' ? 'Gambar yang diperiksa' : tool === 'email' ? 'Email yang diperiksa' : 'File yang diperiksa',
    detail: tool === 'image' ? 'LIVE · Pemeriksaan keamanan file dan keaslian media.' : 'LIVE · Dianalisis oleh backend Python lokal.',
    specialist: tool === 'image' || tool === 'email' ? 'message' : 'file',
    input: {
      kind: 'file',
      name: file.name,
      mime: file.type,
      size: file.size,
    },
  }
}
/**
 * Service gabungan:
 * - Contoh demo bawaan tetap memakai fixture simulasi (mockAnalysis).
 * - Pesan bebas yang diketik pengguna dikirim ke backend Python.
 */
export const backendAnalysis: AnalysisService = {
  examples: mockAnalysis.examples,

  createLive(text, source) {
    const id = `${LIVE_PREFIX}${createUUID()}`
    liveTexts.set(id, text)
    if (source) liveSources.set(id, source)
    return liveExample(id, text, source)
  },

  async extractText(file, signal) {
    const formData = new FormData()
    formData.append('file', file)
    let response: Response
    try {
      response = await fetch(`${BACKEND_URL}/api/extract-text`, { method: 'POST', body: formData, signal })
    } catch (failure) {
      if (signal?.aborted) throw failure
      throw new Error('Layanan pembaca teks tidak dapat dihubungi. Pastikan backend berjalan.')
    }
    if (!response.ok) {
      const body = await response.json().catch(() => null) as { detail?: unknown } | null
      throw new Error(typeof body?.detail === 'string' ? body.detail : 'Teks pada gambar belum dapat dibaca.')
    }
    return await response.json() as ExtractedText
  },

  async incidentScenarios(signal) {
    const response = await fetchIncident({ signal })
    return (await response.json() as { scenarios: IncidentScenario[] }).scenarios
  },

  async incidentPlan(selected, signal) {
    const response = await fetchIncident({
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ selected }),
      signal,
    })
    return await response.json() as IncidentPlan
  },

  createLiveFile(file, tool = 'file') {
    const id = `${LIVE_PREFIX}${createUUID()}`
    liveFiles.set(id, file)
    liveFileTools.set(id, tool)
    return liveFileExample(id, file, tool)
  },

  async prepare(exampleId) {
    if (!isLive(exampleId)) return mockAnalysis.prepare(exampleId)
    const text = liveTexts.get(exampleId) ?? ''

    const file = liveFiles.get(exampleId)

    const tool = liveFileTools.get(exampleId) ?? 'file'

    if (file && tool === 'image') {
      return {
        example: liveFileExample(exampleId, file, tool),
        artifacts: [imageArtifact(file.name)],
        checks: imageChecks,
        externalConsent: 'per-check',
        imageScope: 'authenticity',
      }
    }

    if (file && tool === 'qr') {
      const artifact = {
        id: 'live-qr',
        kind: 'qr' as const,
        label: 'QR Code yang diperiksa',
        displayValue: file.name,
        extractionStatus: 'not_needed' as const,
      }

      return {
        example: liveFileExample(exampleId, file, tool),
        artifacts: [artifact],
        checks: [
          {
            id: 'check-qr-decode',
            artifactId: artifact.id,
            label: 'Pembacaan QR Code',
            source: 'Backend Python CekDulu (lokal)',
            method: 'static',
            required: true,
          },
          {
            id: 'check-url-reputation',
            artifactId: artifact.id,
            label: 'Reputasi URL dari QR (jika isinya URL)',
            source: 'VirusTotal',
            method: 'lookup',
            required: true,
            external: {
              data: 'Hanya URL hasil pembacaan QR, bukan gambarnya',
              recipient: 'VirusTotal dan Kaspersky OpenTIP',
              purpose: 'Memeriksa reputasi dan indikasi URL berbahaya',
              visibility: 'URL dikirim ke layanan pihak ketiga melalui API',
            },
          },
        ],
      }
    }

    if (file && tool === 'email') {
      const email = {
        id: 'live-email', kind: 'file' as const, label: 'Email (.eml)',
        displayValue: file.name, extractionStatus: 'not_needed' as const,
      }
      return {
        example: liveFileExample(exampleId, file, tool),
        artifacts: [email],
        checks: [
          {
            id: 'check-email-headers', artifactId: email.id, label: 'Header pengirim',
            source: 'Pembaca email CekDulu (lokal)', method: 'static', required: true,
          },
          {
            id: 'check-message-context', artifactId: email.id, label: 'Tinjau isi email',
            source: 'Backend Python CekDulu (lokal)', method: 'context', required: true,
          },
          {
            id: 'check-url-reputation-1', artifactId: email.id, label: 'Reputasi tautan di email',
            source: 'VirusTotal', method: 'lookup', required: true,
            external: {
              data: 'Hanya tautan di email, bukan isi atau lampiran',
              recipient: 'VirusTotal dan Kaspersky OpenTIP',
              purpose: 'Memeriksa reputasi tautan di email',
              visibility: 'Tautan dikirim ke layanan pihak ketiga. Tautan bertoken tidak dikirim.',
            },
          },
        ],
      }
    }

    if (file) {
      const artifact = {
        id: 'live-file',
        kind: 'file' as const,
        label: 'File yang diperiksa',
        displayValue: file.name,
        extractionStatus: 'not_needed' as const,
      }

      return {
        example: liveFileExample(exampleId, file),
        artifacts: [artifact],
        checks: [
          {
            id: 'check-file-hash',
            artifactId: artifact.id,
            label: 'Perhitungan SHA-256',
            source: 'Backend Python CekDulu (lokal)',
            method: 'static',
            required: true,
          },
          {
            id: 'check-file-type',
            artifactId: artifact.id,
            label: 'Deteksi tipe file',
            source: 'Backend Python CekDulu (lokal)',
            method: 'static',
            required: true,
          },
          ...(file.name.toLowerCase().endsWith('.apk') ? [{
            id: 'check-apk-manifest',
            artifactId: artifact.id,
            label: 'Izin aplikasi Android (manifest)',
            source: 'Pembaca manifest CekDulu (lokal)',
            method: 'static' as const,
            required: true,
          }] : []),
          {
            id: 'check-file-reputation',
            artifactId: artifact.id,
            label: 'Pemeriksaan reputasi file',
            source: 'VirusTotal',
            method: 'lookup',
            required: true,
            external: {
              data: 'Hash SHA-256 file',
              recipient: 'VirusTotal dan Kaspersky OpenTIP',
              purpose: 'Memeriksa reputasi file',
              visibility: 'Hanya hash yang dikirim, bukan isi file',
            },
          },
        ],
      }
    }

    const fromScreenshot = liveSources.has(exampleId)
    if (!fromScreenshot && isSha256(text)) {
      const hash = {
        id: 'live-file',
        kind: 'hash' as const,
        label: 'Hash SHA-256 yang diperiksa',
        displayValue: text.trim().toLowerCase(),
        extractionStatus: 'not_needed' as const,
      }

      return {
        example: liveExample(exampleId, text),
        artifacts: [hash],
        checks: [
          {
            id: 'check-file-hash',
            artifactId: hash.id,
            label: 'Validasi format SHA-256',
            source: 'Backend Python CekDulu (lokal)',
            method: 'static',
            required: true,
          },
          {
            id: 'check-file-reputation',
            artifactId: hash.id,
            label: 'Pemeriksaan reputasi file',
            source: 'VirusTotal',
            method: 'lookup',
            required: true,
            external: {
              data: 'Hash SHA-256 yang ditempel',
              recipient: 'VirusTotal dan Kaspersky OpenTIP',
              purpose: 'Memeriksa reputasi file dengan hash ini',
              visibility: 'Hanya hash yang dikirim. Hash bisa menunjukkan file apa yang sedang Anda periksa.',
            },
          },
        ],
      }
    }

    const host = fromScreenshot ? null : parseHost(text)
    if (host) {
      const artifact = {
        id: 'live-host',
        kind: 'url' as const,
        label: host.kind === 'domain' ? 'Domain yang diperiksa' : 'Alamat IP yang diperiksa',
        displayValue: host.value,
        extractionStatus: 'not_needed' as const,
      }
      const visibility = 'Hanya nama domain/alamat IP yang dikirim ke layanan publik pihak ketiga. Situsnya tidak dibuka.'
      const checks: AnalysisPlan['checks'] = host.kind === 'domain'
        ? [
            {
              id: 'check-host-dns', artifactId: artifact.id, label: 'Pemeriksaan DNS',
              source: 'Cloudflare DNS (DoH)', method: 'lookup', required: true,
              external: { data: 'Nama domain', recipient: 'Cloudflare DNS', purpose: 'Mencari alamat IP yang dipakai domain', visibility },
            },
            {
              id: 'check-host-rdap', artifactId: artifact.id, label: 'Data pendaftaran (RDAP)',
              source: 'RDAP (rdap.org)', method: 'lookup', required: true,
              external: { data: 'Nama domain', recipient: 'rdap.org', purpose: 'Melihat kapan domain didaftarkan', visibility },
            },
          ]
        : host.local
          ? [{
              id: 'check-host-rdap', artifactId: artifact.id, label: 'Data blok IP (RDAP)',
              source: 'Backend Python CekDulu (lokal)', method: 'static', required: true,
            }]
          : [
              {
                id: 'check-host-rdap', artifactId: artifact.id, label: 'Data blok IP (RDAP)',
                source: 'RDAP (rdap.org)', method: 'lookup', required: true,
                external: { data: 'Alamat IP', recipient: 'rdap.org', purpose: 'Melihat nama jaringan dan negara blok IP', visibility },
              },
              {
                id: 'check-host-abuseipdb', artifactId: artifact.id, label: 'Reputasi IP (AbuseIPDB)',
                source: 'AbuseIPDB', method: 'lookup', required: true,
                external: { data: 'Alamat IP', recipient: 'AbuseIPDB', purpose: 'Melihat laporan penyalahgunaan IP', visibility },
              },
            ]

      return { example: liveExample(exampleId, text), artifacts: [artifact], checks }
    }

    if (!fromScreenshot && isUrl(text)) {
      const url = {
        id: 'live-url',
        kind: 'url' as const,
        label: 'URL yang diperiksa',
        displayValue: text.trim(),
        extractionStatus: 'not_needed' as const,
      }

      return {
        example: liveExample(exampleId, text),
        artifacts: [url],
        checks: [
          {
            id: 'check-url-local',
            artifactId: url.id,
            label: 'Pemeriksaan karakteristik URL',
            source: 'Backend Python CekDulu (lokal)',
            method: 'static',
            required: true,
          },

          {
            id: 'check-url-reputation',
            artifactId: url.id,
            label: 'Pemeriksaan reputasi URL',
            source: 'VirusTotal',
            method: 'lookup',
            required: true,
            external: {
              data: 'URL yang dimasukkan pengguna',
              recipient: 'VirusTotal dan Kaspersky OpenTIP',
              purpose: 'Memeriksa reputasi dan indikasi URL berbahaya',
              visibility: 'URL dikirim ke layanan pihak ketiga melalui API',
            },
          },

        ],
      }
    }

    const source = liveSources.get(exampleId)
    const screenshot = source && {
      id: 'live-screenshot', kind: 'screenshot' as const, label: 'Tangkapan layar',
      displayValue: source.name, extractionStatus: 'confirmed' as const,
    }
    const message = {
      id: 'live-message', kind: 'message' as const,
      label: screenshot ? 'Teks dari tangkapan layar' : 'Pesan yang ditempel',
      displayValue: text, extractionStatus: screenshot ? 'confirmed' as const : 'not_needed' as const,
      ...(screenshot ? { parentId: screenshot.id } : {}),
    }
    // Tautan di pesan ikut diperiksa backend. Daftar ini hanya untuk pratinjau
    // dan permintaan izin; backend tetap yang menentukan tautan mana yang dicek.
    const links = findLinks(text).slice(0, MAX_LINKS)
    const linkArtifacts = links.map((link, index) => ({
      id: `live-url-${index + 1}`, kind: 'url' as const, label: `Tautan ${index + 1}`,
      parentId: message.id, displayValue: link, extractionStatus: 'not_needed' as const,
    }))
    return {
      example: liveExample(exampleId, text, source),
      artifacts: [...(screenshot ? [screenshot] : []), message, ...linkArtifacts],
      checks: [
        ...(screenshot ? [{
          id: 'check-screenshot-ocr', artifactId: screenshot.id, label: 'Baca teks tangkapan layar',
          source: 'OCR lokal CekDulu', method: 'extraction' as const, required: true,
        }] : []),
        {
          id: 'check-message-context', artifactId: message.id, label: 'Tinjau konteks pesan',
          source: 'Backend Python CekDulu (lokal)', method: 'context', required: true,
        },
        ...(links.length ? [{
          id: 'check-url-reputation-1', artifactId: linkArtifacts[0].id,
          label: links.length > 1 ? `Reputasi ${links.length} tautan di pesan` : 'Reputasi tautan di pesan',
          source: 'VirusTotal', method: 'lookup' as const, required: true,
          external: {
            data: 'Hanya tautan yang ditemukan, bukan isi pesan',
            recipient: 'VirusTotal dan Kaspersky OpenTIP',
            purpose: 'Memeriksa reputasi dan indikasi tautan berbahaya',
            visibility: 'Tautan dikirim ke layanan pihak ketiga. Jangan izinkan jika tautan berisi token atau data pribadi.',
          },
        }] : []),
      ],
    }
  },

  async run(request, onUpdate, signal) {
    if (!isLive(request.exampleId)) return mockAnalysis.run(request, onUpdate, signal)

    const file = liveFiles.get(request.exampleId)
    const tool = liveFileTools.get(request.exampleId) ?? 'file'
    const imageScope = request.imageScope ?? 'combined'

    if (file) {
      const formData = new FormData()
      formData.append('file', file)
      if (tool === 'image') {
        const approved = new Set(request.approvedExternalChecks ?? [])
        formData.append('case_report', 'true')
        formData.append('scope', imageScope)
        formData.append('consent', String(imageScope !== 'security' && approved.has(imageAuthenticityCheck.id)))
        formData.append('hash_consent', String(imageScope !== 'authenticity' && approved.has(imageReputationCheck.id)))
      } else {
        formData.append('consent', String(request.allowExternal === true))
      }

      let response: Response

      try {
        response = await fetch(`${BACKEND_URL}${fileEndpoints[tool]}`, {
          method: 'POST',
          body: formData,
          signal,
        })
      } catch (failure) {
        if (signal.aborted) throw failure
        throw new Error('Layanan pemeriksaan tidak dapat dihubungi. Silakan coba lagi dalam beberapa saat.')
      }

      if (!response.ok) {
        const error = await response.json().catch(() => null)

        throw new Error(
          typeof error?.detail === 'string'
            ? error.detail
            : tool === 'qr'
              ? 'QR Code tidak dapat diperiksa.'
              : 'Backend menolak file ini. Periksa ukuran dan isi file.'
        )
      }

      const report = await response.json() as CaseReport
      if (tool === 'image' && (
        report?.mode !== 'live' || report.imageScope !== imageScope ||
        !Array.isArray(report.artifacts) || !Array.isArray(report.checks)
      )) {
        throw new Error('Format laporan gambar belum didukung. Gunakan backend CekDulu versi terbaru.')
      }
      if (tool === 'image') {
        liveFiles.delete(request.exampleId)
        liveFileTools.delete(request.exampleId)
      }
      return report
    }

    const text = liveTexts.get(request.exampleId)
    if (!text) throw new Error('Pesan tidak ditemukan. Ulangi dari awal.')


    const consent = request.allowExternal === true
    const source = liveSources.get(request.exampleId)
    const [endpoint, body] = source
      ? ['/api/check-message', { text, consent, source: source.kind, source_name: source.name }]
      : isSha256(text)
      ? ['/api/check-hash', { sha256: text.trim(), consent }]
      : isUrl(text)
        ? ['/api/check-url', { url: text.trim(), consent }]
        : parseHost(text)
          ? ['/api/check-host', { target: text.trim(), consent }]
          : ['/api/check-message', { text, consent }]

    let response: Response
    try {
      response = await fetch(`${BACKEND_URL}${endpoint}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
        signal,
      })
    } catch (failure) {
      if (signal.aborted) throw failure
      throw new Error('Layanan pemeriksaan tidak dapat dihubungi. Silakan coba lagi dalam beberapa saat.')
    }
    if (!response.ok) throw new Error('Backend menolak pesan ini. Periksa panjang dan isi pesan.')
    return await response.json() as CaseReport
  },

  async retry(exampleId, report, onUpdate, signal) {
    if (isLive(exampleId)) throw new Error('Cek ulang belum tersedia untuk pesan live.')
    return mockAnalysis.retry(exampleId, report, onUpdate, signal)
  },

  nextExample(exampleId) {
    return isLive(exampleId) ? undefined : mockAnalysis.nextExample(exampleId)
  },
}
