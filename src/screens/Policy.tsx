import { useEffect, useRef } from 'react'
import { externalRecipients, POLICY_VERSION } from '../analysis/consent'
import type { ExternalChoice } from '../analysis/consent'
import { WorkspaceHeader } from '../components/Workspace'
import { Button, Icon } from '../components/ui'
import './policy.css'

interface PolicyProps {
  choice?: ExternalChoice
  onChoose: (choice: ExternalChoice) => void
}

export function ChoiceButtons({ choice, onChoose }: PolicyProps) {
  return (
    <div className="policy-choice-actions">
      <Button suffix="arrow" onClick={() => onChoose('granted')} aria-pressed={choice === 'granted'}>
        Setuju, aktifkan cek eksternal
      </Button>
      <Button styleKind="secondary" onClick={() => onChoose('local')} aria-pressed={choice === 'local'}>
        Hanya cek lokal
      </Button>
    </div>
  )
}

export function Policy({ choice, onChoose }: PolicyProps) {
  const status = choice === 'granted'
    ? 'Cek eksternal aktif. Data di tabel bawah dikirim otomatis saat Anda memulai pemeriksaan.'
    : choice === 'local'
    ? 'Hanya cek lokal. Tidak ada data yang dikirim ke layanan eksternal; hasil bisa INCONCLUSIVE.'
    : 'Anda belum memilih. Sampai memilih, CekDulu hanya menjalankan cek lokal.'

  return (
    <div className="policy-screen">
      <WorkspaceHeader
        stage="history"
        title="Ketentuan & Privasi"
        description={`Berlaku sejak ${new Date(POLICY_VERSION).toLocaleDateString('id-ID', { day: 'numeric', month: 'long', year: 'numeric' })}. Baca sebelum memakai cek eksternal.`}
      />

      <section className="panel policy-panel policy-status motion-in" aria-labelledby="policy-choice-heading">
        <h2 id="policy-choice-heading"><Icon name="lock" />Pilihan Anda</h2>
        <p role="status">{status}</p>
        <ChoiceButtons choice={choice} onChoose={onChoose} />
        <p className="small muted">Pilihan disimpan di browser ini saja dan bisa diubah kapan pun dari halaman ini.</p>
      </section>

      <section className="panel policy-panel motion-in" aria-labelledby="policy-terms">
        <h2 id="policy-terms">1. Ketentuan penggunaan</h2>
        <ul>
          <li>CekDulu adalah alat bantu edukasi (proyek DDP1), <strong>bukan jaminan keamanan</strong>. <code>NOT_FLAGGED</code> berarti tidak ada temuan, bukan berarti pasti aman.</li>
          <li>Keputusan akhir tetap di tangan Anda. Cocokkan informasi lewat kanal resmi sebelum membayar atau memberi data.</li>
          <li>Gunakan hanya bahan yang boleh Anda periksa. Jangan unggah data milik orang lain tanpa izin.</li>
          <li>Hasil berlabel <strong>DEMO/SIMULASI</strong> berasal dari contoh buatan dan tidak menilai bahan nyata.</li>
          <li>Layanan pihak ketiga bisa lambat, kehabisan kuota, atau gagal. CekDulu menampilkannya apa adanya dan tidak mengisinya dengan hasil simulasi.</li>
        </ul>
      </section>

      <section className="panel policy-panel motion-in" aria-labelledby="policy-local">
        <h2 id="policy-local">2. Yang selalu tetap di perangkat atau server CekDulu</h2>
        <ul>
          <li>Isi pesan dan percakapan dibaca oleh backend CekDulu, <strong>tidak diteruskan</strong> ke pihak ketiga. Yang dikirim hanya tautan di dalamnya.</li>
          <li>Isi file tidak pernah dikirim keluar; yang dipakai hanya hash SHA-256-nya.</li>
          <li>URL yang memuat token, kode OTP, atau sesi (mis. <code>?token=</code>, <code>?otp=</code>) <strong>tidak dikirim</strong> ke layanan mana pun.</li>
          <li>Alamat IP privat (mis. <code>192.168.x.x</code>) hanya dicek lokal.</li>
          <li>Password di halaman Cek password tidak pernah meninggalkan browser.</li>
        </ul>
      </section>

      <section className="panel policy-panel motion-in" aria-labelledby="policy-external">
        <h2 id="policy-external">3. Data yang dikirim saat cek eksternal aktif</h2>
        <div className="policy-table-wrap">
          <table className="policy-table">
            <caption className="visually-hidden">Penerima data eksternal</caption>
            <thead>
              <tr><th scope="col">Penerima</th><th scope="col">Data</th><th scope="col">Tujuan</th><th scope="col">Visibilitas</th></tr>
            </thead>
            <tbody>
              {externalRecipients.map(({ name, data, purpose, visibility }) => (
                <tr key={name}><th scope="row">{name}</th><td>{data}</td><td>{purpose}</td><td>{visibility}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="small muted">Setiap layanan tunduk pada ketentuan dan kebijakan privasinya sendiri. Setiap laporan hasil menyebut layanan mana yang benar-benar dipakai.</p>
      </section>

      <section className="panel policy-panel motion-in" aria-labelledby="policy-storage">
        <h2 id="policy-storage">4. Penyimpanan dan hak Anda</h2>
        <ul>
          <li>Riwayat pemeriksaan hanya ada di tab ini dan hilang saat halaman dimuat ulang.</li>
          <li>Log server hanya berisi metadata yang sudah disaring, tanpa isi pesan atau file.</li>
          <li>Kunci API layanan disimpan di server, tidak pernah dikirim ke browser.</li>
          <li>Anda bisa mencabut persetujuan kapan pun dengan memilih <strong>Hanya cek lokal</strong>. Data yang sudah terkirim ke pihak ketiga mengikuti kebijakan mereka.</li>
        </ul>
      </section>
    </div>
  )
}

export function ConsentDialog({ open, onChoose, onReadPolicy }: {
  open: boolean
  onChoose: (choice: ExternalChoice) => void
  onReadPolicy: () => void
}) {
  const ref = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const dialog = ref.current
    if (!dialog) return
    if (open && !dialog.open) dialog.showModal()
    if (!open && dialog.open) dialog.close()
  }, [open])

  return (
    <dialog ref={ref} className="consent-dialog" aria-labelledby="consent-dialog-title"
      onCancel={(event) => { event.preventDefault(); onChoose('local') }}>
      <h2 id="consent-dialog-title">Sebelum mulai</h2>
      <p>Beberapa pemeriksaan memakai layanan keamanan pihak ketiga. Setujui sekali di sini, maka setiap cek berjalan tanpa diminta izin lagi.</p>
      <ul>
        <li>Yang dikirim: tautan, nama domain/IP, hash file, dan gambar yang Anda pilih untuk cek keaslian.</li>
        <li>Penerima: {externalRecipients.map(({ name }) => name).join(', ')}.</li>
        <li>Isi pesan, isi file, OTP, password, dan URL bertoken tetap lokal.</li>
      </ul>
      <p className="small">
        Dengan memilih &ldquo;Setuju&rdquo;, Anda menyetujui{' '}
        <button type="button" className="link-button" onClick={onReadPolicy}>Ketentuan &amp; Privasi</button>{' '}
        CekDulu. Pilihan bisa diubah kapan pun.
      </p>
      <ChoiceButtons onChoose={onChoose} />
    </dialog>
  )
}
