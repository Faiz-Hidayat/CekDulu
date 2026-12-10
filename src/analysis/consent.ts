// Persetujuan cek eksternal yang diberikan sekali lewat halaman Ketentuan & Privasi.
// Disimpan di localStorage perangkat ini saja; tidak dikirim ke server mana pun.

export type ExternalChoice = 'granted' | 'local'

// Naikkan versi bila daftar penerima atau data yang dikirim berubah,
// supaya pengguna diminta menyetujui ulang.
export const POLICY_DATE = '2026-12-10'
export const POLICY_VERSION = POLICY_DATE + '-2'
export const STORAGE_KEY = 'cekdulu.persetujuan'

interface StoredChoice {
  choice: ExternalChoice
  version: string
  decidedAt: string
}

export function loadChoice(): ExternalChoice | undefined {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY)
    if (!raw) return undefined
    const stored = JSON.parse(raw) as Partial<StoredChoice>
    if (stored.version !== POLICY_VERSION) return undefined
    return stored.choice === 'granted' || stored.choice === 'local' ? stored.choice : undefined
  } catch {
    return undefined
  }
}

export function saveChoice(choice: ExternalChoice) {
  const stored: StoredChoice = { choice, version: POLICY_VERSION, decidedAt: new Date().toISOString() }
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(stored))
  } catch {
    // Mode privat/penyimpanan penuh: pilihan tetap berlaku selama tab terbuka.
  }
}

// Penerima eksternal yang dijelaskan di kebijakan. Sumber yang sama dipakai halaman
// kebijakan dan dialog persetujuan, jadi keduanya tidak bisa berbeda isi.
export const externalRecipients = [
  { name: 'VirusTotal', data: 'URL yang diperiksa dari input, pesan, OCR, QR, atau email, serta hash SHA-256 file atau gambar', purpose: 'Reputasi URL dan file dari banyak mesin keamanan', visibility: 'Disimpan VirusTotal dan dapat dilihat komunitas/pelanggannya' },
  { name: 'Kaspersky OpenTIP', data: 'URL atau nama domain, dan hash SHA-256 file atau gambar', purpose: 'Reputasi kedua untuk URL dan file', visibility: 'Diproses dan dicatat oleh Kaspersky' },
  { name: 'Sightengine', data: 'Gambar yang Anda pilih untuk cek keaslian', purpose: 'Indikasi gambar buatan AI dan deepfake', visibility: 'Diproses oleh Sightengine sesuai kebijakannya' },
  { name: 'Cloudflare DNS (DoH)', data: 'Nama domain', purpose: 'Mencari alamat IP domain', visibility: 'Diproses resolver Cloudflare' },
  { name: 'rdap.org', data: 'Nama domain atau alamat IP publik', purpose: 'Umur domain dan pemilik blok IP', visibility: 'Diteruskan ke registri terkait' },
  { name: 'AbuseIPDB', data: 'Alamat IP publik', purpose: 'Laporan penyalahgunaan IP', visibility: 'Diproses dan dicatat oleh AbuseIPDB' },
  { name: 'Have I Been Pwned', data: '5 karakter pertama hash SHA-1 password (bukan password-nya)', purpose: 'Cek password pernah bocor', visibility: 'HIBP tidak dapat mengetahui password Anda' },
] as const
