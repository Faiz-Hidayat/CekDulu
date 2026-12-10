// Cek apakah sebuah password pernah muncul di kebocoran data, lewat layanan
// Pwned Passwords milik Have I Been Pwned (HIBP).
//
// Cara kerjanya (disebut "k-anonymity"):
// 1. Password diubah jadi hash SHA-1 DI BROWSER ini.
// 2. Hanya 5 karakter pertama hash (prefix) yang dikirim ke HIBP.
// 3. HIBP membalas daftar sisa hash (suffix) yang prefix-nya sama.
// 4. Pencocokan suffix dilakukan DI BROWSER ini juga.
//
// Jadi password asli dan hash lengkapnya tidak pernah keluar dari browser,
// dan tidak pernah lewat server CekDulu.

export const HIBP_RANGE_URL = 'https://api.pwnedpasswords.com/range/'

export type PasswordResult =
  | { status: 'found'; count: number }
  | { status: 'not_found' }

export async function sha1Hex(text: string): Promise<string> {
  if (!crypto.subtle) throw new Error('Buka CekDulu lewat HTTPS atau localhost untuk memeriksa password.')
  const bytes = new TextEncoder().encode(text)
  const digest = await crypto.subtle.digest('SHA-1', bytes)
  return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, '0'))
    .join('')
    .toUpperCase()
}

export function splitHash(hash: string): { prefix: string; suffix: string } {
  return { prefix: hash.slice(0, 5), suffix: hash.slice(5) }
}

// Balasan HIBP berupa baris "SUFFIX:JUMLAH". Cari baris yang suffix-nya sama.
export function countInRange(body: string, suffix: string): number {
  let matched = 0
  let records = 0
  for (const line of body.split('\n')) {
    const value = line.trim()
    if (!value) continue
    const row = /^([0-9A-F]{35}):(\d+)$/.exec(value)
    const count = Number(row?.[2])
    if (!row || !Number.isSafeInteger(count)) {
      throw new Error('Daftar dari Have I Been Pwned tidak lengkap. Coba lagi dalam beberapa saat.')
    }
    records++
    if (row[1] === suffix) matched = count
  }
  if (!records) throw new Error('Have I Been Pwned belum mengembalikan daftar yang bisa diperiksa. Coba lagi.')
  return matched
}

export async function checkPassword(
  password: string,
  signal?: AbortSignal,
  fetcher: typeof fetch = fetch,
): Promise<PasswordResult> {
  if (!password) throw new Error('Password kosong.')

  const { prefix, suffix } = splitHash(await sha1Hex(password))
  const deadline = AbortSignal.timeout(12_000)
  const requestSignal = signal ? AbortSignal.any([signal, deadline]) : deadline

  let response: Response
  try {
    response = await fetcher(HIBP_RANGE_URL + prefix, { signal: requestSignal, headers: { 'Add-Padding': 'true' } })
  } catch {
    if (signal?.aborted) throw new Error('Pemeriksaan dibatalkan.')
    throw new Error(deadline.aborted
      ? 'Have I Been Pwned terlalu lama merespons. Coba lagi.'
      : 'Tidak dapat menghubungi Have I Been Pwned. Periksa koneksi internet lalu coba lagi.')
  }
  if (!response.ok) {
    throw new Error('Layanan Have I Been Pwned sedang bermasalah. Coba lagi nanti.')
  }

  const body = await response.text().catch(() => {
    throw new Error('Daftar Have I Been Pwned belum terunduh lengkap. Coba lagi.')
  })
  const count = countInRange(body, suffix)
  return count > 0 ? { status: 'found', count } : { status: 'not_found' }
}
