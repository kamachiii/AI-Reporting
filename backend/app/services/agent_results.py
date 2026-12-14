"""Select owned, current Agent results by declared role/reference, never SQL meaning."""
import re
from app.services.batas_hasil import MAX_LIMIT

RESULT_SELECTION_INSTRUCTION = '''
Setiap run_sql mengembalikan result_id milik permintaan ini. result_role=answer
untuk tabel yang menjawab permintaan pengguna; supporting untuk pemeriksaan
tambahan/diagnosis. Pemeriksaan kosong/NULL tidak mengganti metrik yang diminta.
Query supporting menyimpan konteks tersendiri, bukan mengubah kontrak jawaban.
Supporting memakai sumber metrik dan dasar tanggal yang sama dengan hasil
utama. Jangan menjalankan supporting untuk membandingkan dasar tanggal atau
sumber nilai lain yang tidak diminta pengguna, sebab hasil utama yang sudah
sesuai KB tidak memerlukannya.
sql dan result_role adalah field tingkat teratas run_sql, sejajar dengan
request_interpretation yang opsional. Jangan menaruhnya di dalam metadata.
Untuk daftar baris mentah dengan daftar kolom eksplisit, proyeksikan hanya
kolom yang diminta, bukan seluruh kolom tabel. Jangan menambahkan ID internal
ke SELECT hanya untuk pengurutan; ORDER BY boleh memakai kolom sumber yang
tidak ditampilkan bila dialek/bentuk query mengizinkannya. Jangan menambah
DISTINCT atau menghapus baris demi merapikan tampilan. Untuk agregasi/ranking,
tetap pertahankan kunci identitas, grain dan dimensi sesuai permintaan serta
bukti skema/KB, tanpa memperluas kelompok secara diam-diam.
Untuk total nominal tulis COALESCE(SUM(x), 0) dan sertakan COUNT transaksi yang
dijumlah, agar periode tanpa transaksi terbaca 0 dengan 0 transaksi, bukan sel
kosong; COUNT membedakan tidak ada transaksi dari transaksi bernilai nol.
Periksa kardinalitas JOIN dimensi sebelum menghitung ranking atau nominal.
Kunci sorting/primary ClickHouse bukan bukti keunikan. Jika skema tidak
membuktikan kunci unik, gunakan supporting query ringkas COUNT/COUNT DISTINCT
atau jumlah pasangan per kunci; jangan mengambil seluruh transaksi untuk itu.
MIN/MAX/any/argMax untuk memilih satu label berbeda bukan penyelesaian konflik
identitas. DISTINCT boleh membuang duplikat yang terbukti sama pada seluruh
kunci/label relevan; jangan menganggap dua tipe/model berbeda sebagai duplikat.
Jika beberapa jalur pemetaan memberi kategori berbeda dan KB/riwayat belum
menentukan sumber resmi, sampaikan bukti perbedaannya dan ajukan klarifikasi spesifik
melalui respond_to_conversation. Jangan memilih sumber/label diam-diam,
menggandakan transaksi, atau menyamakan hasil query yang lolos dengan definisi
bisnis yang sudah disahkan. Pilihan pengguna menentukan cakupan permintaan
tersebut, bukan mengesahkan kebijakan seluruh cabang.
Jika beberapa kandidat belum jelas mana hasil utama, pilih result_id yang
menjawab permintaan melalui respond_to_conversation kind data_answer. Tool itu
hanya memilih hasil yang sudah dijalankan, tanpa menjalankan SQL baru. Jangan
memilih hasil pendukung, metadata, hasil chat lama atau hasil tab lain. Satu
hasil utama dengan pemeriksaan pendukung tidak memerlukan query ulang.
Pada data_answer cukup kirim kind, result_id, dan answer bila diperlukan;
jangan mengirim request_interpretation atau field klarifikasi.
Putuskan sendiri dari maksud pertanyaan berapa tabel/grafik yang dibutuhkan; pengguna tidak
perlu menyebut "beberapa tabel". Bila jawaban yang wajar memerlukan beberapa bagian yang masing-masing
punya tabel/grafik sendiri (mis. dua tahun lalu perbandingannya, penjualan dan pembelian,
stok dan unit terjual), nyatakan pada SETIAP panggilan run_sql/tanya_katalog: rencana_bagian
berisi judul pendek semua bagian (tanpa angka selain tahun) dan bagian berisi nomor bagian
yang dijawab panggilan itu. Jalankan satu query per bagian, sebaiknya semuanya dalam satu
respons, dengan struktur kolom yang sama untuk bagian yang sebanding. Aplikasi menampilkan
tiap bagian berurutan dan menandai bagian yang belum terjawab: jangan melewatkan bagian
diam-diam, dan tidak perlu memilih hasil lewat respond_to_conversation. Perbandingan antar
bagian dihitung aplikasi dari baris hasil: jangan menjalankan query perbandingan dan jangan
menulis angka perbandingan pada answer. Pertanyaan satu bagian tidak mengisi keduanya.
answer menjelaskan hasil utama saja. Jika memakai pemeriksaan pendukung,
kirim supporting_answers=[{result_id,answer}] dengan ID hasil supporting yang
berhasil pada permintaan ini. Setiap penjelasan diperiksa terhadap sumbernya
sendiri. row_count adalah jumlah baris hasil, bukan nilai COUNT/SUM pada sel.
COUNT=0 dapat berada dalam satu baris. Ketiadaan kelompok pada daftar tidak
otomatis membuktikan transaksi sumber kosong. Jangan mencampur angka diagnosis
ke answer utama atau menyalin ID teknis ke kalimat pengguna.
'''.strip()


