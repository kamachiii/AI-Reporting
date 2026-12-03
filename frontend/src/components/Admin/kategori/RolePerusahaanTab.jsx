import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle, Ban, Building2, ChevronDown, ChevronRight, Loader2, MapPin, Plus,
  RefreshCw, Save, Search, Settings2, ShieldCheck, X,
} from 'lucide-react';

import { api } from '../../../services/api';
import { notify } from '../../../utils/notification';
import {
  diffKategori, efektifDenganTolak, formatAngka, gabungScope,
  idUntukSimpan, kategoriEfektif, ratakanPohon,
  samaSet, saringDatar,
} from '../../../utils/kategoriIzin';
import useKonfirmasi from '../../../hooks/useKonfirmasi';
import useTerakhir from '../../../hooks/useTerakhir';
import useTinggiLayar from '../../../hooks/useTinggiLayar';
import ResourceError from '../common/ResourceError';

import ModalFrame from '../common/ModalFrame';
import PemilihData from '../common/PemilihData';
import ColumnChipInput from '../roles/ColumnChipInput';
import { TINGKAT, tingkatAdmin } from '../../../utils/aksesAdmin';

const LABEL_BADGE = 'inline-flex items-center gap-1 rounded-full border border-hairline px-2 py-0.5 text-[11px] font-medium';

function pesanGalat(error, bawaan) {
  return error?.response?.data?.detail || bawaan;
}

