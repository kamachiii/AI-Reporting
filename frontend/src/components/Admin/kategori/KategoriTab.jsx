import { useRef, useState } from 'react';

import { notify } from '../../../utils/notification';
import { pesanGalat } from '../../../utils/pesanGalat';
import useKonfirmasi from '../../../hooks/useKonfirmasi';
import { jumlahHalaman, kunciObjek, semuaBarisDipilih, totalObjekSumber } from '../../../utils/kategoriAkses';
import ResourceError from '../common/ResourceError';
import ModalFrame from '../common/ModalFrame';
import { ringkasSumber } from '../../../utils/sumberKategori';

import KategoriPanduan from './KategoriPanduan';
import KategoriKatalog from './KategoriKatalog';
import KategoriSumberData from './KategoriSumberData';
import KategoriPratinjauAktivasi from './KategoriPratinjauAktivasi';
import KategoriPemetaanPanel from './KategoriPemetaanPanel';
import KategoriTambahModal from './KategoriTambahModal';
import KategoriUbahModal from './KategoriUbahModal';
import { KerangkaKategori } from '../common/KerangkaAdmin';
import useKategori from './useKategori';
import useEditKategori from './useEditKategori';
import useDaftarObjek from './useDaftarObjek';
import useAksiPemetaan from './useAksiPemetaan';
import useAktivasiSumber from './useAktivasiSumber';