def _attempt(attempts, result):
    identifier=result.get('attempt_id')
    matched=[item for item in attempts if identifier and item.get('attempt_id')==identifier]
    return matched[0] if len(matched)==1 else None


def _eligible(attempts, result, boleh_pendukung=False):
    attempt=_attempt(attempts,result)
    sql=result.get('sql')
    if (not attempt or attempt.get('ok') is not True or attempt.get('meta') or result.get('meta')
            or not sql or attempt.get('executed_sql')!=sql
            or sql not in {attempt.get('sql'),attempt.get('sql_final_verifier'),attempt.get('limit_dipaksa')}
            or result.get('tool')!='run_sql' or result.get('tool_succeeded') is not True
            or (result.get('result_role')=='supporting' and not boleh_pendukung)):
        return False
    position=next(i for i,item in enumerate(attempts) if item is attempt)
    # A failed answer retry cannot be hidden by an earlier successful candidate. Percobaan gagal untuk bagian
    # lain pertanyaan (bagian_jawaban) bukan percobaan ulang hasil ini.
    return not any(item.get('ok') is not True and not item.get('meta') and item.get('bagian')==attempt.get('bagian')
                   and item.get('result_role')!='supporting' for item in attempts[position+1:])


def select_current_result(attempts, results):
    candidates=[item for item in results if _eligible(attempts,item)]
    explicit=[item for item in candidates if item.get('selected_for_answer') is True
              and item.get('selection_attempt_count')==len(attempts)
              and item.get('selection_execution_count')==len(results)]
    if len(explicit)==1:return explicit[0]
    # One data result is backward compatible. Several unlabelled/answer results
    # require the Agent's reference; execution order is not a selection policy.
    return candidates[0] if len(candidates)==1 else None


def choose_result(attempts, results, result_id):
    matched=[item for item in results if item.get('result_id')==result_id]
    if len(matched)!=1 or not _eligible(attempts,matched[0]):
        raise ValueError('Rujukan hasil bukan kandidat jawaban yang berhasil pada permintaan ini. Pilih result_id dari hasil run_sql saat ini, bukan hasil pendukung/metadata/chat lain.')
    for item in results:item.pop('selected_for_answer',None)
    selected=matched[0]
    selected.update(selected_for_answer=True,selection_attempt_count=len(attempts),selection_execution_count=len(results))
    return selected


MAX_HASIL_BLOK = 6
MAX_DUGAAN = 3
_ANGKA_NILAI = re.compile(r'%|\brp\b|\d')
_TAHUN_BEBAS = re.compile(r'\b20\d{2}\b')


def dugaan_aman(daftar):
    """Dugaan sebab di luar data: teks pendek tanpa angka bernilai (tahun saja yang boleh).

    Angka pada dugaan tidak dapat diperiksa terhadap hasil query, jadi dugaan berangka dibuang,
    bukan ditampilkan. Dugaan hanya label kemungkinan, bukan temuan.
    """
    hasil = []
    for teks in list(daftar or [])[:MAX_DUGAAN * 2]:
        bersih = ' '.join(str(teks or '').split())[:280]
        if bersih and not _ANGKA_NILAI.search(_TAHUN_BEBAS.sub('', bersih), re.I):
            hasil.append(bersih)
    return hasil[:MAX_DUGAAN]
