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
  for (const line of body.split('\n')) {
    const [candidate, count] = line.trim().split(':')
    if (candidate === suffix) return Number(count) || 0
  }
  return 0
}

export async function checkPassword(
  password: string,
  signal?: AbortSignal,
  fetcher: typeof fetch = fetch,
): Promise<PasswordResult> {
  if (!password) throw new Error('Password kosong.')

  const { prefix, suffix } = splitHash(await sha1Hex(password))

  let response: Response
  try {
    response = await fetcher(HIBP_RANGE_URL + prefix, { signal })
  } catch {
    if (signal?.aborted) throw new Error('Pemeriksaan dibatalkan.')
    throw new Error('Tidak dapat menghubungi layanan Have I Been Pwned. Periksa koneksi internet lalu coba lagi.')
  }
  if (!response.ok) {
    throw new Error('Layanan Have I Been Pwned sedang bermasalah. Coba lagi nanti.')
  }

  const count = countInRange(await response.text(), suffix)
  return count > 0 ? { status: 'found', count } : { status: 'not_found' }
}
