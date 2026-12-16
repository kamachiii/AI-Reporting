import { useId } from 'react';
import { Code2, FileText, Loader2 } from 'lucide-react';
import ModalFrame from '../common/ModalFrame';
import TombolTutupModal from '../common/TombolTutupModal';

// Modal form tambah/ubah item Global KB.
// Props: open; onClose(); saving (true selama menyimpan: modal tidak bisa ditutup); editingItem (item yang diubah, null
// untuk item baru); values {kind, content, question, sql_example}; onChange(nama, nilai) mengubah satu isian;
// onSubmit(event) menyimpan.
export default function GlobalKbFormModal({ open, onClose, saving, editingItem, values, onChange, onSubmit }) {
  const idDasar = useId();
  const idJenis = `${idDasar}-jenis`;
  const idPertanyaan = `${idDasar}-pertanyaan`;
  const idSql = `${idDasar}-sql`;
  const idIsi = `${idDasar}-isi`;
  return (
    <ModalFrame
      open={open}
      onClose={onClose}
      sibuk={saving}
      labelId="kb-item-judul"
      zClass="z-[60]"
      panelClassName="max-w-lg"
    >
      <div className="relative flex w-full flex-col overflow-hidden rounded-xl border border-hairline bg-surface shadow-xl">
        <div className="px-5 py-3.5 border-b border-hairline flex items-center justify-between bg-surface-soft/50">
          <h3 id="kb-item-judul" className="pr-8 text-sm font-semibold text-ink">
            {editingItem ? `Edit Item Global KB #${editingItem.id}` : 'Tambah Item Global KB Baru'}
          </h3>
          <TombolTutupModal onClick={onClose} disabled={saving} className="absolute right-2 top-1.5" />
        </div>

        <form onSubmit={onSubmit} className="p-5 space-y-4 text-xs">
          {/* Jenis Item */}
          <div>
            <span id={idJenis} className="block font-medium text-ink mb-1">Jenis Item (Kind)</span>
            <div role="group" aria-labelledby={idJenis} className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => onChange('kind', 'text')}
                className={`flex items-center justify-center gap-2 p-2.5 rounded-lg border font-medium transition-colors cursor-pointer ${
                  values.kind === 'text'
                    ? 'border-info-500 bg-info-50/50 text-info-700 ring-1 ring-info-500/20'
                    : 'border-hairline text-muted hover:bg-surface-soft'
                }`}
              >
                <FileText size={15} /> Teks / Aturan Bisnis
              </button>
              <button
                type="button"
                onClick={() => onChange('kind', 'example')}
                className={`flex items-center justify-center gap-2 p-2.5 rounded-lg border font-medium transition-colors cursor-pointer ${
                  values.kind === 'example'
                    ? 'border-positive-500 bg-positive-50/50 text-positive-700 ring-1 ring-positive-500/20'
                    : 'border-hairline text-muted hover:bg-surface-soft'
                }`}
              >
                <Code2 size={15} /> Contoh Q → SQL
              </button>
            </div>
          </div>

          {/* Field jika kind === example */}
          {values.kind === 'example' && (
            <>
              <div>
                <label htmlFor={idPertanyaan} className="block font-medium text-ink mb-1">
                  Pertanyaan Pengguna (Question) <span className="text-danger-500">*</span>
                </label>
                <input
                  id={idPertanyaan}
                  type="text"
                  placeholder="mis. Berapa total omzet dealer bulan ini?"
                  value={values.question}
                  onChange={(e) => onChange('question', e.target.value)}
                  className="w-full px-3 py-2 border border-hairline rounded-md bg-canvas text-xs focus:ring-2 focus:ring-primary/30 outline-none"
                  required
                />
              </div>

              <div>
                <label htmlFor={idSql} className="block font-medium text-ink mb-1">
                  Contoh Query SQL <span className="text-danger-500">*</span>
                </label>
                <textarea
                  id={idSql}
                  rows={4}
                  placeholder="SELECT SUM(total_harga) AS total_omzet FROM penjualan WHERE ..."
                  value={values.sql_example}
                  onChange={(e) => onChange('sql_example', e.target.value)}
                  className="w-full p-2.5 border border-hairline rounded-md bg-inert-950 text-inert-100 font-mono text-[11px] focus:ring-2 focus:ring-primary/30 outline-none"
                  required
                />
              </div>
            </>
          )}

          {/* Content (Deskripsi / Aturan) */}
          <div>
            <label htmlFor={idIsi} className="block font-medium text-ink mb-1">
              {values.kind === 'text' ? 'Isi Teks / Penjelasan Bisnis' : 'Keterangan Tambahan (Content)'}{' '}
              <span className="text-danger-500">*</span>
            </label>
            <textarea
              id={idIsi}
              rows={values.kind === 'text' ? 5 : 2}
              placeholder={
                values.kind === 'text'
                  ? 'Tuliskan aturan bisnis, kamus istilah, atau relasi tabel...'
                  : 'Deskripsi ringkas contoh ini...'
              }
              value={values.content}
              onChange={(e) => onChange('content', e.target.value)}
              className="w-full p-2.5 border border-hairline rounded-md bg-canvas text-xs focus:ring-2 focus:ring-primary/30 outline-none"
              required
            />
          </div>

          {/* Form Footer */}
          <div className="pt-3 border-t border-hairline flex items-center justify-end gap-2">
            <button
              type="button"
              onClick={onClose}
              disabled={saving}
              className="px-3 py-1.5 border border-hairline rounded-md text-muted hover:text-ink font-medium cursor-pointer"
            >
              Batal
            </button>
            <button
              type="submit"
              disabled={saving}
              className="flex items-center gap-1.5 px-4 py-1.5 bg-primary text-on-primary rounded-md hover:bg-primary-active font-medium disabled:opacity-50 cursor-pointer"
            >
              {saving && <Loader2 size={13} className="animate-spin" />}
              {editingItem ? 'Simpan Perubahan' : 'Buat Item'}
            </button>
          </div>
        </form>
      </div>
    </ModalFrame>
  );
}
