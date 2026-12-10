import { externalRecipients, POLICY_DATE } from '../analysis/consent'
import type { ExternalChoice } from '../analysis/consent'
import { WorkspaceHeader } from '../components/Workspace'
import { Checkbox } from '../components/primitives/Checkbox'
import { Button, Icon } from '../components/ui'
import './policy.css'

interface PolicyProps {
  choice?: ExternalChoice
  onChoose: (choice: ExternalChoice) => void
}

// Satu checkbox persetujuan + tautan ke halaman lengkap. Dipakai di halaman input
// dan di halaman Ketentuan & Privasi, jadi pilihan di keduanya selalu sama.
export function TermsCheckbox({ id, choice, onChoose, onOpenPolicy }: PolicyProps & { id: string; onOpenPolicy?: () => void }) {
  return (
    <div className="terms-choice">
      <Checkbox id={id} checked={choice === 'granted'} aria-labelledby={`${id}-label`}
        onCheckedChange={(checked) => onChoose(checked === true ? 'granted' : 'local')} />
      <span>
        <label id={`${id}-label`} htmlFor={id}>Saya setuju data cek dikirim ke layanan keamanan eksternal sesuai </label>
        {onOpenPolicy
          ? <button type="button" className="link-button" onClick={onOpenPolicy}>Ketentuan &amp; Privasi</button>
          : <strong>Ketentuan &amp; Privasi</strong>}
        <span>.</span>
      </span>
    </div>
  )
}

export function Policy({ choice, onChoose, onBack }: PolicyProps & { onBack?: () => void }) {
  const status = choice === 'granted'
    ? 'Cek eksternal aktif. Data di tabel bawah dikirim otomatis saat Anda memulai pemeriksaan.'
    : choice === 'local'
    ? 'Hanya cek lokal. Tidak ada data yang dikirim ke layanan eksternal; hasil bisa INCONCLUSIVE.'
    : 'Anda belum menyetujui. Sampai dicentang, CekDulu hanya menjalankan cek lokal.'

  return (
    <div className="policy-screen">
      <WorkspaceHeader
        stage="history"
        title="Ketentuan & Privasi"
        action={onBack && <Button styleKind="quiet" icon="back" onClick={onBack}>Kembali ke pemeriksaan</Button>}
        description={`Berlaku sejak ${new Date(POLICY_DATE).toLocaleDateString('id-ID', { day: 'numeric', month: 'long', year: 'numeric' })}. Baca sebelum memakai cek eksternal.`}
      />

      <section className="panel policy-panel policy-status motion-in" aria-labelledby="policy-choice-heading">
        <h2 id="policy-choice-heading"><Icon name="lock" />Pilihan Anda</h2>
        <p role="status" key={choice ?? 'none'}>{status}</p>
        <TermsCheckbox id="terms-policy" choice={choice} onChoose={onChoose} />
        <p className="small muted">Pilihan disimpan di browser ini saja. Hapus centang kapan pun untuk kembali ke cek lokal.</p>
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
          <li>Cek reputasi file dan gambar mengirim hash SHA-256. Gambar dikirim ke Sightengine jika Anda memilih cek keaslian dan mengaktifkan cek eksternal.</li>
          <li>Cek reputasi melewati URL dengan bagian yang berpotensi pribadi, termasuk kredensial, token, OTP, dan parameter yang tidak dikenali. Pastikan alamat bebas data pribadi sebelum mengizinkan pengirimannya.</li>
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
          <li>Riwayat pemeriksaan hanya ada di tab ini dan hilang saat halaman dimuat ulang. Untuk pemeriksaan live, riwayat menampilkan ringkasan dan cakupan dengan detail bahan disamarkan.</li>
          <li>Log server hanya berisi metadata yang sudah disaring, tanpa isi pesan atau file.</li>
          <li>Kunci API layanan disimpan di server, tidak pernah dikirim ke browser.</li>
          <li>Anda bisa mencabut persetujuan kapan pun dengan menghapus centang persetujuan. Data yang sudah terkirim ke pihak ketiga mengikuti kebijakan mereka.</li>
        </ul>
      </section>
    </div>
  )
}