_JUDUL_TERLARANG = re.compile(r'%|\brp\b|\d[.,]\d|\d{5,}', re.I)


def _judul_aman(judul):
    """Judul blok hanya label: tanpa persen, rupiah, atau angka yang menyerupai nilai."""
    teks = ' '.join(str(judul or '').split())[:80]
    return teks if teks and not _JUDUL_TERLARANG.search(teks) else None


def choose_results(attempts, results, result_id, additional_ids=(), titles=(), boleh_pendukung=False):
    """Pilih hasil utama (urutan pertama) dan hasil tambahan yang ikut ditampilkan berurutan.

    Semua hasil harus kandidat jawaban yang berhasil pada permintaan ini, sama seperti hasil
    utama. Hasil pendukung, meta dan hasil permintaan lain ditolak.
    """
    ids = [result_id, *list(additional_ids or ())]
    if len(set(ids)) != len(ids):
        raise ValueError('Setiap result_id hanya boleh dipilih satu kali.')
    if len(ids) > MAX_HASIL_BLOK:
        raise ValueError(f'Paling banyak {MAX_HASIL_BLOK} hasil per jawaban.')
    selected = choose_result(attempts, results, result_id)
    for identifier in ids[1:]:
        matched = [item for item in results if item.get('result_id') == identifier]
        if len(matched) != 1 or not _eligible(attempts, matched[0], boleh_pendukung):
            raise ValueError('Rujukan hasil bukan kandidat jawaban yang berhasil pada permintaan ini. Pilih result_id dari hasil run_sql saat ini, bukan hasil pendukung/metadata/chat lain.')
    selected['block_ids'] = ids
    daftar = list(titles or ())
    selected['block_titles'] = ([_judul_aman(t) for t in daftar] if len(daftar) == len(ids) else [None] * len(ids))
    return selected


def selected_blocks(results, selected):
    """Hasil berurutan untuk blok jawaban; kosong bila pilihan jamak tidak berlaku lagi."""
    if not selected or len(selected.get('block_ids') or []) < 2:
        return []
    if (selected.get('selection_execution_count') != len(results)):
        return []
    daftar = []
    for posisi, identifier in enumerate(selected['block_ids']):
        item = next((r for r in results if r.get('result_id') == identifier), None)
        if item is None:
            return []
        daftar.append({'result_id': identifier,
                       'title': (selected.get('block_titles') or [None] * len(selected['block_ids']))[posisi],
                       'sql': item.get('sql'), 'kolom': list(item.get('kolom') or []),
                       'baris': item.get('baris') or [], 'n_baris': item.get('n_baris'),
                       'request_context': item.get('request_context') or {}})
    return daftar


def result_catalog(results):
    return [{'result_id':item['result_id'],'result_role':item.get('result_role') or 'candidate',
             'columns':list(item.get('kolom') or []),'row_count':item.get('n_baris')}
            for item in results if item.get('result_id') and not item.get('meta') and item.get('tool_succeeded')]


def supporting_result_evidence(attempts, results):
    """Only successful, uniquely referenced executions from this invocation."""
    from collections import Counter
    from copy import deepcopy
    ids=Counter(item.get('result_id') for item in results)
    evidence=[]
    for result in results:
        attempt=_attempt(attempts,result)
        sql=result.get('sql');identifier=result.get('result_id')
        if (not identifier or ids[identifier]!=1 or not attempt or attempt.get('ok') is not True
                or result.get('result_role')!='supporting' or attempt.get('result_role')!='supporting'
                or result.get('meta') or attempt.get('meta') or not sql
                or attempt.get('executed_sql')!=sql
                or sql not in {attempt.get('sql'),attempt.get('sql_final_verifier'),attempt.get('limit_dipaksa')}
                or result.get('tool')!='run_sql' or result.get('tool_succeeded') is not True
                or result.get('cleanup_completed') is not True):
            continue
        columns=list(result.get('kolom') or [])
        records=result.get('baris') or []
        rows=[[row.get(column) for column in columns] for row in records]
        count=result.get('n_baris')
        if not columns or type(count) is not int or count<0:continue
        evidence.append(deepcopy({'result_id':identifier,'result_role':'supporting','sql':sql,
            'columns':columns,'rows':rows,'row_count':count,'truncated':count>=MAX_LIMIT,
            'sample_complete':len(rows)==count and count<MAX_LIMIT,
            'request_context':result.get('request_context') or {}}))
    return evidence