export default function RolePerusahaanTab({ user, onNavigationStateChange }) {
  // Setelan role (cakupan cabang pengguna dan kolom yang selalu ditutup)
  // berlaku lintas perusahaan dan hanya admin sistem yang boleh mengubahnya.
  const adminSistem = tingkatAdmin(user) === TINGKAT.SISTEM;
  const { tanya, dialog } = useKonfirmasi();
  // Tinggi layar dipakai untuk membatasi wadah pohon kategori; lihat catatan
  // di wadah itu. Katalognya ratusan baris dan sebelumnya memanjang bebas.
  const tinggiLayar = useTinggiLayar();
  const [perusahaan, setPerusahaan] = useState([]);
  const [company, setCompany] = useState('');
  const [roles, setRoles] = useState([]);
  const [role, setRole] = useState('');
  const [kategori, setKategori] = useState([]);
  const [cabang, setCabang] = useState([]);
  const [branch, setBranch] = useState('');
  const [grant, setGrant] = useState(null);
  // Nomor urut permintaan grant: jawaban lama yang datang terlambat tidak
  // boleh menimpa role yang sedang dipilih.
  const nomorGrant = useRef(0);
  const [dipilih, setDipilih] = useState(() => new Set());
  const [ditolak, setDitolak] = useState(() => new Set());
  const [awal, setAwal] = useState(() => new Set());
  const [awalTolak, setAwalTolak] = useState(() => new Set());
  const [memuat, setMemuat] = useState(true);
  const [memuatGrant, setMemuatGrant] = useState(false);
  const [sibuk, setSibuk] = useState(false);
  const [galat, setGalat] = useState('');
  const [galatGrant, setGalatGrant] = useState('');
  const [konfirmasi, setKonfirmasi] = useState(null);
  // ModalFrame menahan elemennya selama animasi keluar, jadi isinya dirender
  // sekali lagi SESUDAH `setKonfirmasi(null)`. Nilai terakhir ditahan di sini
  // supaya panel memudar dengan isi yang utuh, bukan melempar karena null.
  const tampil = useTerakhir(konfirmasi);
  const [lipat, setLipat] = useState(() => new Set());
  const [form, setForm] = useState({ role: '', label: '', description: '' });
  const [buatTerbuka, setBuatTerbuka] = useState(false);
  const [setelanTerbuka, setSetelanTerbuka] = useState(false);
  const [cakupan, setCakupan] = useState({ allowed_branches_mode: 'own', denied_columns: [] });
  const [cakupanAwal, setCakupanAwal] = useState(null);
  const [memuatSetelan, setMemuatSetelan] = useState(false);
  const [sibukSetelan, setSibukSetelan] = useState(false);
  const [galatSetelan, setGalatSetelan] = useState('');
  // Saringan tampilan pohon. Katalognya ratusan baris dan satu kategori saja
  // bisa berisi 110 sub, jadi mencari dan menyaring "hanya yang diberikan"
  // adalah cara memeriksa satu role tanpa menggulir seluruh katalog.
  const [cari, setCari] = useState('');
  const [hanyaDiberikan, setHanyaDiberikan] = useState(false);

  const datarKategori = useMemo(() => ratakanPohon(kategori), [kategori]);
  // Satu pohon untuk semua kategori. Dulu kolom sensitif dipisah ke blok sendiri
  // karena dianggap lapisan lain; padahal kategorinya juga buatan admin dan
  // memberinya hanya membuka kolom pada tabel yang topiknya sudah diberikan.
  // Pemisahan itu membuat admin melihat dua daftar untuk satu pekerjaan.
  const saringan = useMemo(
    () => ({ kata: cari, hanyaDiberikan, diberikan: dipilih, tertutup: lipat }),
    [cari, hanyaDiberikan, dipilih, lipat],
  );
  const tampilKategori = useMemo(
    () => saringDatar(datarKategori, saringan), [datarKategori, saringan]);
  // Baris yang benar-benar cocok dengan kata kunci (tanpa leluhur yang hanya
  // ikut tampil sebagai konteks). Inilah sasaran aksi massal: mencari "piutang"
  // lalu memberi atau melepas seluruh hasilnya tanpa 110 klik.
  const hasilCari = useMemo(() => {
    const pola = cari.trim().toLowerCase();
    if (!pola) return [];
    return datarKategori.filter(
      (node) => `${node.nama || ''} ${node.kode || ''}`.toLowerCase().includes(pola),
    );
  }, [cari, datarKategori]);
  const roleAktif = roles.find((item) => item.role === role) || null;
  const kotor = !samaSet(dipilih, awal) || !samaSet(ditolak, awalTolak);

  // Tinggi kartu dibatasi dari posisi kartu itu sendiri di layar, bukan dari
  // angka tetap. Sebelumnya wadah daftar memakai `tinggiLayar - 260`; dengan
  // header, dua baris keterangan, baris saringan, dan footer di atas+bawahnya,
  // tombol "Simpan hak kategori" mendarat di y=1021 pada jendela 900 px —
  // aksi utama tidak terlihat tanpa menggulir halaman. Sekarang kartunya
  // kolom flex: daftar yang menggulir, footer menetap di dasar kartu.
  const kartuRef = useRef(null);
  const daftarRef = useRef(null);
  const [batasKartu, setBatasKartu] = useState(
    () => Math.max(420, (typeof window === 'undefined' ? 900 : window.innerHeight) - 420));
  useEffect(() => {
    const hitung = () => {
      const el = kartuRef.current;
      if (!el) return;
      const atas = el.getBoundingClientRect().top + window.scrollY;
      const ruang = Math.round(tinggiLayar - atas - 24);
      // Tinggi bagian tetap kartu (judul, keterangan, saringan, footer) diukur,
      // bukan ditebak. Kalau ruang layar lebih kecil daripada kebutuhan itu,
      // daftar dulu yang dikorbankan sampai tingginya 0 dan kategorinya hilang
      // sama sekali (terjadi pada jendela 1209x645: daftar tinggal 16 px).
      // Karena itu batas kartu tidak boleh lebih pendek dari bagian tetap + 240.
      const daftar = daftarRef.current;
      const tetap = daftar
        ? Math.round(el.getBoundingClientRect().height - daftar.getBoundingClientRect().height)
        : 0;
      setBatasKartu(Math.max(380, ruang, tetap + 240));
    };
    hitung();
    window.addEventListener('resize', hitung);
    return () => window.removeEventListener('resize', hitung);
    // `memuat` ikut jadi dependensi: saat komponen pertama kali dirender ia
    // masih menampilkan keadaan "memuat", jadi kartunya belum ada di DOM dan
    // pengukuran pertama tidak mengenai apa pun.
  }, [tinggiLayar, memuat, memuatGrant, perusahaan.length, branch]);

  // Lapor ke penjaga navigasi panel. Penjaga di dalam layar ini hanya menahan
  // ganti role/cakupan; klik menu samping melepas komponennya tanpa bertanya.
  useEffect(() => {
    if (!onNavigationStateChange) return;
    onNavigationStateChange({ dirty: kotor, busy: sibuk });
  }, [kotor, sibuk, onNavigationStateChange]);

  // Peta id -> seluruh id subtree (diri sendiri + turunan) untuk tri-state.
  const petaTurunan = useMemo(() => {
    const peta = new Map();
    const jalan = (node) => {
      const ids = [node.id];
      for (const anak of node.children || []) ids.push(...jalan(anak));
      peta.set(node.id, ids);
      return ids;
    };
    (kategori || []).forEach(jalan);
    return peta;
  }, [kategori]);

  const jumlahTurunan = useCallback((node) => (
    ((petaTurunan.get(node.id) || []).length - 1)
  ), [petaTurunan]);

  const jumlahTerpilih = useCallback((node) => {
    const ids = petaTurunan.get(node.id) || [node.id];
    return ids.filter((id) => dipilih.has(id)).length;
  }, [dipilih, petaTurunan]);

  const statusNode = useCallback((node) => {
    const ids = petaTurunan.get(node.id) || [node.id];
    const terpilih = ids.filter((id) => dipilih.has(id)).length;
    if (terpilih === ids.length) return 'penuh';
    return terpilih > 0 ? 'sebagian' : 'kosong';
  }, [dipilih, petaTurunan]);

  const efektif = useMemo(() => kategoriEfektif(kategori, dipilih), [kategori, dipilih]);
  const simpanIds = useMemo(() => idUntukSimpan(kategori, dipilih), [kategori, dipilih]);

  // Efek gabungan untuk cabang terpilih: hak cabang ditambahkan di atas hak
  // semua cabang, lalu kategori yang dicabut di cabang itu ditutup.
  const efektifCabang = useMemo(() => {
    const tolak = branch ? kategoriEfektif(kategori, ditolak) : new Set();
    if (!branch) return efektif;
    const khusus = new Set([...((grant?.per_cabang?.[branch] || {}).izin || [])]);
    return efektifDenganTolak(kategori, gabungScope(efektif, kategoriEfektif(kategori, khusus)), tolak);
  }, [branch, ditolak, efektif, grant, kategori]);

  // Satu angka, bukan dua lapisan: sekarang kolom sensitif tampil di pohon yang
  // sama, jadi memisahkan hitungannya hanya akan membuat badge dan footer
  // menjumlah dua daftar yang di layar sudah menyatu.
  const totalEfektif = branch ? efektifCabang.size : efektif.size;
  // Angka di layar untuk role yang sedang dibuka. Badge daftar memakainya
  // supaya tidak ada dua angka berbeda untuk hal yang sama: badge menghitung
  // yang tersimpan, footer menghitung yang di layar.
  const totalDipilih = useMemo(
    () => kategoriEfektif(kategori, dipilih).size,
    [kategori, dipilih],
  );

  const muatPerusahaan = useCallback(async () => {
    const data = await api.getPerusahaanRingkasan();
    const items = Array.isArray(data?.items) ? data.items : [];
    setPerusahaan(items);
    setCompany((sekarang) => (items.some((i) => i.code === sekarang) ? sekarang : items[0]?.code || ''));
  }, []);

  const muatRoles = useCallback(async (kode) => {
    if (!kode) return;
    const data = await api.getPerusahaanRoles(kode);
    const items = Array.isArray(data?.items) ? data.items : [];
    setRoles(items);
    setRole((sekarang) => (items.some((i) => i.role === sekarang) ? sekarang : items[0]?.role || ''));
  }, []);

  const muatKatalog = useCallback(async () => {
    const data = await api.getKatalogKategori();
    setKategori(Array.isArray(data?.items) ? data.items : []);
  }, []);

  const muatCabang = useCallback(async (kode) => {
    if (!kode) return;
    const data = await api.getPerusahaanCabang(kode);
    setCabang(Array.isArray(data?.items) ? data.items : []);
    setBranch('');
  }, []);

  const muatGrant = useCallback(async (kode, namaRole) => {
    if (!kode || !namaRole) return;
    // Grant milik role sebelumnya tidak boleh dipakai untuk role baru: angka
    // "efektif" akan menampilkan milik role lama selama permintaan berjalan.
    // Permintaan yang datang belakangan juga harus menang, supaya klik cepat
    // antar-role tidak ditimpa jawaban yang lebih lambat.
    const urut = (nomorGrant.current += 1);
    setGrant(null);
    setMemuatGrant(true);
    setGalatGrant('');
    try {
      const hasil = await api.getRoleKategori(namaRole, kode);
      if (nomorGrant.current === urut) setGrant(hasil);
    } catch (error) {
      if (nomorGrant.current === urut) {
        setGalatGrant(pesanGalat(error, 'Pemberian kategori gagal dimuat.'));
      }
    } finally {
      if (nomorGrant.current === urut) setMemuatGrant(false);
    }
  }, []);

  useEffect(() => {
    let batal = false;
    (async () => {
      setMemuat(true);
      setGalat('');
      try {
        await Promise.all([muatPerusahaan(), muatKatalog()]);
      } catch (error) {
        if (!batal) setGalat(pesanGalat(error, 'Data perusahaan gagal dimuat.'));
      } finally {
        if (!batal) setMemuat(false);
      }
    })();
    return () => { batal = true; };
  }, [muatPerusahaan, muatKatalog]);

  useEffect(() => {
    if (!company) return;
    Promise.all([muatRoles(company), muatCabang(company)]).catch((error) => {
      setGalat(pesanGalat(error, 'Role perusahaan gagal dimuat.'));
    });
  }, [company, muatRoles, muatCabang]);

  useEffect(() => {
    muatGrant(company, role);
  }, [company, role, muatGrant]);

  // Muat pilihan dari server lalu kembangkan warisan: menyimpan induk berarti
  // seluruh turunannya efektif, jadi tampilan harus mencentang turunannya juga.
  useEffect(() => {
    if (!grant || !kategori.length) return;
    // Dukung bentuk baru {izin, tolak}; bentuk lama berupa array = izin.
    const scope = branch
      ? (grant?.per_cabang?.[branch] || {})
      : (grant?.semua_cabang || {});
    const izin = Array.isArray(scope) ? scope : (scope.izin || []);
    const tolak = Array.isArray(scope) ? [] : (scope.tolak || []);
    const setIzin = kategoriEfektif(kategori, new Set(izin));
    const setTolak = branch ? kategoriEfektif(kategori, new Set(tolak)) : new Set();
    setDipilih(setIzin);
    setAwal(new Set(setIzin));
    setDitolak(setTolak);
    setAwalTolak(new Set(setTolak));
    // Lipatan awal: kategori tingkat atas yang belum seluruh turunannya
    // terpilih dimulai tertutup. Katalognya ratusan baris — membuka semuanya
    // membuat panel setinggi ribuan piksel, dan yang perlu diperiksa admin
    // justru yang belum lengkap.
    setLipat(() => {
      const tutup = new Set();
      for (const node of kategori || []) {
        if (!(node.children || []).length) continue;
        const ids = petaTurunan.get(node.id) || [node.id];
        if (!ids.every((id) => setIzin.has(id))) tutup.add(node.id);
      }
      return tutup;
    });
  }, [grant, branch, kategori, petaTurunan]);

  const pindahScope = async (aksi) => {
    if (kotor) {
      const ya = await tanya({
        judul: 'Perubahan belum disimpan',
        pesan: 'Perubahan kategori pada role ini belum disimpan.'
          + ' Pindah ke tampilan lain dan buang perubahan tersebut?',
        teksYa: 'Buang perubahan',
      });
      if (!ya) return;
    }
    aksi();
  };

  const toggleNode = (node) => {
    const ids = petaTurunan.get(node.id) || [node.id];
    const penuh = ids.every((id) => dipilih.has(id));
    setDipilih((prev) => {
      const next = new Set(prev);
      for (const id of ids) {
        if (penuh) next.delete(id); else next.add(id);
      }
      return next;
    });
  };

  // Cabut hanya untuk cabang: menutup kategori (dan turunannya) di cabang ini
  // walaupun perusahaan memberikannya.
  const toggleTolak = (node) => {
    const ids = petaTurunan.get(node.id) || [node.id];
    const sudah = ids.every((id) => ditolak.has(id));
    setDitolak((prev) => {
      const next = new Set(prev);
      for (const id of ids) {
        if (sudah) next.delete(id); else next.add(id);
      }
      return next;
    });
    if (!sudah) {
      setDipilih((prev) => {
        const next = new Set(prev);
        for (const id of ids) next.delete(id);
        return next;
      });
    }
  };

  const toggleLipat = (node) => setLipat((prev) => {
    const next = new Set(prev);
    if (next.has(node.id)) next.delete(node.id); else next.add(node.id);
    return next;
  });

  // Aksi massal atas hasil pencarian. Klik checkbox induk sudah memberi seluruh
  // subtree-nya, tetapi tidak menolong saat yang dicari justru baris yang
  // tersebar di banyak induk (mis. semua view "piutang" di 110 baris `view`):
  // tanpa ini, memberi enam baris berarti enam klik dan mencari posisinya.
  const idsSubtree = (node) => petaTurunan.get(node.id) || [node.id];

  const pilihSemuaHasil = () => {
    if (!hasilCari.length) return;
    setDipilih((prev) => {
      const next = new Set(prev);
      for (const node of hasilCari) for (const id of idsSubtree(node)) next.add(id);
      return next;
    });
  };

  const kosongkanHasil = async () => {
    if (!hasilCari.length) return;
    const ya = await tanya({
      judul: 'Kosongkan hasil pencarian?',
      pesan: `${formatAngka(hasilCari.length)} kategori yang cocok akan dilepas beserta`
        + ' turunannya. Perubahan baru berlaku setelah Anda menekan Simpan hak kategori.',
      teksYa: 'Kosongkan',
    });
    if (!ya) return;
    setDipilih((prev) => {
      const next = new Set(prev);
      for (const node of hasilCari) for (const id of idsSubtree(node)) next.delete(id);
      return next;
    });
  };

  const bukaSetelan = async () => {
    if (!role) return;
    setSetelanTerbuka(true);
    setMemuatSetelan(true);
    setGalatSetelan('');
    try {
      const data = await api.getRoleCakupan(role);
      const isi = {
        allowed_branches_mode: data?.allowed_branches_mode === 'all' ? 'all' : 'own',
        denied_columns: Array.isArray(data?.denied_columns) ? data.denied_columns : [],
      };
      setCakupan(isi);
      setCakupanAwal(isi);
    } catch (error) {
      setGalatSetelan(pesanGalat(error, 'Setelan role gagal dimuat.'));
    } finally {
      setMemuatSetelan(false);
    }
  };

  const simpanSetelan = async () => {
    if (!role) return;
    setSibukSetelan(true);
    try {
      await api.updateRoleCakupan(role, cakupan);
      setCakupanAwal(cakupan);
      notify.success('Setelan role tersimpan.');
      setSetelanTerbuka(false);
    } catch (error) {
      notify.error(pesanGalat(error, 'Setelan role gagal disimpan.'));
    } finally {
      setSibukSetelan(false);
    }
  };

  const mintaSimpan = () => {
    if (!company || !role || !kotor) return;
    const tolakIds = branch ? idUntukSimpan(kategori, ditolak) : [];
    setKonfirmasi({
      scope: branch ? `cabang ${branch}` : 'semua cabang',
      diff: diffKategori(kategori, new Set(idUntukSimpan(kategori, awal)), new Set(simpanIds)),
      diffTolak: diffKategori(kategori, new Set(branch ? idUntukSimpan(kategori, awalTolak) : []), new Set(tolakIds)),
      efektifAwal: efektifCabang.size,
      efektifBaru: branch
        ? efektifDenganTolak(kategori, gabungScope(efektif, kategoriEfektif(kategori, new Set(simpanIds))), kategoriEfektif(kategori, ditolak)).size
        : efektif.size,
      ids: simpanIds,
      tolakIds,
    });
  };

  const simpan = async () => {
    if (!konfirmasi) return;
    setSibuk(true);
    try {
      const hasil = await api.setRoleKategori(role, {
        company_code: company,
        branch_code: branch || null,
        izin_ids: konfirmasi.ids,
        tolak_ids: konfirmasi.tolakIds,
      });
      setKonfirmasi(null);
      await Promise.all([muatGrant(company, role), muatRoles(company)]);
      notify.success('Hak kategori role disimpan.');
      for (const pesan of hasil?.peringatan || []) notify.warning(pesan, { duration: 6000 });
    } catch (error) {
      notify.error(pesanGalat(error, 'Hak kategori gagal disimpan.'));
    } finally {
      setSibuk(false);
    }
  };

  const buatRole = async (event) => {
    event.preventDefault();
    if (!form.role.trim() || !form.label.trim()) return;
    setSibuk(true);
    try {
      const hasil = await api.buatRolePerusahaan({
        company_code: company,
        role: form.role.trim(),
        label: form.label.trim(),
        description: form.description.trim(),
      });
      setForm({ role: '', label: '', description: '' });
      setBuatTerbuka(false);
      await muatRoles(company);
      if (hasil?.role) setRole(hasil.role);
      notify.success('Role perusahaan dibuat.');
    } catch (error) {
      notify.error(pesanGalat(error, 'Role gagal dibuat.'));
    } finally {
      setSibuk(false);
    }
  };

  const renderKategoriNode = (node) => {
          const turunan = jumlahTurunan(node);
          const punyaAnak = (node.children || []).length > 0;
          const status = statusNode(node);
          const terbuka = !lipat.has(node.id);
          return (
            <div key={node.id}>
              <div className={`flex items-center gap-2 py-1 text-sm ${ditolak.has(node.id) ? 'rounded bg-error/5' : ''}`} style={{ paddingLeft: node.depth * 18 }}>
                <button
                  type="button"
                  onClick={() => toggleLipat(node)}
                  disabled={!punyaAnak}
                  aria-label={punyaAnak ? (terbuka ? 'Tutup sub-kategori' : 'Buka sub-kategori') : 'Tanpa sub-kategori'}
                  aria-expanded={punyaAnak ? terbuka : undefined}
                  className="flex h-5 w-5 items-center justify-center rounded text-muted disabled:opacity-25 hover:bg-surface-soft"
                >
                  {punyaAnak ? (terbuka ? <ChevronDown size={13} /> : <ChevronRight size={13} />) : <span className="h-1 w-1 rounded-full bg-hairline" />}
                </button>
                <label className="flex min-w-0 flex-1 items-center gap-2">
                  <input
                    type="checkbox"
                    checked={status === 'penuh'}
                    ref={(el) => { if (el) el.indeterminate = status === 'sebagian'; }}
                    onChange={() => toggleNode(node)}
                    aria-label={`${node.nama}${status === 'sebagian' ? ' (sebagian)' : ''}`}
                  />
                  <span className={status === 'sebagian' ? 'text-ink/70' : 'text-ink'}>{node.nama}</span>
                  <span className="font-mono text-[11px] text-muted">{node.kode}</span>
                  {ditolak.has(node.id) && (
                    <span className="rounded-full border border-error/40 bg-error/5 px-2 py-0.5 text-[11px] font-medium text-error">dicabut</span>
                  )}
                  {turunan > 0 && (
                    <span className="ml-auto text-[11px] text-muted" title={`${turunan} sub-kategori ikut bila induk dicentang`}>
                      {status === 'sebagian'
                        ? `${formatAngka(jumlahTerpilih(node))} dari ${formatAngka(turunan + 1)}`
                        : `+${formatAngka(turunan)} sub`}
                    </span>
                  )}
                </label>
                {branch && (
                  <button
                    type="button"
                    onClick={() => toggleTolak(node)}
                    aria-pressed={ditolak.has(node.id)}
                    aria-label={`${ditolak.has(node.id) ? 'Batalkan pencabutan' : 'Cabut'} ${node.nama} di cabang ${branch}`}
                    title={ditolak.has(node.id)
                      ? 'Batalkan pencabutan kategori ini di cabang terpilih'
                      : 'Cabut kategori ini (dan turunannya) di cabang terpilih'}
                    className={`shrink-0 rounded p-1 ${ditolak.has(node.id) ? 'text-error hover:bg-error/10' : 'text-muted hover:bg-surface-soft hover:text-error'}`}
                  >
                    <Ban size={13} />
                  </button>
                )}
              </div>
              {!terbuka && punyaAnak && (
                <p className="pb-1 text-[11px] italic text-muted" style={{ paddingLeft: node.depth * 18 + 44 }}>
                  {ditolak.has(node.id)
                    ? 'Dicabut di cabang ini beserta turunannya.'
                    : status === 'penuh' ? 'Seluruh sub-kategori diberikan.' : `${status === 'sebagian' ? 'Sebagian' : 'Tidak ada'} sub-kategori dipilih.`}
                </p>
              )}
            </div>
          );
  };

  if (memuat) return <div className="flex items-center gap-2 text-sm text-muted"><Loader2 size={16} className="animate-spin" /> Memuat data perusahaan…</div>;
  if (galat) return <ResourceError title="Panel perusahaan belum bisa dimuat" description={galat} onRetry={() => { setGalat(''); muatPerusahaan(); muatKatalog(); }} busy={sibuk} />;

  if (!perusahaan.length) {
    return <p className="rounded-lg border border-hairline p-4 text-sm text-muted">Akun ini belum ditugaskan sebagai admin perusahaan mana pun.</p>;
  }

  const cabangKhusus = Object.entries(grant?.per_cabang || {});

  return (
    <div className="space-y-6">
      <section className="flex flex-wrap items-center gap-3 rounded-lg border border-hairline p-4">
        <span className="text-xs text-muted">Perusahaan</span>
        <PemilihData
          label="Perusahaan"
          judul="Pilih perusahaan"
          nilai={company}
          pilihan={perusahaan.map((item) => ({ value: item.code, label: item.name, hint: item.code }))}
          onPilih={(nilai) => pindahScope(() => setCompany(nilai))}
          cariPlaceholder="Cari nama atau kode perusahaan"
          ikon={Building2}
          cadangan="Pilih perusahaan…"
        />
        <span className={`${LABEL_BADGE} border-hairline text-muted`}>{roles.length} role · {cabang.length} cabang</span>
        {/* Aksi halaman dikumpulkan di kanan header ini: Segarkan dan Buat role.
            Sebelumnya "Buat role lokal" menempel di bawah daftar role, jauh dari
            aksi lain, dan terlihat sebagai bagian dari daftar. */}
        <div className="ml-auto flex items-center gap-2">
          <button type="button" onClick={() => setBuatTerbuka(true)} className="inline-flex items-center gap-2 rounded-md bg-primary px-3 py-2 text-xs font-semibold text-on-primary">
            <Plus size={13} /> Buat role
          </button>
          <button type="button" onClick={() => { muatRoles(company); muatCabang(company); muatKatalog(); muatGrant(company, role); }} disabled={sibuk} className="inline-flex items-center gap-2 rounded-md border border-hairline px-3 py-2 text-xs hover:bg-surface-soft disabled:opacity-50">
            <RefreshCw size={13} className={sibuk ? 'animate-spin' : ''} /> Segarkan
          </button>
        </div>
      </section>

      <div className="grid gap-4 lg:grid-cols-2 lg:items-stretch">
        <section className="flex min-h-0 flex-col rounded-lg border border-hairline" style={batasKartu ? { maxHeight: batasKartu } : undefined}>
          <header className="border-b border-hairline px-4 py-3">
            <h3 className="text-sm font-semibold text-ink">Role perusahaan</h3>
            <p className="text-xs text-muted">Role platform bisa dipakai bersama; role lokal hanya milik perusahaan ini.</p>
          </header>
          <ul className="min-h-0 flex-1 divide-y divide-hairline overflow-y-auto overscroll-contain">
            {roles.map((item) => {
              const grants = item.kategori || {};
              const perCabang = Object.keys(grants.per_cabang || {}).length;
              // Angka badge memakai aturan yang sama dengan footer: dihitung
              // dari himpunan EFEKTIF (induk mencakup turunannya) supaya badge
              // dan footer tidak pernah berbeda jenis.
              const izinMentah = ((grants.semua_cabang || {}).izin || []).length;
              const izinEfektifSet = kategoriEfektif(kategori, new Set((grants.semua_cabang || {}).izin || []));
              const jumlahRole = izinEfektifSet.size;
              const aktif = role === item.role;
              // Role yang sedang dibuka dan punya perubahan belum disimpan
              // menampilkan dua angka: tersimpan -> di layar. Tanpa itu badge
              // tetap "23" sementara footer sudah "25", dan itu terlihat
              // seperti salah hitung padahal bedanya adalah belum disimpan.
              const belumDisimpan = aktif && kotor && !branch;
              const jumlahBadge = belumDisimpan ? totalDipilih : jumlahRole;
              return (
                <li key={item.role}>
                  <button
                    type="button"
                    onClick={() => pindahScope(() => setRole(item.role))}
                    aria-current={aktif ? 'true' : undefined}
                    className={`flex w-full flex-wrap items-center gap-2 border-l-2 py-2.5 pl-3.5 pr-4 text-left text-sm hover:bg-surface-soft ${aktif ? 'border-primary bg-primary/10' : 'border-transparent'}`}
                  >
                    <span className="min-w-0 flex-1">
                      <span className={`block truncate text-ink ${aktif ? 'font-semibold' : 'font-medium'}`}>{item.label}</span>
                      <span className="font-mono text-[11px] text-muted">{item.role}{item.company_code ? ` · ${item.company_code}` : ''}</span>
                    </span>
                    <span
                      className={`${LABEL_BADGE} ${belumDisimpan ? 'border-warning/40 bg-warning/5 text-warning' : 'border-hairline text-muted'}`}
                      title={belumDisimpan
                        ? `${formatAngka(jumlahRole)} kategori tersimpan; di layar ${formatAngka(totalDipilih)} kategori — belum disimpan`
                        : `${formatAngka(jumlahRole)} kategori efektif berlaku di semua cabang, berasal dari ${formatAngka(izinMentah)} pilihan tersimpan (induk mencakup turunannya)`}
                    >
                      {belumDisimpan && `${formatAngka(jumlahRole)} → `}
                      {formatAngka(jumlahBadge)} kategori
                    </span>
                    {perCabang > 0 && <span className={`${LABEL_BADGE} border-primary/30 bg-primary/5 text-primary`}>{perCabang} cabang khusus</span>}
                  </button>
                </li>
              );
            })}
            {roles.length === 0 && <li className="px-4 py-6 text-center text-sm text-muted">Belum ada role.</li>}
          </ul>
        </section>

        <section ref={kartuRef} className="flex min-h-0 flex-col rounded-lg border border-hairline" style={batasKartu ? { maxHeight: batasKartu } : undefined}>
          <header className="flex flex-col gap-3 border-b border-hairline px-4 py-3">
            <div className="min-w-0">
              <h3 className="wrap-break-word text-sm font-semibold text-ink">Hak kategori · {roleAktif?.label || role || '—'}</h3>
              <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs text-muted">
                <span>Centang kategori untuk membuka datanya.</span>
                <details className="relative">
                  <summary
                    aria-label="Aturan hak kategori"
                    className="flex h-4 w-4 cursor-pointer list-none items-center justify-center rounded-full border border-hairline text-[10px] font-semibold text-muted hover:bg-surface-soft"
                  >
                    ?
                  </summary>
                  <div className="absolute right-0 z-30 mt-2 w-72 space-y-1.5 rounded-lg border border-hairline bg-surface p-3 text-[11px] leading-relaxed text-muted shadow-lg">
                    <p>Induk yang dicentang memberi seluruh sub-kategorinya.</p>
                    <p>Kategori membuka tabel beserta kolomnya, termasuk kolom sensitif.</p>
                    <p>Hak &quot;semua cabang&quot; berlaku di semua cabang; pencabutan per cabang selalu menang.</p>
                  </div>
                </details>
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-2">
            {adminSistem && role && (
              <button
                type="button"
                onClick={bukaSetelan}
                title="Cakupan cabang pengguna dan kolom yang selalu ditutup"
                className="inline-flex items-center gap-1.5 rounded-md border border-hairline px-2.5 py-1.5 text-xs text-body hover:bg-surface-soft"
              >
                <Settings2 size={13} aria-hidden="true" /> Setelan role
              </button>
            )}
            <div className="flex items-center gap-2">
            <span className="text-xs text-muted">Cakupan</span>
            <PemilihData
              label="Cakupan"
              judul="Pilih cakupan hak kategori"
              nilai={branch}
              cadangan="Semua cabang"
              ikon={MapPin}
              pilihan={[
                { value: '', label: 'Semua cabang', keterangan: 'berlaku di semua cabang' },
                ...cabang.map((item) => ({ value: item.code, label: item.name, hint: item.code })),
              ]}
              onPilih={(nilai) => pindahScope(() => setBranch(nilai))}
              cariPlaceholder="Cari nama atau kode cabang"
              kelasTombol="text-xs"
            />
            </div>
            </div>
          </header>

          {(branch || cabangKhusus.length > 0) && (
          <div className="flex flex-wrap items-center gap-2 border-b border-hairline bg-surface-soft/60 px-4 py-2 text-[11px] text-muted">
            <ShieldCheck size={13} />
            {branch && (
              <span>
                Hak cabang {branch} menimpa hak semua cabang. Tombol cabut menutup kategori di cabang ini.
              </span>
            )}
            {branch && <span className={`${LABEL_BADGE} border-hairline bg-surface text-muted`}>efektif di cabang ini {formatAngka(totalEfektif)} kategori</span>}
            {!branch && cabangKhusus.length > 0 && (
              <span className={`${LABEL_BADGE} border-warning/40 bg-surface text-warning`} title="Cabang berikut tetap mendapat tambahan haknya sendiri">
                {cabangKhusus.length} cabang punya tambahan
              </span>
            )}
          </div>
          )}

          {/* Penyaring tampilan. Katalognya ratusan baris dan satu kategori
              bisa berisi 110 sub, jadi memeriksa satu role tidak lagi berarti
              menggulir seluruh katalog. */}
          <div className="flex flex-wrap items-center gap-2 border-b border-hairline bg-surface px-4 py-2">
            <div className="relative min-w-48 flex-1">
              <Search size={13} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-muted" aria-hidden="true" />
              <input
                type="search"
                value={cari}
                onChange={(e) => setCari(e.target.value)}
                placeholder="Cari nama atau kode kategori"
                aria-label="Cari kategori"
                className="w-full rounded-md border border-hairline py-1.5 pl-8 pr-8 text-xs text-ink"
              />
              {cari && (
                <button
                  type="button"
                  onClick={() => setCari('')}
                  aria-label="Kosongkan pencarian"
                  className="absolute right-1.5 top-1/2 -translate-y-1/2 rounded p-1 text-muted hover:bg-surface-soft"
                >
                  <X size={12} />
                </button>
              )}
            </div>
            <button
              type="button"
              onClick={() => setHanyaDiberikan((sekarang) => !sekarang)}
              aria-pressed={hanyaDiberikan}
              title="Tampilkan hanya baris yang berlaku untuk role ini"
              className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-xs ${hanyaDiberikan ? 'border-primary/40 bg-primary/5 text-primary' : 'border-hairline text-muted hover:bg-surface-soft'}`}
            >
              Hanya yang diberikan
              <span className="tabular-nums">{formatAngka(dipilih.size)}</span>
            </button>
            {(cari || hanyaDiberikan) && (
              <span className="text-[11px] text-muted">
                {formatAngka(tampilKategori.length)} dari {formatAngka(datarKategori.length)} baris
              </span>
            )}
            {hasilCari.length > 0 && (
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={pilihSemuaHasil}
                  title={`Beri ${formatAngka(hasilCari.length)} kategori yang cocok beserta turunannya`}
                  className="rounded-md border border-primary/40 bg-primary/5 px-2.5 py-1.5 text-xs font-medium text-primary hover:bg-primary/10"
                >
                  Pilih semua hasil
                </button>
                <button
                  type="button"
                  onClick={kosongkanHasil}
                  title={`Lepas ${formatAngka(hasilCari.length)} kategori yang cocok beserta turunannya`}
                  className="rounded-md border border-hairline px-2.5 py-1.5 text-xs text-muted hover:bg-surface-soft"
                >
                  Kosongkan hasil
                </button>
              </div>
            )}
          </div>

          {galatGrant && (
            <div className="mx-4 mt-3 flex flex-wrap items-center justify-between gap-2 rounded-md border border-error/30 bg-error/5 px-3 py-2 text-xs text-error">
              <span>{galatGrant}</span>
              <button type="button" onClick={() => muatGrant(company, role)} className="rounded border border-error/30 px-2 py-1 hover:bg-surface">Coba lagi</button>
            </div>
          )}

          <div
            ref={daftarRef}
            className={`min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 py-2 transition-opacity ${memuatGrant ? 'opacity-60' : ''}`}
          >
            {memuatGrant && <p className="flex items-center gap-2 py-2 text-xs text-muted"><Loader2 size={13} className="animate-spin" /> Memuat hak kategori…</p>}
            {tampilKategori.map(renderKategoriNode)}
            {tampilKategori.length === 0 && datarKategori.length > 0 && (
              <p className="py-4 text-xs text-muted">
                Tidak ada baris yang cocok dengan saringan. Kosongkan pencarian atau matikan
                “Hanya yang diberikan”.
              </p>
            )}
            {datarKategori.length === 0 && <p className="py-6 text-center text-sm text-muted">Katalog kategori masih kosong. Hubungi admin sistem.</p>}
          </div>

          <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-hairline px-4 py-3">
            <span className="flex flex-wrap items-center gap-2 text-xs text-muted">
              <ShieldCheck size={13} />
              <span>{memuatGrant
                ? 'memuat hak kategori…'
                : `${formatAngka(totalEfektif)} kategori`}
                {!memuatGrant && ` · ${branch ? `cabang ${branch}` : 'semua cabang'}`}</span>
              {kotor && <span className={`${LABEL_BADGE} border-warning/40 bg-warning/5 text-warning`}>belum disimpan</span>}
            </span>
            <div className="flex items-center gap-2">
              {kotor && (
                <button type="button" onClick={() => { setDipilih(new Set(awal)); setDitolak(new Set(awalTolak)); }} className="rounded-md border border-hairline px-3 py-2 text-xs hover:bg-surface-soft">Batalkan perubahan</button>
              )}
              <button type="button" onClick={mintaSimpan} disabled={sibuk || !role || !kotor} className={`inline-flex items-center gap-2 rounded-md px-3 py-2 text-xs font-semibold ${sibuk || !role || !kotor ? 'cursor-not-allowed border border-hairline bg-surface-soft text-muted' : 'bg-primary text-on-primary hover:bg-primary/90'}`}>
                <Save size={13} /> Simpan hak kategori
              </button>
            </div>
          </footer>
        </section>
      </div>

      <ModalFrame
        open={Boolean(konfirmasi)}
        onClose={() => setKonfirmasi(null)}
        sibuk={sibuk}
        labelId="judul-simpan-hak"
        panelClassName="max-w-lg"
      >
        {/* Isi modal dirender sebagai prop, jadi React mengevaluasinya LEBIH
            DULU daripada ModalFrame sempat mengembalikan null. Tanpa penjaga
            ini, `tampil.scope` melempar begitu state konfirmasi kosong dan
            seluruh tab jatuh ke layar galat. `tampil` sendiri menahan nilai
            terakhir supaya panel memudar dengan isi yang utuh. */}
        {tampil && (
        <div className="w-full rounded-lg bg-surface p-4 shadow-lg">
          <h3 id="judul-simpan-hak" className="text-sm font-semibold text-ink">Konfirmasi perubahan hak kategori</h3>
            <p className="mt-1 text-xs text-muted">
              Role <span className="font-mono">{role}</span> · {company} · {tampil.scope}.
              {' '}Menyimpan akan MENGGANTI seluruh hak pada cakupan ini.
            </p>

            <div className="mt-3 grid grid-cols-3 gap-2 text-center">
              {[
                ['efektif awal', tampil.efektifAwal, 'text-muted'],
                ['efektif baru', tampil.efektifBaru, 'text-ink'],
                ['dikirim', tampil.ids.length, 'text-muted'],
              ].map(([label, nilai, warna]) => (
                <div key={label} className="rounded-md border border-hairline px-2 py-2">
                  <p className={`text-sm font-semibold tabular-nums ${warna}`}>{formatAngka(nilai)}</p>
                  <p className="text-[11px] text-muted">{label}</p>
                </div>
              ))}
            </div>

            <div className="mt-3 grid gap-2 sm:grid-cols-2">
              <div className="rounded-md border border-success/30 bg-success/5 p-2">
                <p className="text-[11px] font-semibold text-success">Ditambah ({tampil.diff.tambah.length})</p>
                <ul className="mt-1 space-y-0.5 text-[11px] text-ink">
                  {tampil.diff.tambah.slice(0, 8).map((item) => <li key={item.id}>{item.nama}</li>)}
                  {tampil.diff.tambah.length > 8 && <li className="text-muted">…dan {tampil.diff.tambah.length - 8} lainnya</li>}
                  {!tampil.diff.tambah.length && <li className="text-muted">—</li>}
                </ul>
              </div>
              <div className="rounded-md border border-error/30 bg-error/5 p-2">
                <p className="text-[11px] font-semibold text-error">Dicabut ({tampil.diff.kurang.length})</p>
                <ul className="mt-1 space-y-0.5 text-[11px] text-ink">
                  {tampil.diff.kurang.slice(0, 8).map((item) => <li key={item.id}>{item.nama}</li>)}
                  {tampil.diff.kurang.length > 8 && <li className="text-muted">…dan {tampil.diff.kurang.length - 8} lainnya</li>}
                  {!tampil.diff.kurang.length && <li className="text-muted">—</li>}
                </ul>
              </div>
            </div>

            {tampil.tolakIds?.length > 0 && (
              <div className="mt-2 rounded-md border border-error/30 bg-error/5 p-2">
                <p className="text-[11px] font-semibold text-error">Dicabut di cabang ini ({tampil.tolakIds.length})</p>
                <ul className="mt-1 space-y-0.5 text-[11px] text-ink">
                  {tampil.diffTolak.tambah.slice(0, 8).map((item) => <li key={item.id}>{item.nama}</li>)}
                  {tampil.diffTolak.tambah.length > 8 && <li className="text-muted">...dan {tampil.diffTolak.tambah.length - 8} lainnya</li>}
                </ul>
                <p className="mt-1 text-[11px] text-muted">Pencabutan menang atas hak perusahaan: kategori ini tertutup untuk cabang {branch}, cabang lain tidak berubah.</p>
              </div>
            )}

            {tampil.efektifBaru === 0 && (
              <p className="mt-2 flex items-start gap-2 rounded-md border border-error/30 bg-error/5 px-3 py-2 text-xs text-error">
                <AlertTriangle size={14} className="mt-0.5 shrink-0" />
                Semua kategori dicabut. Bila sumber sudah memakai mode kategori, role ini kehilangan seluruh akses data.
              </p>
            )}
            {!branch && cabangKhusus.length > 0 && tampil.diff.kurang.length > 0 && (
              <p className="mt-2 rounded-md border border-warning/40 bg-warning/5 px-3 py-2 text-xs text-warning">
                Pencabutan pada “semua cabang” tidak berlaku di {cabangKhusus.length} cabang yang punya hak khusus; cabang itu tetap mendapat tambahan haknya.
              </p>
            )}

            <div className="mt-3 flex justify-end gap-2">
              <button type="button" onClick={() => setKonfirmasi(null)} className="rounded-md border border-hairline px-3 py-2 text-xs hover:bg-surface-soft">Batal</button>
              <button type="button" onClick={simpan} disabled={sibuk} className="inline-flex items-center gap-2 rounded-md bg-primary px-3 py-2 text-xs font-semibold text-on-primary disabled:opacity-50">
                {sibuk ? <Loader2 size={13} className="animate-spin" /> : <Save size={13} />} Simpan sekarang
              </button>
            </div>
        </div>
      )}
      </ModalFrame>

      <ModalFrame
        open={buatTerbuka}
        onClose={() => setBuatTerbuka(false)}
        sibuk={sibuk}
        labelId="judul-buat-role"
        panelClassName="max-w-md"
      >
        {/* Isi modal dievaluasi sebagai prop, jadi tidak ada data yang bisa
            kosong di sini — semua nilai berasal dari state `form` yang selalu
            ada. Form-nya sendiri tetap dijaga `buatTerbuka` supaya tidak
            dirender saat modal tertutup. */}
        {buatTerbuka && (
          <form onSubmit={buatRole} className="w-full space-y-3 rounded-lg bg-surface p-4 shadow-lg">
            <div>
              <h3 id="judul-buat-role" className="text-sm font-semibold text-ink">Buat role lokal</h3>
              <p className="mt-1 text-xs text-muted">Role lokal hanya berlaku di perusahaan ini.</p>
            </div>
            <label className="block text-xs text-muted">Kode role
              <input
                autoFocus
                value={form.role}
                onChange={(e) => setForm({ ...form, role: e.target.value })}
                placeholder="mis. kasir"
                className="mt-1 w-full rounded-md border border-hairline px-2.5 py-2 font-mono text-xs text-ink"
              />
            </label>
            <label className="block text-xs text-muted">Nama tampilan
              <input
                value={form.label}
                onChange={(e) => setForm({ ...form, label: e.target.value })}
                placeholder="mis. Kasir Cabang"
                className="mt-1 w-full rounded-md border border-hairline px-2.5 py-2 text-sm text-ink"
              />
            </label>
            <label className="block text-xs text-muted">Deskripsi (opsional)
              <textarea
                value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
                rows={3}
                className="mt-1 w-full rounded-md border border-hairline px-2.5 py-2 text-sm text-ink"
              />
            </label>
            <div className="flex items-center justify-end gap-2 pt-1">
              <button type="button" onClick={() => setBuatTerbuka(false)} className="rounded-md border border-hairline px-3 py-2 text-xs hover:bg-surface-soft">Batal</button>
              <button type="submit" disabled={sibuk || !form.role.trim() || !form.label.trim()} className="inline-flex items-center gap-2 rounded-md bg-primary px-3 py-2 text-xs font-semibold text-on-primary disabled:opacity-50">
                <Plus size={13} /> Buat role
              </button>
            </div>
          </form>
        )}
      </ModalFrame>

      <ModalFrame
        open={setelanTerbuka}
        onClose={() => setSetelanTerbuka(false)}
        sibuk={sibukSetelan}
        labelId="judul-setelan-role"
        panelClassName="max-w-lg max-h-[calc(100vh-2rem)] overflow-y-auto"
      >
        {setelanTerbuka && (
          <div className="w-full space-y-4 rounded-lg bg-surface p-5 shadow-lg">
            <div>
              <h3 id="judul-setelan-role" className="text-sm font-semibold text-ink">
                Setelan role · {roleAktif?.label || role}
              </h3>
              <p className="mt-1 text-xs leading-relaxed text-muted">
                Berlaku untuk role ini di semua perusahaan. Akses tabel tetap diatur
                lewat kategori di halaman ini, bukan di sini.
              </p>
            </div>

            {galatSetelan && (
              <p className="rounded-md border border-danger/30 bg-danger/5 px-3 py-2 text-xs text-danger">
                {galatSetelan}
              </p>
            )}

            {memuatSetelan ? (
              <p className="flex items-center gap-2 text-xs text-muted">
                <Loader2 size={14} className="animate-spin" /> Memuat setelan...
              </p>
            ) : (
              <>
                <fieldset>
                  <legend className="mb-2 text-xs font-medium text-ink">Cabang yang bisa dibuka pengguna role ini</legend>
                  <div className="grid gap-2 sm:grid-cols-2">
                    {[
                      ['own', 'Cabang sendiri', 'Hanya cabang tempat pengguna ditugaskan.'],
                      ['all', 'Semua cabang', 'Konsolidasi lintas cabang; biasanya untuk direksi.'],
                    ].map(([nilai, judul, keterangan]) => {
                      const aktif = cakupan.allowed_branches_mode === nilai;
                      return (
                        <label key={nilai} className={`flex cursor-pointer items-start gap-2 rounded-md border px-3 py-2.5 text-xs ${aktif ? 'border-primary/50 bg-primary/5' : 'border-hairline hover:bg-surface-soft'}`}>
                          <input
                            type="radio"
                            name="cakupan-cabang"
                            checked={aktif}
                            onChange={() => setCakupan((sekarang) => ({ ...sekarang, allowed_branches_mode: nilai }))}
                            className="mt-0.5 accent-primary"
                          />
                          <span>
                            <span className="block font-medium text-ink">{judul}</span>
                            <span className="mt-0.5 block text-muted">{keterangan}</span>
                          </span>
                        </label>
                      );
                    })}
                  </div>
                </fieldset>

                <div className="border-t border-hairline pt-3">
                  <ColumnChipInput
                    deniedColumns={cakupan.denied_columns}
                    onChange={(kolom) => setCakupan((sekarang) => ({ ...sekarang, denied_columns: kolom }))}
                  />
                </div>
              </>
            )}

            <div className="flex items-center justify-end gap-2 border-t border-hairline pt-3">
              <button type="button" onClick={() => setSetelanTerbuka(false)}
                className="rounded-md border border-hairline px-3 py-2 text-xs hover:bg-surface-soft">
                Batal
              </button>
              <button type="button" onClick={simpanSetelan}
                disabled={sibukSetelan || memuatSetelan || !cakupanAwal}
                className="inline-flex items-center gap-2 rounded-md bg-primary px-3 py-2 text-xs font-semibold text-on-primary disabled:opacity-50">
                {sibukSetelan ? <Loader2 size={13} className="animate-spin" /> : <Save size={13} />} Simpan setelan
              </button>
            </div>
          </div>
        )}
      </ModalFrame>
      {dialog}
    </div>
  );
}
