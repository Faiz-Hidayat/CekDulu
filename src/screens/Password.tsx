import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { checkPassword } from '../analysis/passwordCheck'
import type { PasswordResult } from '../analysis/passwordCheck'
import paperLens from '../assets/password-paper-lens.png'
import { LayoutReveal } from '../components/LayoutReveal'
import { Button, Icon, InlineNotice } from '../components/ui'
import './password.css'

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
    <div className="mx-auto grid max-w-[960px] gap-6 md:gap-8">
      <header className="password-header motion-in grid grid-cols-[minmax(0,1fr)_clamp(76px,23vw,112px)] items-center gap-3 border-b border-[var(--divider)] pb-5 md:grid-cols-[minmax(0,1fr)_240px] md:gap-8 md:pb-7">
        <div className="grid min-w-0 gap-2 md:gap-3">
          <h1 id="password-heading" className="password-title" tabIndex={-1}>Cek <em>password</em></h1>
          <p className="max-w-[41ch] text-[var(--muted)] md:text-lg">Cari tahu apakah password Anda pernah muncul dalam catatan kebocoran data.</p>
        </div>
        <img className="password-art motion-in block h-auto w-full" src={paperLens} alt="" width={1536} height={1024} decoding="async" />
      </header>

      <div className="grid min-w-0 items-start gap-6 md:grid-cols-[minmax(0,1fr)_240px] md:gap-8 lg:grid-cols-[minmax(0,1fr)_270px]">
        <div className="min-w-0">
          <form className="password-panel panel motion-in grid gap-5 p-4 md:p-6" aria-labelledby="password-heading" onSubmit={submit} noValidate>
            <div className="grid min-w-0 gap-2">
              <label className="font-bold" htmlFor="password-input">Password yang ingin dicek</label>
              <div className="relative">
                <span className="pointer-events-none absolute inset-y-0 start-4 grid place-items-center text-[var(--primary)]">
                  <Icon name="lock" size={20} />
                </span>
                <input
                  id="password-input" className="password-input block min-h-13 w-full min-w-0 ps-12 pe-4" type="password" value={password}
                  autoComplete="off" spellCheck={false} autoCapitalize="off" disabled={checking}
                  aria-describedby="password-privacy-copy password-provider-copy"
                  onChange={(event) => {
                    setPassword(event.target.value)
                    if (state.phase !== 'idle') setState({ phase: 'idle' })
                  }}
                />
              </div>
            </div>

            <div className="grid gap-2 border-t border-[var(--divider)] pt-4">
              <p id="password-provider-copy" className="small muted">Have I Been Pwned menerima 5 karakter pertama hash SHA-1 untuk mencari catatan kebocoran.</p>
              {!externalAllowed && (
                <p className="small">Cek eksternal sedang nonaktif.{' '}
                  <button type="button" className="link-button" onClick={onOpenPolicy}>Aktifkan di Ketentuan &amp; Privasi</button>
                </p>
              )}
            </div>

            <Button className="password-submit w-full sm:w-auto sm:justify-self-end" type="submit"
              icon={checking ? 'running' : undefined} suffix={checking ? undefined : 'arrow'}
              disabled={!password || !externalAllowed || checking}>
              {checking ? 'Memeriksa…' : 'Cek password'}
            </Button>
          </form>

          <LayoutReveal sizeKey={state.phase}>
            <div role="status" aria-live="polite">
              {checking && <span className="visually-hidden">Sedang memeriksa catatan kebocoran.</span>}
              {state.phase === 'done' && (
                <section className="password-result motion-in mt-4 flex items-start gap-3 rounded-[var(--panel-radius)] border p-4" data-tone={state.result.status === 'found' ? 'found' : 'clear'}>
                  <Icon name={state.result.status === 'found' ? 'warning' : 'checkList'} size={22} />
                  <div className="min-w-0">
                    {state.result.status === 'found' ? (
                      <>
                        <h2>Password ini pernah bocor</h2>
                        <p>Muncul <strong>{state.result.count.toLocaleString('id-ID')} kali</strong> dalam catatan kebocoran HIBP. Ganti password ini di setiap akun yang memakainya.</p>
                      </>
                    ) : (
                      <>
                        <h2>Tidak ditemukan di catatan HIBP</h2>
                        <p>Tetap gunakan password yang panjang dan unik untuk setiap akun.</p>
                      </>
                    )}
                  </div>
                </section>
              )}
            </div>
            {state.phase === 'error' && <div className="mt-4"><InlineNotice danger>{state.message} Ketik ulang password Anda untuk mencoba lagi.</InlineNotice></div>}
          </LayoutReveal>
        </div>

        <aside className="password-privacy motion-in grid gap-4 border-t border-[var(--divider)] pt-4 md:border-s md:border-t-0 md:ps-6 md:pt-1" aria-labelledby="password-privacy-heading">
          <h2 id="password-privacy-heading">Privasi pemeriksaan</h2>
          <dl className="m-0 grid gap-4">
            <div className="relative grid gap-1 ps-8">
              <dt><span className="absolute start-0 top-0 text-[var(--primary)]"><Icon name="lock" /></span>Password asli tetap di browser</dt>
              <dd id="password-privacy-copy" className="small muted">Browser membuat hash di perangkat ini.</dd>
            </div>
            <div className="relative grid gap-1 ps-8">
              <dt><span className="absolute start-0 top-0 text-[var(--primary)]"><Icon name="checkList" /></span>Pencocokan di perangkat</dt>
              <dd className="small muted">Browser mencocokkan daftar dari HIBP. Hasil tersedia selama halaman ini dibuka.</dd>
            </div>
          </dl>
        </aside>
      </div>
    </div>
  )
}
