import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Ban, Building2, ChevronDown, ChevronRight, Plus } from 'lucide-react';

import { api } from '../../../services/api';
import { notify } from '../../../utils/notification';
import {
  diffKategori, efektifDenganTolak, formatAngka, gabungScope,
  idUntukSimpan, kategoriEfektif, petaTurunan as buatPetaTurunan, pilihanDariGrant, ratakanPohon,
  samaSet, saringDatar,
} from '../../../utils/kategoriIzin';
import useKonfirmasi from '../../../hooks/useKonfirmasi';
import useTerakhir from '../../../hooks/useTerakhir';
import useTinggiLayar from '../../../hooks/useTinggiLayar';
import ResourceError from '../common/ResourceError';

import PemilihData from '../common/PemilihData';
import { TINGKAT, tingkatAdmin } from '../../../utils/aksesAdmin';
import RolePerusahaanDaftar from './RolePerusahaanDaftar';
import AlurAkses from './AlurAkses';
import RolePerusahaanHakPanel from './RolePerusahaanHakPanel';
import RolePerusahaanSimpanModal from './RolePerusahaanSimpanModal';
import RolePerusahaanBuatModal from './RolePerusahaanBuatModal';
import RolePerusahaanSetelanModal from './RolePerusahaanSetelanModal';
import { LABEL_BADGE } from './gayaKategori';
import { bilahHalaman, tombolUtama } from '../../../utils/adminUi';
import TombolMuatUlang from '../common/TombolMuatUlang';
import { KerangkaRolePerusahaan } from '../common/KerangkaAdmin';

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
      setBatasKartu(Math.max(480, ruang, tetap + 240));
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
  const petaTurunan = useMemo(() => buatPetaTurunan(kategori), [kategori]);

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

  // Permintaan yang datang belakangan harus menang, supaya klik cepat antar-role tidak ditimpa
  // jawaban yang lebih lambat. Tidak mengubah state sebelum await; pengosongan dilakukan pemanggil.
  const ambilGrant = useCallback(async (kode, namaRole) => {
    if (!kode || !namaRole) return;
    const urut = (nomorGrant.current += 1);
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

  // Muat ulang manual: grant role sebelumnya tidak boleh dipakai selama permintaan berjalan,
  // karena angka "efektif" akan menampilkan milik role lama.
  const muatGrant = useCallback((kode, namaRole) => {
    if (!kode || !namaRole) return Promise.resolve();
    setGrant(null);
    setMemuatGrant(true);
    setGalatGrant('');
    return ambilGrant(kode, namaRole);
  }, [ambilGrant]);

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
    if (!company) return undefined;
    let batal = false;
    (async () => {
      try {
        await Promise.all([muatRoles(company), muatCabang(company)]);
      } catch (error) {
        if (!batal) setGalat(pesanGalat(error, 'Role perusahaan gagal dimuat.'));
      }
    })();
    return () => { batal = true; };
  }, [company, muatRoles, muatCabang]);

  // Ganti perusahaan/role: kosongkan grant lama saat render (bukan lewat effect) lalu ambil yang baru.
  const kunciGrant = `${company}\u0000${role}`;
  const [kunciGrantLama, setKunciGrantLama] = useState(kunciGrant);
  if (kunciGrantLama !== kunciGrant) {
    setKunciGrantLama(kunciGrant);
    setGrant(null);
    setMemuatGrant(Boolean(company && role));
    setGalatGrant('');
  }
  useEffect(() => {
    (async () => { await ambilGrant(company, role); })();
  }, [company, role, ambilGrant]);

  // Muat pilihan dari server lalu kembangkan warisan: menyimpan induk berarti seluruh turunannya efektif,
  // jadi tampilan harus mencentang turunannya juga. Disinkronkan saat render ketika grant, cabang, atau
  // katalog berganti (pola React untuk state turunan; effect akan menambah satu render berantai).
  const [sumberPilihan, setSumberPilihan] = useState(() => ({ grant, branch, kategori }));
  if (sumberPilihan.grant !== grant || sumberPilihan.branch !== branch || sumberPilihan.kategori !== kategori) {
    setSumberPilihan({ grant, branch, kategori });
    if (grant && kategori.length) {
      const pilihan = pilihanDariGrant(kategori, grant, branch, petaTurunan);
      setDipilih(pilihan.izin);
      setAwal(new Set(pilihan.izin));
      setDitolak(pilihan.tolak);
      setAwalTolak(new Set(pilihan.tolak));
      setLipat(pilihan.lipat);
    }
  }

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

  // Di layar sempit editor hak ada di bawah daftar role; sesudah memilih role, bawa pengguna ke sana.
  const pilihRole = (nilai) => {
    setRole(nilai);
    if (!window.matchMedia('(max-width: 1023px)').matches) return;
    const gerak = window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';
    setTimeout(() => kartuRef.current?.scrollIntoView({ behavior: gerak, block: 'start' }), 50);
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
                  className="flex h-7 w-7 shrink-0 items-center justify-center rounded text-muted disabled:opacity-25 hover:bg-surface-soft focus-visible:ring-2 focus-visible:ring-primary/40"
                >
                  {punyaAnak ? (terbuka ? <ChevronDown size={13} /> : <ChevronRight size={13} />) : <span className="h-1 w-1 rounded-full bg-hairline" />}
                </button>
                <label className="flex min-h-7 min-w-0 flex-1 cursor-pointer flex-wrap items-center gap-x-2 gap-y-0.5">
                  <input
                    type="checkbox"
                    className="h-4 w-4 shrink-0 cursor-pointer accent-primary"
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
                    <span className="ml-auto shrink-0 whitespace-nowrap text-[11px] text-muted" title={`${turunan} sub-kategori ikut bila induk dicentang`}>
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
              {!terbuka && punyaAnak && (ditolak.has(node.id) || status !== 'kosong') && (
                <p className="pb-1 text-[11px] italic text-muted" style={{ paddingLeft: node.depth * 18 + 44 }}>
                  {ditolak.has(node.id)
                    ? 'Dicabut di cabang ini beserta turunannya.'
                    : status === 'penuh' ? 'Seluruh sub-kategori diberikan.' : 'Sebagian sub-kategori dipilih.'}
                </p>
              )}
            </div>
          );
  };

  if (memuat) return <KerangkaRolePerusahaan />;
  if (galat) return <ResourceError title="Panel perusahaan belum bisa dimuat" description={galat} onRetry={() => { setGalat(''); muatPerusahaan(); muatKatalog(); }} busy={sibuk} />;

  if (!perusahaan.length) {
    return <p className="rounded-xl border border-hairline bg-surface p-4 text-sm text-muted">Akun ini belum ditugaskan sebagai admin perusahaan mana pun.</p>;
  }

  const cabangKhusus = Object.entries(grant?.per_cabang || {});

  return (
    <div className="space-y-6">
      <AlurAkses
        aktif="role"
        kunciPanduan="role"
        angka={{ kategori: datarKategori.length, role: roles.length }}
        tautan={{
          objek: adminSistem ? '/admin/katalog-data' : undefined,
          kategori: adminSistem ? '/admin/kategori-akses' : undefined,
          pengguna: '/admin/pengguna',
        }}
      >
        <p className="max-w-3xl text-muted">
          <strong className="font-medium text-ink">Role</strong> adalah peran pengguna, misalnya Sales Manager.
          <strong className="font-medium text-ink"> Kategori</strong> adalah kelompok tabel dan view data
          {adminSistem ? ' yang disusun di Kategori Akses' : ' yang disusun oleh admin sistem'}. Memberi satu kategori ke sebuah role
          berarti role itu bisa membuka semua tabel di dalamnya, termasuk sub-kategorinya.
        </p>
        <ol className="mt-3 grid gap-3 sm:grid-cols-3">
          {[
            ['Pilih role', 'Klik satu role di daftar kiri. Garis kecil di tiap role menunjukkan kelompok data yang sudah dibuka.'],
            ['Centang kategori', 'Centang kategori yang boleh dibuka role itu. Induk yang dicentang membawa semua sub-kategorinya.'],
            ['Simpan hak kategori', 'Perubahan baru berlaku setelah disimpan. Hak khusus satu cabang diatur lewat pilihan "Berlaku di".'],
          ].map(([judul, isi], i) => (
            <li key={judul} className="flex gap-2.5">
              <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full border border-hairline text-[11px] font-medium text-muted">{i + 1}</span>
              <span><span className="block text-sm font-medium text-ink">{judul}</span><span className="block text-xs text-muted">{isi}</span></span>
            </li>
          ))}
        </ol>
      </AlurAkses>

      <section className={bilahHalaman}>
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
        {/* Aksi halaman dikumpulkan di kanan header ini: Buat role dan Muat ulang.
            Sebelumnya "Buat role lokal" menempel di bawah daftar role, jauh dari
            aksi lain, dan terlihat sebagai bagian dari daftar. */}
        <div className="ml-auto flex items-center gap-2">
          <button type="button" onClick={() => setBuatTerbuka(true)} className={tombolUtama}>
            <Plus size={16} aria-hidden="true" /> Buat role
          </button>
          <TombolMuatUlang onClick={() => { muatRoles(company); muatCabang(company); muatKatalog(); muatGrant(company, role); }} sibuk={sibuk} />
        </div>
      </section>

      {/* Daftar role cukup sempit; sisa lebar untuk pohon hak kategori yang memuat nama, kode, dan hitungan. */}
      <div className="grid gap-4 lg:grid-cols-[16rem_minmax(0,1fr)] lg:items-stretch xl:grid-cols-[18rem_minmax(0,1fr)]">
        <RolePerusahaanDaftar efektifLayar={efektif} batasKartu={batasKartu} roles={roles} kategori={kategori} role={role} kotor={kotor} branch={branch} totalDipilih={totalDipilih} pindahScope={pindahScope} setRole={pilihRole} />

        <RolePerusahaanHakPanel kategori={kategori} efektifLayar={branch ? efektifCabang : efektif} kartuRef={kartuRef} batasKartu={batasKartu} roleAktif={roleAktif} role={role} adminSistem={adminSistem} bukaSetelan={bukaSetelan} branch={branch} cabang={cabang} pindahScope={pindahScope} setBranch={setBranch} cabangKhusus={cabangKhusus} totalEfektif={totalEfektif} cari={cari} setCari={setCari} setHanyaDiberikan={setHanyaDiberikan} hanyaDiberikan={hanyaDiberikan} dipilih={dipilih} tampilKategori={tampilKategori} datarKategori={datarKategori} hasilCari={hasilCari} pilihSemuaHasil={pilihSemuaHasil} kosongkanHasil={kosongkanHasil} galatGrant={galatGrant} muatGrant={muatGrant} company={company} daftarRef={daftarRef} memuatGrant={memuatGrant} renderKategoriNode={renderKategoriNode} kotor={kotor} setDipilih={setDipilih} awal={awal} setDitolak={setDitolak} awalTolak={awalTolak} mintaSimpan={mintaSimpan} sibuk={sibuk} />
      </div>

      <RolePerusahaanSimpanModal konfirmasi={konfirmasi} setKonfirmasi={setKonfirmasi} sibuk={sibuk} tampil={tampil} role={role} company={company} branch={branch} cabangKhusus={cabangKhusus} simpan={simpan} />

      <RolePerusahaanBuatModal buatTerbuka={buatTerbuka} setBuatTerbuka={setBuatTerbuka} sibuk={sibuk} buatRole={buatRole} form={form} setForm={setForm} />

      <RolePerusahaanSetelanModal kategoriBelumDisimpan={kotor} setelanTerbuka={setelanTerbuka} setSetelanTerbuka={setSetelanTerbuka} sibukSetelan={sibukSetelan} roleAktif={roleAktif} role={role} galatSetelan={galatSetelan} memuatSetelan={memuatSetelan} cakupan={cakupan} setCakupan={setCakupan} simpanSetelan={simpanSetelan} cakupanAwal={cakupanAwal} />
      {dialog}
    </div>
  );
}
