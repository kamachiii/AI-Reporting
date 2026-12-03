"""Blok jawaban: beberapa tabel/grafik berurutan dari hasil SQL yang sudah diverifikasi.

Setiap blok `result` memuat satu hasil run_sql yang lolos verifier dan sudah dijalankan baca-saja.
Blok `comparison` dihitung dari baris dua hasil itu oleh aplikasi, bukan ditulis model: selisih dan
persen berasal dari angka yang sama dengan yang tampil di tabel, jadi tidak ada angka narasi yang
berasal dari tebakan. Narasi tiap blok juga disusun dari baris hasilnya sendiri.

Modul ini murni (tanpa I/O): `konversi` dan `metadata_kolom` disuplai pemanggil.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Callable
from app.services.batas_hasil import MAX_LIMIT

MAKS_BLOK_HASIL = 6
_UKURAN_RINGKAS = 24
_TAHUN = re.compile(r'\b(20\d{2})\b')
_KIND_UKUR = {'quantity', 'money'}
_BULAN = ('Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni', 'Juli', 'Agustus',
          'September', 'Oktober', 'November', 'Desember')


def _desimal(nilai) -> Decimal | None:
    if isinstance(nilai, bool) or nilai is None:
        return None
    try:
        angka = Decimal(str(nilai))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return angka if angka.is_finite() else None


def _angka_id(angka: Decimal, desimal: int = 2) -> str:
    """Format id-ID: titik ribuan, koma pecahan, pecahan nol dibuang."""
    bulat = angka.quantize(Decimal(1).scaleb(-desimal))
    teks = f'{bulat:,.{desimal}f}'.replace(',', '_').replace('.', ',').replace('_', '.')
    if ',' in teks:
        teks = teks.rstrip('0').rstrip(',')
    return teks


def _rupiah_singkat(angka: Decimal) -> str:
    besar = abs(angka)
    for batas, satuan in ((Decimal(10) ** 12, 'Triliun'), (Decimal(10) ** 9, 'Miliar'),
                          (Decimal(10) ** 6, 'Juta')):
        if besar >= batas:
            return f'Rp {_angka_id(angka / batas)} {satuan}'
    return f'Rp {_angka_id(angka, 0)}'


def _nilai_teks(angka: Decimal, kind: str | None) -> str:
    return _rupiah_singkat(angka) if kind == 'money' else _angka_id(angka)


def _label(nama: str) -> str:
    teks = str(nama or '').strip().replace('_', ' ').lower()
    return teks or 'hasil'


def _kapital(teks: str) -> str:
    return teks[:1].upper() + teks[1:] if teks else teks


_NAMA_WAKTU = {'bulan', 'month', 'tahun', 'year', 'thn', 'periode', 'period', 'tanggal', 'tgl', 'date'}


def _kolom_waktu(kolom: str, baris: list[dict]) -> bool:
    """Kolom waktu: dikenali dari nama, atau seluruh nilainya tanggal/periode. Bukan metrik."""
    if str(kolom).lower() in _NAMA_WAKTU:
        return True
    nilai = [r.get(kolom) for r in baris]
    return bool(nilai) and all(_tahun_dari_nilai(v) is not None for v in nilai)


def _kolom_ukur(kolom: list[str], metadata: dict, baris: list[dict] | None = None) -> list[str]:
    """Metrik (quantity/money) menurut metadata; kolom waktu tidak pernah dianggap metrik."""
    return [c for c in kolom if (metadata.get(c) or {}).get('kind') in _KIND_UKUR
            and not (baris is not None and _kolom_waktu(c, baris))]


def _judul_bersih(judul, nomor: int) -> str:
    teks = ' '.join(str(judul or '').split())
    return teks if teks else f'Hasil {nomor}'


def _tampilan_bulan(nilai) -> str | None:
    angka = _desimal(nilai)
    if angka is not None and angka == angka.to_integral_value() and 1 <= int(angka) <= 12:
        return _BULAN[int(angka) - 1]
    return None


def _narasi_hasil(judul: str, kolom: list[str], baris: list[dict], metadata: dict) -> str:
    """Ringkasan satu blok dari barisnya sendiri; nilai dikutip, tidak dihitung ulang."""
    if not baris:
        return f'{judul}: tidak ada baris data pada hasil ini.'
    ukur = _kolom_ukur(kolom, metadata, baris)
    if len(baris) == 1:
        bagian = []
        for c in ukur:
            angka = _desimal(baris[0].get(c))
            if angka is not None:
                bagian.append(f"{_label(c)} {_nilai_teks(angka, metadata[c].get('kind'))}")
        return f"{judul}: {'; '.join(bagian)}." if bagian else f'{judul}: satu baris data.'
    kalimat = [f'{judul}: {len(baris)} baris.']
    utama = next(iter(ukur), None)
    if utama and len(baris) <= _UKURAN_RINGKAS * 2:
        nilai = [(r, _desimal(r.get(utama))) for r in baris]
        nilai = [(r, a) for r, a in nilai if a is not None]
        if nilai:
            puncak, angka = max(nilai, key=lambda x: x[1])
            kunci = next((c for c in kolom if c not in ukur), None)
            nama = None
            if kunci is not None:
                nilai_kunci = puncak.get(kunci)
                nama = _tampilan_bulan(nilai_kunci) if kunci.lower() in {'bulan', 'month'} else None
                periode = _tahun_bulan(nilai_kunci)
                if nama is None and periode:
                    nama = f'{_BULAN[periode[1] - 1]} {periode[0]}'
                nama = nama or str(nilai_kunci)
            tempat = f' pada {nama}' if nama else ''
            kalimat.append(f"{_kapital(_label(utama))} tertinggi{tempat}: "
                           f"{_nilai_teks(angka, metadata[utama].get('kind'))}.")
            if (metadata[utama] or {}).get('additive') is True:
                kalimat.append(f"Total {_label(utama)}: "
                               f"{_nilai_teks(sum(a for _, a in nilai), metadata[utama].get('kind'))}.")
    return ' '.join(kalimat)


def _tahun_dari_nilai(nilai) -> str | None:
    """Tahun dari nilai tanggal/periode ('2023-05', '2023-05-17', date); None bila bukan tanggal."""
    if hasattr(nilai, 'year') and hasattr(nilai, 'month'):
        return str(nilai.year)
    cocok = re.match(r'^(20\d{2})-(?:0[1-9]|1[0-2])(?:-\d{2})?(?:[ T].*)?$', str(nilai))
    return cocok.group(1) if cocok else None


def _label_periode(item: dict, nomor: int) -> str:
    """Penanda sisi perbandingan, dari bukti hasil itu sendiri lebih dulu.

    Urutan: kolom tahun konstan, tahun tunggal pada kolom periode/tanggal, tahun tunggal pada judul,
    periode tunggal pada konteks permintaan (paling lemah: konteks bisa memuat kedua tahun).
    """
    kolom = [c for c in item['kolom'] if c.lower() in {'tahun', 'year', 'thn'}]
    if kolom:
        nilai = {str(int(_desimal(r.get(kolom[0])))) for r in item['baris']
                 if _desimal(r.get(kolom[0])) is not None}
        if len(nilai) == 1:
            return nilai.pop()
    ukur = set(_kolom_ukur(item['kolom'], item.get('column_metadata') or {}, item['baris']))
    for c in item['kolom']:
        if c in ukur:
            continue
        tahun = {_tahun_dari_nilai(r.get(c)) for r in item['baris']}
        if len(tahun) == 1 and None not in tahun:
            return tahun.pop()
    dari_judul = set(_TAHUN.findall(item.get('title') or ''))
    if len(dari_judul) == 1:
        return next(iter(dari_judul))
    periode = [str(p) for p in ((item.get('request_context') or {}).get('periods') or [])
               if re.fullmatch(r'20\d{2}', str(p))]
    if len(periode) == 1:
        return periode[0]
    return f'hasil_{nomor}'


def _kunci_baris(baris: list[dict], kunci: list[str]):
    """Peta kunci -> baris; None bila kunci kembar (pasangan tak bisa dipastikan)."""
    peta = {}
    for r in baris:
        k = tuple(str(r.get(c)) for c in kunci)
        if k in peta:
            return None
        peta[k] = r
    return peta


_TAHUN_BULAN = re.compile(r'^(20\d{2})-(0[1-9]|1[0-2])(?:-01)?(?:[ T]00:00(?::00)?)?$')


def _tahun_bulan(nilai) -> tuple[str, int] | None:
    """(tahun, bulan) bila nilai menunjuk awal bulan: 'YYYY-MM', 'YYYY-MM-01' atau tanggal tanggal 1."""
    if hasattr(nilai, 'year') and hasattr(nilai, 'month') and hasattr(nilai, 'day'):
        return (str(nilai.year), int(nilai.month)) if nilai.day == 1 else None
    cocok = _TAHUN_BULAN.match(str(nilai))
    return (cocok.group(1), int(cocok.group(2))) if cocok else None


def _bulan_dari_tahun_bulan(item: dict, kunci: list[str]):
    """Kunci "2023-03" pada sisi bertahun 2023 menjadi bulan 3 agar bulan sama berpasangan.

    Hanya bila satu kunci, semua nilainya YYYY-MM, dan tahunnya sama dengan label sisi itu.
    Mengembalikan (nama kolom baru, baris baru) atau None.
    """
    if len(kunci) != 1 or not item['baris']:
        return None
    nama = kunci[0]
    baru = []
    for r in item['baris']:
        periode = _tahun_bulan(r.get(nama))
        if periode is None or periode[0] != item['label']:
            return None
        baru.append({**r, nama: periode[1]})
    return baru


def susun_perbandingan(kiri: dict, kanan: dict, konversi: Callable, id_blok: str) -> dict | None:
    """Blok perbandingan dari dua hasil berstruktur sama, atau None bila tidak sebanding.

    Syarat: kolom identik, minimal satu metrik (quantity/money), kunci baris unik di tiap sisi.
    Selisih = kanan - kiri; persen = selisih / |kiri|, kosong bila kiri nol atau tidak ada.
    Kunci yang hanya ada di satu sisi ditampilkan dengan sisi lain kosong, bukan nol.
    """
    kolom = kiri['kolom']
    if kolom != kanan['kolom'] or not kolom:
        return None
    metadata = kiri.get('column_metadata') or {}
    ukur = _kolom_ukur(kolom, metadata, kiri['baris'] + kanan['baris'])
    if not ukur:
        return None
    la, lb = kiri['label'], kanan['label']
    if la == lb:
        return None
    # Hasil terpotong batas baris tidak lengkap: total dan selisihnya akan menyesatkan.
    if kiri.get('terpotong') or kanan.get('terpotong'):
        return None
    # Kolom tahun konstan per sisi tidak menjadi kunci: justru itu pembeda kedua sisi.
    kunci = []
    for c in kolom:
        if c in ukur:
            continue
        if c.lower() in {'tahun', 'year', 'thn'}:
            nilai_kiri = {str(r.get(c)) for r in kiri['baris']}
            nilai_kanan = {str(r.get(c)) for r in kanan['baris']}
            if len(nilai_kiri) <= 1 and len(nilai_kanan) <= 1:
                continue
        kunci.append(c)
    baris_kiri, baris_kanan, kunci_tampil = kiri['baris'], kanan['baris'], list(kunci)
    bulan_kiri, bulan_kanan = _bulan_dari_tahun_bulan(kiri, kunci), _bulan_dari_tahun_bulan(kanan, kunci)
    if bulan_kiri is not None and bulan_kanan is not None:
        baris_kiri, baris_kanan, kunci_tampil = bulan_kiri, bulan_kanan, ['bulan']
    peta_kiri, peta_kanan = _kunci_baris(baris_kiri, kunci), _kunci_baris(baris_kanan, kunci)
    if peta_kiri is None or peta_kanan is None:
        return None
    urutan = list(peta_kiri) + [k for k in peta_kanan if k not in peta_kiri]
    if not urutan:
        return None
    # Daftar baris mentah tidak punya kunci bersama: tak ada yang dipasangkan, bukan perbandingan.
    if kunci and not (set(peta_kiri) & set(peta_kanan)):
        return None

    kolom_hasil = list(kunci_tampil)
    meta_hasil = {c: metadata[c] for c in kunci if c in metadata}
    if kunci_tampil != kunci:
        meta_hasil = {'bulan': {'kind': 'dimension', 'period_unit': 'month', 'label': 'Bulan'}}
    for m in ukur:
        info = metadata[m]
        kolom_hasil += [f'{m}_{la}', f'{m}_{lb}', f'selisih_{m}', f'persen_{m}']
        meta_hasil[f'{m}_{la}'] = {**info, 'label': f"{info.get('label') or _kapital(_label(m))} {la}"}
        meta_hasil[f'{m}_{lb}'] = {**info, 'label': f"{info.get('label') or _kapital(_label(m))} {lb}"}
        meta_hasil[f'selisih_{m}'] = {**info, 'label': f"Selisih {_label(m)}", 'additive': False}
        meta_hasil[f'persen_{m}'] = {'kind': 'annotation', 'label': f"Perubahan {_label(m)} (%)"}

    baris_hasil, total = [], {m: [Decimal(0), Decimal(0), 0] for m in ukur}
    for k in urutan:
        sisi_kiri, sisi_kanan = peta_kiri.get(k), peta_kanan.get(k)
        baris = [(sisi_kiri or sisi_kanan).get(c) for c in kunci]
        for m in ukur:
            a = _desimal(sisi_kiri.get(m)) if sisi_kiri else None
            b = _desimal(sisi_kanan.get(m)) if sisi_kanan else None
            selisih = (b - a) if a is not None and b is not None else None
            persen = (selisih / abs(a) * 100) if selisih is not None and a not in (None, 0) else None
            baris += [a, b, selisih, (persen.quantize(Decimal('0.1')) if persen is not None else None)]
            if a is not None and b is not None:
                total[m][0] += a
                total[m][1] += b
                total[m][2] += 1
        baris_hasil.append(baris)

    narasi = _narasi_perbandingan(ukur, metadata, total, la, lb, len(urutan), kunci_tampil,
                                  urutan, peta_kiri, peta_kanan)
    return {
        'id': id_blok, 'type': 'comparison', 'title': f'Perbandingan {la} dan {lb}',
        'left': kiri['id'], 'right': kanan['id'], 'sides': [la, lb], 'keys': kunci_tampil, 'measures': ukur,
        'totals': [_total_sisi(m, metadata[m], total[m], konversi) for m in ukur
                   if _boleh_dijumlah(metadata[m], total[m]) and total[m][2] > 0],
        'columns': kolom_hasil, 'rows': [[konversi(v) for v in r] for r in baris_hasil],
        'row_count': len(baris_hasil), 'truncated': False, 'sql': None,
        'column_metadata': meta_hasil, 'ringkasan': narasi,
    }


def _boleh_dijumlah(info: dict, jumlah: list) -> bool:
    """Total sah bila metrik aditif, atau hanya satu pasang angka (tidak ada penjumlahan lintas baris)."""
    return info.get('additive') is True or jumlah[2] == 1


def _total_sisi(m: str, info: dict, jumlah: list, konversi: Callable) -> dict:
    """Total tiap sisi untuk metrik aditif, dari baris yang berpasangan di kedua sisi."""
    a, b, _ = jumlah
    selisih = b - a
    persen = (selisih / abs(a) * 100).quantize(Decimal('0.1')) if a != 0 else None
    return {'measure': m, 'label': info.get('label') or _kapital(_label(m)), 'kind': info.get('kind'),
            'left': konversi(a), 'right': konversi(b), 'selisih': konversi(selisih),
            'persen': konversi(persen) if persen is not None else None}


def _narasi_perbandingan(ukur, metadata, total, la, lb, jumlah, kunci, urutan, peta_kiri, peta_kanan) -> str:
    kalimat = []
    for m in ukur[:2]:
        info = metadata[m]
        if not _boleh_dijumlah(info, total[m]):
            continue
        a, b, n = total[m]
        if n == 0:
            continue
        selisih = b - a
        if selisih == 0:
            perubahan = 'tetap'
        else:
            arah = 'naik' if selisih > 0 else 'turun'
            perubahan = f'{arah} {_angka_id(abs(selisih) / abs(a) * 100, 1)}%' if a != 0 else arah
        kalimat.append(f"{_kapital(_label(m))}: {_nilai_teks(a, info.get('kind'))} pada {la} vs "
                       f"{_nilai_teks(b, info.get('kind'))} pada {lb} ({perubahan}).")
    # Selisih terbesar per kunci untuk metrik pertama: temuan yang terbaca langsung dari tabel.
    utama = ukur[0]
    if kunci and jumlah > 1:
        selisih = []
        for k in urutan:
            a = _desimal((peta_kiri.get(k) or {}).get(utama))
            b = _desimal((peta_kanan.get(k) or {}).get(utama))
            if a is not None and b is not None:
                selisih.append((k, b - a))
        if selisih:
            k, nilai = max(selisih, key=lambda x: abs(x[1]))
            if nilai != 0:
                nama = _tampilan_bulan(k[0]) if kunci[0].lower() in {'bulan', 'month'} and len(k) == 1 else None
                nama = nama or ' / '.join(k)
                kalimat.append(f"Selisih {_label(utama)} terbesar ada pada {nama}: "
                               f"{'naik' if nilai > 0 else 'turun'} {_nilai_teks(abs(nilai), metadata[utama].get('kind'))}.")
    return ' '.join(kalimat) or f'Perbandingan {la} dan {lb} tersedia pada tabel.'


def susun_blok(hasil: list[dict], konversi: Callable, metadata_kolom: Callable,
               pertanyaan: str = '', temuan: list | None = None, dugaan: list | None = None) -> dict | None:
    """Susun daftar blok dari hasil berurutan; None bila kurang dari dua hasil.

    `hasil`: [{result_id, title, sql, kolom, baris (list dict), n_baris, request_context}].
    `metadata_kolom(sql, kolom, request_context)` memberi metadata kolom tiap hasil.
    """
    tambahan = bool(temuan) or bool(dugaan)
    if len(hasil) < (1 if tambahan else 2) or len(hasil) > MAKS_BLOK_HASIL:
        return None
    blok, item_blok = [], []
    for nomor, h in enumerate(hasil, 1):
        kolom = [str(c) for c in (h.get('kolom') or [])]
        baris = [r for r in (h.get('baris') or []) if isinstance(r, dict)]
        n = int(h.get('n_baris') if h.get('n_baris') is not None else len(baris))
        metadata = metadata_kolom(h.get('sql') or '', kolom, h.get('request_context') or {}) or {}
        judul = (_judul_penelusuran(kolom, baris, metadata) if h.get('penelusuran') and not h.get('title')
                 else _judul_bersih(h.get('title'), nomor))
        item = {'id': f'b{nomor}', 'result_id': h.get('result_id'), 'kolom': kolom, 'baris': baris, 'title': judul,
                'terpotong': n >= MAX_LIMIT,
                'request_context': h.get('request_context') or {}, 'column_metadata': metadata}
        item['label'] = _label_periode(item, nomor)
        item_blok.append(item)
        blok.append({
            'id': item['id'], 'type': 'result', 'result_id': h.get('result_id'), 'title': judul,
            'columns': kolom, 'rows': [[konversi(r.get(c)) for c in kolom] for r in baris],
            'row_count': n, 'truncated': n >= MAX_LIMIT, 'sql': h.get('sql'),
            'column_metadata': metadata, 'ringkasan': _narasi_hasil(judul, kolom, baris, metadata),
        })
        blok.extend(_blok_temuan(temuan, item, len(blok) + 1))
    if len(item_blok) == 2:
        banding = susun_perbandingan(item_blok[0], item_blok[1], konversi, f'b{len(item_blok) + 1}')
        if banding:
            blok.append(banding)
    if dugaan:
        blok.append({'id': 'd1', 'type': 'hypothesis', 'title': 'Dugaan, belum dibuktikan oleh data',
                     'certainty': 'hypothesis', 'items': list(dugaan)})
    jumlah_hasil = len([b for b in blok if b['type'] == 'result'])
    if jumlah_hasil < 2 and not any(b['type'] in ('finding', 'hypothesis') for b in blok):
        return None
    judul_semua = ', '.join(b['title'] for b in blok if b['type'] == 'result')
    jumlah_temuan = sum(len(b['items']) for b in blok if b['type'] == 'finding')
    pembuka = (f'Menampilkan {jumlah_hasil} hasil: {judul_semua}'
               + ('; lalu perbandingannya' if any(b['type'] == 'comparison' for b in blok) else '')
               + (f'; {jumlah_temuan} temuan menyimpang pada data' if jumlah_temuan else '') + '.')
    return {'blocks': blok, 'ringkasan': pembuka}


def _judul_penelusuran(kolom: list[str], baris: list[dict], metadata: dict) -> str:
    """Judul rincian penelusuran dari kolom pembedanya: \"Rincian per model\", \"Rincian per cabang dan salesman\"."""
    ukur = set(_kolom_ukur(kolom, metadata, baris))
    dims = [c for c in kolom if c not in ukur and not _kolom_waktu(c, baris)]
    nama = [_label(c) for c in dims[:2]]
    return 'Rincian per ' + ' dan '.join(nama) if nama else 'Rincian penelusuran'


