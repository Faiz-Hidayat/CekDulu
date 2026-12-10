import type { Artifact, CaseReport, CheckPlan } from '../analysis/model'

export function imageArtifact(filename: string): Artifact {
  return { id: 'live-image', kind: 'screenshot', label: 'Gambar yang diperiksa', displayValue: filename, extractionStatus: 'not_needed' }
}

export const imageCheck = {
  id: 'check-image-authenticity', artifactId: 'live-image', label: 'Tinjau keaslian gambar',
  source: 'Sightengine', method: 'authenticity', required: true,
  external: {
    data: 'Isi file gambar yang dipilih', recipient: 'Sightengine',
    purpose: 'Mendeteksi indikasi gambar AI dan deepfake',
    visibility: 'File gambar dikirim ke layanan pihak ketiga melalui API',
  },
} satisfies CheckPlan

export function imageWithoutConsent(id: string, filename: string): CaseReport {
  const { external, ...plan } = imageCheck
  return {
    id, createdAt: new Date().toISOString(), mode: 'live', status: 'partial',
    verdict: null,
    summary: 'Gambar tetap di perangkat. Pemeriksaan keaslian dilewati.',
    artifacts: [{ ...imageArtifact(filename), authenticity: { assessment: 'not_checked', evidenceIds: [] } }],
    checks: [{
      ...plan, status: null, coverage: 'not_checked',
      reason: 'Izin pengguna belum diberikan.', consent: { ...external, decision: 'declined' },
    }],
    evidence: [],
    actions: [{ text: 'Verifikasi sumber gambar sebelum mempercayai atau membagikannya.', evidenceIds: [] }],
  }
}
