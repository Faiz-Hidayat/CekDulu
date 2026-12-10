import type { Artifact, CheckPlan } from '../analysis/model'

export function imageArtifact(filename: string): Artifact {
  return { id: 'live-image', kind: 'screenshot', label: 'Gambar yang diperiksa', displayValue: filename, extractionStatus: 'not_needed' }
}

export const imageReputationCheck = {
  id: 'check-file-reputation', artifactId: 'live-image', label: 'Pemeriksaan reputasi file',
  source: 'VirusTotal', method: 'lookup', required: true,
  external: {
    data: 'Hash SHA-256 gambar', recipient: 'VirusTotal dan Kaspersky OpenTIP',
    purpose: 'Mencocokkan reputasi file gambar',
    visibility: 'Hanya hash yang dikirim ke VirusTotal dan Kaspersky OpenTIP',
  },
} satisfies CheckPlan

export const imageAuthenticityCheck = {
  id: 'check-image-authenticity', artifactId: 'live-image', label: 'Tinjau keaslian gambar',
  source: 'Sightengine', method: 'authenticity', required: false,
  external: {
    data: 'Isi file gambar yang dipilih', recipient: 'Sightengine',
    purpose: 'Mendeteksi indikasi gambar AI dan deepfake',
    visibility: 'File gambar dan metadata yang melekat dikirim ke Sightengine',
  },
} satisfies CheckPlan

export const imageChecks: CheckPlan[] = [
  {
    id: 'check-image-format', artifactId: 'live-image', label: 'Validasi format gambar',
    source: 'Backend Python CekDulu (lokal)', method: 'static', required: true,
  },
  {
    id: 'check-file-hash', artifactId: 'live-image', label: 'Perhitungan SHA-256',
    source: 'Backend Python CekDulu (lokal)', method: 'static', required: true,
  },
  imageReputationCheck,
  imageAuthenticityCheck,
]
