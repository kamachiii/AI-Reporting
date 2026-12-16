// Helper murni untuk panel kategori/role. Dipakai KategoriTab & RolePerusahaanTab.
// Semua fungsi tidak menyentuh React/DOM supaya bisa diuji dengan node --test.

export function ratakanPohon(nodes, depth = 0) {
  return (nodes || []).flatMap((node) => [
    { ...node, depth },
    ...ratakanPohon(node.children || [], depth + 1),
  ]);
}

export function samaSet(a, b) {
  if (a.size !== b.size) return false;
  for (const item of a) if (!b.has(item)) return false;
  return true;
}

// Apakah baris ini berada di bawah induk yang sedang tertutup?
//
// `ratakanPohon` menghasilkan daftar datar, jadi tanpa pemeriksaan ini
// melipat sebuah induk hanya mengubah arah chevron: anak-anaknya tetap
// dirender dan pengguna tetap harus menggulir sejauh sebelum melipat.
// Urutan `datar` mengikuti kedalaman (induk selalu sebelum anak), sehingga
// induk bisa dicari dengan menelusuri mundur sampai node berkedalaman lebih
// kecil.
export function punyaIndukTertutup(node, datar, tertutup) {
  if (!tertutup || !tertutup.size) return false;
  const indeks = datar.indexOf(node);
  if (indeks <= 0) return false;
  let kedalaman = node.depth;
  for (let i = indeks - 1; i >= 0 && kedalaman > 0; i -= 1) {
    const kandidat = datar[i];
    if (kandidat.depth >= kedalaman) continue;
    if (tertutup.has(kandidat.id)) return true;
    kedalaman = kandidat.depth;
  }
  return false;
}
export function bedaSet(sekarang, awal) {
  const tambah = [];
  const kurang = [];
  for (const item of sekarang) if (!awal.has(item)) tambah.push(item);
  for (const item of awal) if (!sekarang.has(item)) kurang.push(item);
  return { tambah, kurang };
}

// Mengecilkan pohon ke cabang yang cocok, tetapi induk yang cocok tetap
// ditampilkan bersama seluruh anaknya (agar konteks tidak hilang).
export function saringPohon(nodes, kata) {
  const pola = (kata || '').trim().toLowerCase();
  if (!pola) return nodes || [];
  const cocok = (node) => `${node.nama || ''} ${node.kode || ''}`.toLowerCase().includes(pola);
  const jalan = (daftar) => (daftar || []).flatMap((node) => {
    const anak = jalan(node.children || []);
    if (cocok(node)) return [{ ...node, children: node.children || [] }];
    if (anak.length) return [{ ...node, children: anak }];
    return [];
  });
  return jalan(nodes || []);
}

// Peta id -> seluruh id subtree (diri sendiri + turunan), dasar tri-state pohon.
export function petaTurunan(nodes) {
  const peta = new Map();
  const jalan = (node) => {
    const ids = [node.id];
    for (const anak of node.children || []) ids.push(...jalan(anak));
    peta.set(node.id, ids);
    return ids;
  };
  (nodes || []).forEach(jalan);
  return peta;
}

// Pilihan awal editor dari grant yang dimuat server: izin yang dikembangkan ke turunannya, kategori yang
// dicabut di cabang (hanya bila ada cabang), dan lipatan awal (induk yang belum seluruh turunannya terpilih
// dimulai tertutup, supaya panel tidak setinggi ribuan piksel dan admin langsung melihat yang belum lengkap).
// Mendukung bentuk baru {izin, tolak} dan bentuk lama berupa array = izin.
export function pilihanDariGrant(nodes, grant, branch, peta = petaTurunan(nodes)) {
  const scope = branch ? (grant?.per_cabang?.[branch] || {}) : (grant?.semua_cabang || {});
  const izin = Array.isArray(scope) ? scope : (scope.izin || []);
  const tolak = Array.isArray(scope) ? [] : (scope.tolak || []);
  const setIzin = kategoriEfektif(nodes, new Set(izin));
  const setTolak = branch ? kategoriEfektif(nodes, new Set(tolak)) : new Set();
  const lipat = new Set();
  for (const node of nodes || []) {
    if (!(node.children || []).length) continue;
    const ids = peta.get(node.id) || [node.id];
    if (!ids.every((id) => setIzin.has(id))) lipat.add(node.id);
  }
  return { izin: setIzin, tolak: setTolak, lipat };
}

// Backend menggabungkan (union) kategori yang dicentang dengan SELURUH
// turunannya. Fungsi ini meniru efek itu untuk ditampilkan di UI.
export function kategoriEfektif(nodes, tercentang) {
  const hasil = new Set();
  const jalan = (node) => {
    if (tercentang.has(node.id)) {
      const tambah = (n) => { hasil.add(n.id); (n.children || []).forEach(tambah); };
      tambah(node);
      return;
    }
    (node.children || []).forEach(jalan);
  };
  (nodes || []).forEach(jalan);
  return hasil;
}

// Gabungan dua scope (semua cabang + cabang terpilih), seperti aturan backend.
export function gabungScope(semuaCabang, khususCabang) {
  const hasil = new Set(semuaCabang || []);
  for (const id of khususCabang || []) hasil.add(id);
  return hasil;
}