export default function KategoriTab() {
  const { tanya, dialog } = useKonfirmasi();
  const layanan = useKategori();
  const { pohon, sumber, memuat, galat, versi, setVersi, muatKategori, muatSumber } = layanan;
  const [sibuk, setSibuk] = useState(false);
  const panelRef = useRef(null);
  const edit = useEditKategori({ pohon, layanan, muatKategori, muatSumber, setSibuk, tanya });
  const daftar = useDaftarObjek({
    sumber, versi, ambilKatalog: layanan.ambilKatalog, ambilObjekTerpetakan: layanan.ambilObjekTerpetakan,
  });
  const aksi = useAksiPemetaan({ daftar, layanan, muatSumber, setVersi, setSibuk, tanya });
  const aktivasi = useAktivasiSumber({ layanan, muatSumber, setVersi, setSibuk, tanya });

  const segarkan = async () => {
    setSibuk(true);
    try {
      await Promise.all([muatSumber(), muatKategori()]);
      setVersi((v) => v + 1);
    } catch (error) {
      notify.error(pesanGalat(error, 'Gagal menyegarkan data.'));
    } finally {
      setSibuk(false);
    }
  };

  if (memuat) return <KerangkaKategori />;
  if (galat) return <ResourceError title="Katalog kategori belum bisa dimuat" description={galat} onRetry={segarkan} busy={sibuk} />;

  const { subTab, katalog, terpetakan, dipilih, sumberAktif, sumberTertahan } = daftar;
  const totalHalaman = jumlahHalaman(subTab === 'katalog' ? katalog?.total : terpetakan?.total);
  const barisKatalog = katalog?.items || [];
  const barisTerpetakan = terpetakan?.items || [];
  const semuaHalamanDipilih = semuaBarisDipilih(barisKatalog, dipilih);

  return (
    <div className="space-y-6" aria-busy={layanan.menyegarkan}>
      <KategoriPanduan totalObjek={totalObjekSumber(sumber)} jumlahKategori={edit.datar.length} jumlahSumber={sumber.length} sumberAktif={ringkasSumber(sumber).aktif} />

      <KategoriKatalog bukaTambah={edit.bukaTambah} segarkan={segarkan} sibuk={sibuk} cariPohon={edit.cariPohon} setCariPohon={edit.setCariPohon} pohonTampil={edit.pohonTampil} pohon={pohon} setUbah={edit.setUbah} hapusKategori={edit.hapusKategori} tambahSub={edit.tambahSub} bisaLihatObjek={sumber.length > 0} lihatObjekKategori={daftar.lihatObjekKategori} />

      <KategoriSumberData sumber={sumber} bukaPemetaan={daftar.bukaPemetaan} sibuk={sibuk} kembalikanKeLama={aktivasi.kembalikanKeLama} mintaAktivasi={aktivasi.mintaAktivasi} />

      <ModalFrame
        open={Boolean(aktivasi.sumberAktivasi && aktivasi.pratinjau)}
        onClose={aktivasi.tutupPratinjau}
        sibuk={sibuk}
        labelId="judul-pratinjau-aktivasi"
        panelClassName="max-w-4xl max-h-[calc(100vh-2rem)] overflow-y-auto rounded-lg"
      >
        {aktivasi.sumberAktivasi && aktivasi.pratinjau && (
          <div className="rounded-lg bg-surface">
            <KategoriPratinjauAktivasi sumberAktivasi={aktivasi.sumberAktivasi} cabangPratinjau={aktivasi.cabangPratinjau} sibuk={sibuk} pratinjau={aktivasi.pratinjau} gantiCabangPratinjau={aktivasi.gantiCabangPratinjau} setPratinjau={aktivasi.setPratinjau} setSumberAktivasi={aktivasi.setSumberAktivasi} setSetujuAktivasi={aktivasi.setSetujuAktivasi} setCabangPratinjau={aktivasi.setCabangPratinjau} setBukaSemuaPratinjau={aktivasi.setBukaSemuaPratinjau} bukaSemuaPratinjau={aktivasi.bukaSemuaPratinjau} unduhPratinjau={aktivasi.unduhPratinjau} setujuAktivasi={aktivasi.setujuAktivasi} ubahMode={aktivasi.ubahMode} />
          </div>
        )}
      </ModalFrame>

      <ModalFrame
        open={Boolean(sumberAktif)}
        onClose={daftar.tutupPemetaan}
        sibuk={sibuk}
        labelId="judul-detail-sumber"
        panelClassName="max-w-6xl max-h-[calc(100vh-2rem)] overflow-y-auto rounded-xl"
      >
        {sumberTertahan && (
          <KategoriPemetaanPanel panelRef={panelRef} sumberAktif={sumberTertahan} sumber={sumber} gantiSumber={daftar.gantiSumber} tutupPemetaan={daftar.tutupPemetaan} setSubTab={daftar.setSubTab} setKategoriFilter={daftar.setKategoriFilter} subTab={subTab} kategoriFilter={daftar.kategoriFilter} cari={daftar.cari} setCari={daftar.setCari} tipe={daftar.tipe} setTipe={daftar.setTipe} hanyaBelum={daftar.hanyaBelum} setHanyaBelum={daftar.setHanyaBelum} pilihSemuaFilter={aksi.pilihSemuaFilter} memilihSemua={aksi.memilihSemua} katalog={katalog} memuatPanel={daftar.memuatPanel} galatPanel={daftar.galatPanel} setVersi={setVersi} semuaHalamanDipilih={semuaHalamanDipilih} setDipilih={daftar.setDipilih} barisKatalog={barisKatalog} kunciObjek={kunciObjek} dipilih={dipilih} cariDebounce={daftar.cariDebounce} barisTerpetakan={barisTerpetakan} sibuk={sibuk} lepas={aksi.lepas} undoLepas={daftar.undoLepas} urungkanLepas={aksi.urungkanLepas} setUndoLepas={daftar.setUndoLepas} tujuan={aksi.tujuan} setTujuan={aksi.setTujuan} datar={edit.datar} petakan={aksi.petakan} terpetakan={terpetakan} offset={daftar.offset} setOffset={daftar.setOffset} totalHalaman={totalHalaman} />
        )}
      </ModalFrame>

      <KategoriTambahModal tambahTerbuka={edit.tambahTerbuka} tutupTambah={edit.tutupTambah} sibuk={sibuk} tambahKategori={edit.tambahKategori} baru={edit.baru} setBaru={edit.setBaru} datar={edit.datar} />
      <KategoriUbahModal ubah={edit.ubah} setUbah={edit.setUbah} sibuk={sibuk} simpanUbah={edit.simpanUbah} />
      {dialog}
    </div>
  );
}
