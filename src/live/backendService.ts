import type { AnalysisService, CaseReport, DemoExample } from '../analysis/model'
import { mockAnalysis } from '../mock/service'

// Alamat backend Python (FastAPI). Bisa diganti lewat file .env: VITE_BACKEND_URL=...
const BACKEND_URL = import.meta.env.VITE_BACKEND_URL ?? 'http://127.0.0.1:8000'
const LIVE_PREFIX = 'live-'

// Teks pesan yang sedang diperiksa, disimpan per id kasus live.
const liveTexts = new Map<string, string>()

function isLive(id: string) {
  return id.startsWith(LIVE_PREFIX)
}

function liveExample(id: string, text: string): DemoExample {
  return {
    id,
    title: 'Pesan yang ditempel',
    detail: 'LIVE · Dianalisis oleh backend Python lokal.',
    specialist: 'message',
    input: { kind: 'text', value: text },
  }
}

/**
 * Service gabungan:
 * - Contoh demo bawaan tetap memakai fixture simulasi (mockAnalysis).
 * - Pesan bebas yang diketik pengguna dikirim ke backend Python.
 */
export const backendAnalysis: AnalysisService = {
  examples: mockAnalysis.examples,

  createLive(text) {
    const id = `${LIVE_PREFIX}${crypto.randomUUID()}`
    liveTexts.set(id, text)
    return liveExample(id, text)
  },

  async prepare(exampleId) {
    if (!isLive(exampleId)) return mockAnalysis.prepare(exampleId)
    const text = liveTexts.get(exampleId) ?? ''
    const message = {
      id: 'live-message', kind: 'message' as const, label: 'Pesan yang ditempel',
      displayValue: text, extractionStatus: 'not_needed' as const,
    }
    return {
      example: liveExample(exampleId, text),
      artifacts: [message],
      checks: [{
        id: 'check-message-context', artifactId: message.id, label: 'Tinjau konteks pesan',
        source: 'Backend Python CekDulu (lokal)', method: 'context', required: true,
      }],
    }
  },

  async run(request, onUpdate, signal) {
    if (!isLive(request.exampleId)) return mockAnalysis.run(request, onUpdate, signal)
    const text = liveTexts.get(request.exampleId)
    if (!text) throw new Error('Pesan tidak ditemukan. Ulangi dari awal.')

    let response: Response
    try {
      response = await fetch(`${BACKEND_URL}/api/check-message`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text }),
        signal,
      })
    } catch (failure) {
      if (signal.aborted) throw failure
      throw new Error('Backend Python belum berjalan. Jalankan: cd backend && python3 -m uvicorn api:app --port 8000')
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