// Efektif setelah pencabutan per cabang: izin (perusahaan + cabang) dikurangi
// subtree kategori yang dicabut di cabang itu. Cabut selalu menang (fail-closed).
export function efektifDenganTolak(nodes, izinSet, tolakSet) {
  const izin = kategoriEfektif(nodes, izinSet);
  const tolak = kategoriEfektif(nodes, tolakSet || new Set());
  return new Set([...izin].filter((id) => !tolak.has(id)));
}

export function diffKategori(pohon, awal, sekarang) {
  const peta = new Map(ratakanPohon(pohon).map((node) => [node.id, node]));
  const { tambah, kurang } = bedaSet(sekarang, awal);
  const nama = (id) => peta.get(id)?.nama || `#${id}`;
  return {
    tambah: tambah.map((id) => ({ id, nama: nama(id) })),
    kurang: kurang.map((id) => ({ id, nama: nama(id) })),
  };
}

// Tiruan `usulkan_kode` backend: "Keuangan Baru!" -> "kustom/keuangan-baru".
export function usulkanKode(nama, prefiks = 'kustom') {
  const dasar = (nama || '')
    .toLowerCase()
    .replace(/[^a-z0-9/_-]+/g, '-')
    .replace(/-+/g, '-')
    .replace(/^-|-$/g, '')
    .slice(0, 60) || 'kategori-baru';
  return `${prefiks}/${dasar}`;
}

// Id subtree (diri sendiri + turunan) — dipakai untuk tri-state dan simpan.
export function idSubtree(node) {
  const hasil = [node.id];
  for (const anak of node.children || []) hasil.push(...idSubtree(anak));
  return hasil;
}

// Set paling ringkas yang perlu dikirim ke backend: kategori paling atas yang
// dicentang PENUH. Induk yang hanya sebagian dicentang tidak dikirim, supaya
// anak yang sengaja dilepas tidak diberikan kembali lewat warisan.
export function idUntukSimpan(nodes, dipilih) {
  const hasil = [];
  const jalan = (node) => {
    if (idSubtree(node).every((id) => dipilih.has(id))) {
      hasil.push(node.id);
      return;
    }
    (node.children || []).forEach(jalan);
  };
  (nodes || []).forEach(jalan);
  return hasil.sort((a, b) => a - b);
}

// Menyaring daftar datar kategori untuk kotak cari dan saringan "hanya yang
// diberikan". Aturannya berbeda dari melipat:
// - ada kata kunci  -> baris yang cocok DITAMBAH leluhurnya, dan lipatan
//   diabaikan; baris yang cocok tidak boleh tersembunyi di balik induk
//   tertutup atau tampil tanpa konteks hierarki.
// - hanya-diberikan -> datar dan lipatan diabaikan, karena induk yang tidak
//   diberikan justru akan menyembunyikan anak yang diberikan.
// - tanpa keduanya  -> lipatan dihormati seperti biasa.
/** @param {any[]} datar
 * @param {{ kata?: string, hanyaDiberikan?: boolean, diberikan?: Set<any>|null, tertutup?: Set<any>|null }} [opsi] */
export function saringDatar(datar, { kata = '', hanyaDiberikan = false, diberikan = null, tertutup = null } = {}) {
  const pola = (kata || '').trim().toLowerCase();
  const cocokPola = (node) => !pola
    || `${node?.nama || ''} ${node?.kode || ''}`.toLowerCase().includes(pola);
  if (hanyaDiberikan) {
    return (datar || []).filter((node) => diberikan?.has(node.id) && cocokPola(node));
  }
  if (!pola) {
    return (datar || []).filter((node) => !punyaIndukTertutup(node, datar, tertutup));
  }
  const tampil = new Set();
  (datar || []).forEach((node, i) => {
    if (!cocokPola(node)) return;
    tampil.add(node.id);
    let kedalaman = node.depth;
    for (let j = i - 1; j >= 0 && kedalaman > 0; j -= 1) {
      const calon = datar[j];
      if (calon.depth >= kedalaman) continue;
      tampil.add(calon.id);
      kedalaman = calon.depth;
    }
  });
  return (datar || []).filter((node) => tampil.has(node.id));
}

export function formatAngka(nilai) {
  return new Intl.NumberFormat('id-ID').format(Number(nilai) || 0);
}

// Ringkasan akses per kelompok utama (akar pohon): berapa kategori di dalamnya yang
// berlaku (`efektif` = hasil kategoriEfektif, sudah termasuk turunan dari induk yang dicentang).
// Dipakai untuk menjawab "role ini bisa melihat apa dan tidak bisa apa" tanpa membuka pohon.
export function ringkasAkses(pohon, efektif) {
  return (pohon || []).map((akar) => {
    const ids = idSubtree(akar);
    const terpilih = ids.filter((id) => efektif.has(id)).length;
    let status = 'sebagian';
    if (terpilih === 0) status = 'kosong';
    else if (terpilih === ids.length) status = 'penuh';
    return { id: akar.id, nama: akar.nama, kode: akar.kode, deskripsi: akar.deskripsi || '', total: ids.length, terpilih, status };
  });
}
