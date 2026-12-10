import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { checkPassword } from '../analysis/passwordCheck'
import type { PasswordResult } from '../analysis/passwordCheck'
import { WorkspaceHeader } from '../components/Workspace'
import { Button, Icon, InlineNotice } from '../components/ui'
import './password.css'
import './policy.css'

type State =
  | { phase: 'idle' }
  | { phase: 'checking' }
  | { phase: 'done'; result: PasswordResult }
  | { phase: 'error'; message: string }

export function PasswordCheck({ externalAllowed, onOpenPolicy }: { externalAllowed: boolean; onOpenPolicy: () => void }) {
  const [password, setPassword] = useState('')
  const [state, setState] = useState<State>({ phase: 'idle' })
  const job = useRef<AbortController | null>(null)
  const checking = state.phase === 'checking'

  // Kalau halaman ditinggalkan di tengah pemeriksaan, batalkan permintaannya.
  useEffect(() => () => job.current?.abort(), [])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!password || !externalAllowed || checking) return

    job.current?.abort()
    const controller = new AbortController()
    job.current = controller

    // Password dihapus dari layar dan state segera, tidak ikut disimpan di mana pun.
    const typed = password
    setPassword('')
    setState({ phase: 'checking' })

    try {
      const result = await checkPassword(typed, controller.signal)
      if (!controller.signal.aborted) setState({ phase: 'done', result })
    } catch (failure) {
      if (!controller.signal.aborted) {
        setState({ phase: 'error', message: failure instanceof Error ? failure.message : 'Pemeriksaan gagal.' })
      }
    }
  }

  return (
    <div className="password-screen">
      <WorkspaceHeader
        stage="history"
        title="Cek password"
        description="Periksa apakah password pernah muncul di kebocoran data, tanpa password-mu keluar dari browser ini."
      />

      <form className="password-panel motion-in" onSubmit={submit} noValidate>
        <label className="password-label" htmlFor="password-input">Password yang ingin dicek</label>
        <input
          id="password-input" className="password-input" type="password" value={password}
          autoComplete="off" spellCheck={false} autoCapitalize="off"
          onChange={(event) => setPassword(event.target.value)}
        />

        <ul className="password-facts" role="list" aria-label="Yang terjadi saat password dicek">
          <li>Password diubah menjadi hash SHA-1 di browser ini.</li>
          <li>Hanya 5 karakter pertama hash yang dikirim ke Have I Been Pwned (HIBP).</li>
          <li>Password tidak dikirim ke server CekDulu, tidak disimpan, dan tidak masuk Riwayat.</li>
        </ul>

        {!externalAllowed && (
          <p className="password-consent">
            <span>Cek ini memakai layanan HIBP, sedangkan cek eksternal sedang nonaktif.{' '}
              <button type="button" className="link-button" onClick={onOpenPolicy}>Aktifkan di Ketentuan &amp; Privasi</button>
            </span>
          </p>
        )}

        <div className="password-actions">
          <span className="local-note"><Icon name="lock" size={17} /> Pencocokan hasil dilakukan di browser ini.</span>
          <Button type="submit" suffix="arrow" disabled={!password || !externalAllowed || checking}>
            {checking ? 'Memeriksa…' : 'Cek password'}
          </Button>
        </div>
      </form>

      <div role="status" aria-live="polite">
        {state.phase === 'done' && state.result.status === 'found' && (
          <section className="password-result motion-in" data-tone="found">
            <h2>Password ini pernah bocor</h2>
            <p>
              Muncul {state.result.count.toLocaleString('id-ID')} kali di data kebocoran yang dikenal.
              Jangan pakai password ini, dan ganti di semua akun yang memakainya.
            </p>
          </section>
        )}
        {state.phase === 'done' && state.result.status === 'not_found' && (
          <section className="password-result motion-in" data-tone="clear">
            <h2>Tidak ditemukan di data kebocoran</h2>
            <p>
              Password ini tidak ada di data kebocoran yang dikenal HIBP. Ini bukan jaminan aman: password
              tetap harus panjang, unik, dan tidak dipakai di banyak akun.
            </p>
          </section>
        )}
      </div>
      {state.phase === 'error' && <InlineNotice danger>{state.message} Ketik ulang password-mu untuk mencoba lagi.</InlineNotice>}
    </div>
  )
}