def _blok_temuan(temuan: list | None, item: dict, nomor: int) -> list[dict]:
    """Blok `finding` untuk hasil ini: kalimat dan bukti baris dari detektor, bukan tulisan model."""
    hasil = []
    for entri in temuan or []:
        if not item.get('result_id') or entri.get('result_id') != item['result_id'] or not entri.get('temuan'):
            continue
        hasil.append({
            'id': f'f{nomor}', 'type': 'finding', 'title': f"Temuan pada {item['title']}", 'for': item['id'],
            'certainty': 'data',
            'items': [{'text': t['kalimat'], 'jenis': t['jenis'], 'row': t['row_index'], 'key': t['key_label']}
                      for t in entri['temuan']],
        })
    return hasil


_KOLOM_TAHUN = {'tahun', 'year', 'thn'}


def _topik(pertanyaan: str) -> str:
    for kata, nama in (('penjualan', 'Penjualan'), ('pembelian', 'Pembelian'), ('servis', 'Servis'),
                       ('service', 'Servis'), ('work order', 'Work order'), ('faktur', 'Faktur')):
        if kata in (pertanyaan or '').lower():
            return nama
    return 'Hasil'


def partisi_per_tahun(kolom, baris, tahun_diminta, sql, pertanyaan, konteks) -> list[dict] | None:
    """Pecah SATU hasil berkolom tahun menjadi satu hasil per tahun yang dibandingkan.

    Hanya bila kolom tahun memuat tepat tahun-tahun yang diminta (tidak lebih, tidak kurang) dan
    tiap tahun punya baris. Tidak menjalankan query baru: baris tiap blok adalah bagian dari hasil
    terverifikasi yang sama, sehingga angkanya identik dengan tabel asli.
    """
    nama = next((c for c in (kolom or []) if str(c).lower() in _KOLOM_TAHUN), None)
    if nama is None or len(tahun_diminta or []) < 2 or not baris:
        return None
    kelompok: dict[str, list] = {}
    for r in baris:
        t = _desimal(r.get(nama))
        if t is None or t != t.to_integral_value():
            return None
        kelompok.setdefault(str(int(t)), []).append(r)
    if set(kelompok) != set(tahun_diminta):
        return None
    topik = _topik(pertanyaan)
    return [{'result_id': None, 'title': f'{topik} {tahun}', 'sql': sql, 'kolom': list(kolom),
             'baris': kelompok[tahun], 'n_baris': len(kelompok[tahun]), 'request_context': konteks or {}}
            for tahun in sorted(kelompok)]
