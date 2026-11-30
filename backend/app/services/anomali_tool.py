"""Tool agen `temukan_anomali`: penyimpangan pada hasil run_sql yang sudah berhasil, dihitung aplikasi.

Agen tidak menebak anomali dari angka mentah. Ia memanggil tool ini untuk satu result_id, menerima
temuan deterministik (lonjakan, penurunan, nol, bulan hilang) beserta bukti baris, lalu boleh
menelusuri sebab dengan run_sql tambahan. Temuan yang tercatat di sini yang tampil sebagai blok
`finding`; model tidak dapat membuat temuan sendiri.
"""
from __future__ import annotations

import json

TEMUAN_DESKRIPSI = (
    "Cari penyimpangan pada hasil run_sql yang SUDAH berhasil: lonjakan, penurunan tajam, nilai nol, atau "
    "bulan yang hilang, dihitung aplikasi dari baris hasil itu. Pakai hanya bila pengguna meminta mencari "
    "keanehan/anomali/penyimpangan/lonjakan/penurunan, atau menanyakan mengapa angka naik/turun/tidak wajar. "
    "JANGAN dipakai untuk pertanyaan angka biasa. Hasil yang dianalisis sebaiknya deret per bulan atau per "
    "kelompok (minimal 6 baris). Setelah menerima temuan, telusuri sebabnya hanya dengan run_sql tambahan "
    "yang merinci periode yang menyimpang (mis. per model atau per cabang pada bulan itu); paling banyak 3 "
    "query penelusuran yang ringkas, pilih rincian yang paling mungkin menjelaskan (cabang, model, salesman, "
    "hari). Lalu pilih "
    "semua hasil yang ingin ditampilkan lewat respond_to_conversation kind data_answer. Sebab yang tidak "
    "dapat dibuktikan dari data nyatakan sebagai dugaan (field dugaan), tanpa angka. Jangan menyebut sebab "
    "sebagai fakta bila tidak ada hasil query yang membuktikannya."
)


def buat_tool_anomali(eksekusi: list, catatan_temuan: list):
    """Bangun tool; `eksekusi` adalah daftar hasil run_sql permintaan ini, `catatan_temuan` diisi tool."""
    from pydantic import BaseModel, ConfigDict, Field
    from vanna.core.tool import Tool, ToolResult

    class AnomaliArgs(BaseModel):
        model_config = ConfigDict(extra='forbid')
        result_id: str = Field(min_length=3, max_length=100,
                               description='result_id hasil run_sql yang dianalisis, dari permintaan ini.')

    class AnomaliTool(Tool[AnomaliArgs]):
        @property
        def name(self):
            return 'temukan_anomali'

        @property
        def description(self):
            return TEMUAN_DESKRIPSI

        def get_args_schema(self):
            return AnomaliArgs

        async def execute(self, context, args):
            from app.services.anomali import deteksi_anomali, untuk_model
            from app.services.result_semantics import result_column_metadata
            cocok = [e for e in eksekusi if e.get('result_id') == args.result_id
                     and e.get('tool_succeeded') is True and not e.get('meta')]
            if len(cocok) != 1:
                alasan = ('result_id bukan hasil run_sql yang berhasil pada permintaan ini. Pilih dari '
                          'available_results pada hasil query.')
                return ToolResult(success=False, error=alasan, result_for_llm=alasan)
            hasil = cocok[0]
            kolom = [str(c) for c in (hasil.get('kolom') or [])]
            baris = [r for r in (hasil.get('baris') or []) if isinstance(r, dict)]
            try:
                metadata = result_column_metadata(hasil.get('sql') or '', kolom)
            except Exception:
                metadata = {}
            temuan = deteksi_anomali(kolom, baris, metadata)
            catatan_temuan[:] = [c for c in catatan_temuan if c['result_id'] != args.result_id]
            catatan_temuan.append({'result_id': args.result_id, 'temuan': temuan})
            if temuan:
                isi = {'result_id': args.result_id, 'jumlah_baris': len(baris), 'temuan': untuk_model(temuan),
                       'catatan': 'Temuan statistik dari baris hasil; belum menjelaskan sebab. Telusuri dengan run_sql '
                                  'tambahan bila perlu, lalu pilih semua hasil yang ditampilkan.'}
            else:
                isi = {'result_id': args.result_id, 'jumlah_baris': len(baris), 'temuan': [],
                       'catatan': ('Tidak ada penyimpangan menurut statistik pada hasil ini, atau datanya kurang dari '
                                   '6 baris. Sampaikan apa adanya; jangan mengarang anomali.')}
            return ToolResult(success=True, result_for_llm=json.dumps(isi, ensure_ascii=False, default=str),
                              metadata={'intent': 'temukan_anomali', 'jumlah_temuan': len(temuan)})

    return AnomaliTool()
