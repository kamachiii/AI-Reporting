"""Ringkasan jawaban yang aman: angka di narasi model diikat ke hasil yang terukur, label konteks disamarkan.

Dipisah dari `vanna_engine` (12 Des 2026). Validasi jawaban pendukung (`supporting_evidence`) memakai fungsi ini
dengan `_evidence_only=True`; dulu ia mengimpor `vanna_engine` sehingga inti chat membentuk satu siklus impor.
"""
import re
from app.services.presenter import angka_melanggar, kumpulkan_angka_diizinkan
from app.services.result_semantics import result_column_metadata
from app.services.dimensi_permintaan import requested_group_dimensions
from app.services.batas_hasil import MAX_LIMIT
from app.services.vanna_perbandingan import _ringkasan_komparasi_tahunan, _selisih_antar_putaran, _arah_perbandingan_salah


def ringkasan_aman(question: str, ringkasan: str,
                   rows: list[list], row_count: int,
                   parsial: bool = False,
                   columns: list | None = None,
                   column_metadata: dict | None = None,
                   request_spec: dict | None = None,
                   sql: str = '',
                   diagnostics: dict | None = None,
                   previous_result: dict | None = None,
                   _evidence_only: bool = False) -> str:
    """Bind measured narrative numbers to result metrics; mask context labels.

    `_evidence_only`: hanya memeriksa angka terhadap bukti (dipakai validasi jawaban pendukung), tanpa mengganti
    ringkasan.
    """
    # Private audit evidence. Never include this dictionary in the chat response:
    # the draft may contain unsupported claims and tenant data.
    if diagnostics is not None:
        diagnostics.update(version=1, agent_summary=ringkasan or "",
                           row_count=row_count, decision="replaced",
                           reason="empty_result" if row_count == 0 and not rows and not parsial
                           else "preview_limit" if row_count >= MAX_LIMIT else "pending")
    if not _evidence_only and row_count == 0 and not rows and not parsial:
        return (f"Tidak ada baris yang cocok untuk permintaan: {question.strip()[:300]}. "
                "Hasil kosong tidak membuktikan adanya transaksi bernilai nol.")
    if not _evidence_only and row_count >= MAX_LIMIT:
        return (f"Menampilkan pratinjau {row_count} baris sesuai batas tampilan, bukan keseluruhan data. "
                "Jumlah atau nominal dalam pratinjau tidak boleh dianggap total seluruh transaksi.")
    ranked_scope_note = ''
    if columns and column_metadata:
        year_index=next((i for i,c in enumerate(columns) if column_metadata.get(c,{}).get('period_unit')=='year'
                         or str(c).casefold() in {'year','tahun','thn'}),None)
        groups={}
        dimensions=[i for i,c in enumerate(columns) if i!=year_index and column_metadata.get(c,{}).get('kind')=='dimension']
        if year_index is not None:
            for row in rows:groups.setdefault(str(row[year_index]),[]).append(tuple(row[i] for i in dimensions))
        ranking=(request_spec or {}).get('ranking') or {}
        if (ranking.get('count') or ranking.get('direction')) and ranking.get('cohort')=='per_period' and not ranking.get('include_other') and len(groups)>1 and dimensions:
            sets=[set(values) for values in groups.values()]
            if any(values!=sets[0] for values in sets[1:]):
                if not (ringkasan or '').strip():
                    if diagnostics is not None:
                        diagnostics['reason'] = 'incomparable_ranking_groups'
                    return 'Ranking dipilih terpisah per periode. Kelompok yang terpilih berbeda antar periode; persentase tren gabungan tidak dihitung. Lihat tabel untuk membandingkan kelompok yang sama.'
                # Different selected cohorts describe result scope. They do not
                # invalidate every per-group statement in the Agent's narrative.
                # Keep numeric evidence checks below before showing that text.
                ranked_scope_note = ('Catatan cakupan: ranking mencakup kelompok terpilih '
                    'yang berbeda pada setiap periode. Perbandingan gabungan kelompok '
                    'tersebut bukan tren seluruh populasi atau kelompok yang sama.')
                if diagnostics is not None:
                    diagnostics['scope_note'] = 'different_ranked_groups_per_period'
    if (not parsial and re.search(r"\b(?:hasil\s+)?parsial\b", ringkasan or "",
                                  flags=re.IGNORECASE)):
        if diagnostics is not None:
            diagnostics['reason'] = 'unsupported_partial_claim'
        return "Data tersedia sesuai query terakhir. Lihat tabel untuk rinciannya."
    # Two years do not make a monthly/entity breakdown an annual-only answer.
    # Keep the Agent's detailed narrative and validate its sourced numbers.
    summary_metadata=column_metadata or (result_column_metadata(sql,columns or []) if sql else {})
    has_detail=bool(requested_group_dimensions(question)) or any(
        info.get('kind')=='dimension' and info.get('period_unit')!='year'
        for info in summary_metadata.values())
    nonadditive=any(info.get('additive') is False for info in summary_metadata.values()
        if info.get('kind') in {'money','quantity'})
    if nonadditive and not (ringkasan or '').strip():
        if diagnostics is not None:diagnostics['reason']='no_narrative_non_additive_metric'
        return 'Rincian hasil tersedia pada tabel. Metrik yang tidak aditif tidak dijumlahkan menjadi total gabungan atau persentase tren antar kelompok.'
    deterministic = (None if _evidence_only else _ringkasan_komparasi_tahunan(question, columns or [], rows)
                     if not has_detail and not nonadditive and (len(rows)==2 or not (ringkasan or '').strip()) else None)
    if deterministic:
        if diagnostics is not None:
            diagnostics['reason'] = 'annual_comparison_from_result'
        return deterministic
    # User assumptions and requested limits are context, not measured results.
    diizinkan = kumpulkan_angka_diizinkan('', rows, row_count)
    from app.services.summary_evidence import build_summary_evidence, remove_supported_money_phrases, remove_supported_dates,remove_supported_rank_phrases,remove_table_row_numbers,remove_supported_rank_lists,remove_supported_filter_codes
    evidence = build_summary_evidence(sql, columns or [], rows, row_count)
    diizinkan.extend(evidence['allowed_numbers'])
    previous_tabs = [t for t in ((previous_result or {}).get('tabs') or [])
                     if isinstance(t, dict) and not t.get('error')]
    previous_numbers = []
    previous_money, previous_quantity = [], []
    delta_qty = delta_money = None
    if previous_tabs:
        # Angka dari putaran sebelumnya adalah bukti percakapan, bukan karangan.
        # Hanya relevan bila narasi memang membandingkan dengan putaran itu.
        from app.services.narrative_comparisons import (
            previous_result_evidence, _comparison_marker_present,
            _single_period_buckets)
        if _comparison_marker_present(ringkasan):
            previous_numbers, previous_years = previous_result_evidence(previous_result)
            diizinkan.extend(previous_numbers)
            diizinkan.extend(previous_years)
            # Selisih yang dapat dihitung dari angka kedua putaran juga bukti.
            selisih = _selisih_antar_putaran(evidence, previous_tabs,
                                             previous_result, row_count=row_count)
            if selisih:
                delta_qty, delta_money, nilai_selisih = selisih
                previous_numbers = list(previous_numbers) + nilai_selisih
                diizinkan.extend(nilai_selisih)
    from app.services.summary_evidence import remove_nonstatistical_zero_phrases
    numeric_narrative=remove_nonstatistical_zero_phrases(ringkasan)
    from app.services.narrative_comparisons import remove_supported_comparisons
    numeric_narrative,comparison_matches,comparison_errors=remove_supported_comparisons(
        numeric_narrative,sql,columns or [],rows,row_count,complete=not parsial,
        previous_tabs=previous_tabs or None,question=question)
    numeric_narrative,rank_list_matches=remove_supported_rank_lists(numeric_narrative,evidence['ranking_period_facts'])
    numeric_narrative,rank_matches,unsupported_rank = remove_supported_rank_phrases(numeric_narrative,evidence['rank_positions'])
    numeric_narrative,row_number_matches=remove_table_row_numbers(numeric_narrative)
    from app.services.summary_evidence import remove_supported_rank_bullets
    numeric_narrative,rank_bullet_matches=remove_supported_rank_bullets(numeric_narrative,sql,columns or [],rows)
    row_number_matches.extend(rank_bullet_matches)
    # Names may contain numbers (HR-V 1.5, model codes). An exact data label
    # is evidence for that label, not a new business amount. Check remaining
    # narrative numbers after removing only complete labels present in rows.
    # Mask complete, evidenced dates before month labels can match their prefixes.
    numeric_narrative, date_matches = remove_supported_dates(numeric_narrative,sql,columns or [],rows)
    from app.services.calendar_evidence import unsupported_date_ranges
    from app.services.summary_evidence import mask_result_entity_labels
    range_narrative=mask_result_entity_labels(ringkasan,sql,columns or [],rows,column_metadata=summary_metadata)
    date_range_errors=unsupported_date_ranges(range_narrative,sql)
    labels = {v for row in rows for v in row if isinstance(v, str) and len(v) >= 3 and re.search(r'[A-Za-z]',v)}
    removed_labels = []
    for label in sorted(labels, key=len, reverse=True):
        numeric_narrative, matches = re.subn(r"(?<!\w)" + re.escape(label) + r"(?!\w)",
                                           " [label data] ", numeric_narrative, flags=re.I)
        if matches:
            removed_labels.append(label)
    from app.services.summary_evidence import remove_request_number_labels,remove_supported_quantity_phrases
    numeric_narrative,request_label_matches,unsupported_request_labels=remove_request_number_labels(numeric_narrative,question,
        legacy_years=not sql,request_spec=request_spec)
    values=evidence['metric_values']
    numeric_narrative, money_matches, unsupported_money = remove_supported_money_phrases(numeric_narrative, values['money']+values['untyped']+previous_numbers)
    numeric_narrative, filter_code_matches = remove_supported_filter_codes(numeric_narrative,sql)
    numeric_narrative,quantity_matches,unsupported_quantity=remove_supported_quantity_phrases(numeric_narrative,
        values['quantity']+values['untyped']+previous_numbers,count_values=evidence['count_values'])
    arah_salah = _arah_perbandingan_salah(ringkasan, delta_qty, delta_money)
    if arah_salah and not comparison_errors:
        comparison_errors.append({'text': arah_salah, 'reason': 'comparison_direction'})
    rejected_numbers = angka_melanggar(numeric_narrative, diizinkan)
    if diagnostics is not None:
        diagnostics.update(checked_summary=numeric_narrative,
                           matched_comparison_phrases=comparison_matches,
                           rejected_comparison_phrases=comparison_errors,
                           removed_labels=removed_labels, allowed_numbers=diizinkan,
                           matched_money_phrases=money_matches,
                           matched_dates=date_matches,
                           rejected_date_ranges=date_range_errors,
                           matched_filter_codes=filter_code_matches,
                           matched_request_labels=request_label_matches,
                           rejected_request_labels=unsupported_request_labels,
                           matched_quantity_phrases=quantity_matches,
                           rejected_quantity_phrases=unsupported_quantity,
                           metric_values=values,
                           count_values=evidence['count_values'],
                           matched_rank_phrases=rank_matches,
                           matched_rank_lists=rank_list_matches,
                           rejected_rank_phrases=unsupported_rank,
                           removed_table_row_numbers=row_number_matches,
                           rejected_money_phrases=unsupported_money,
                           group_totals=evidence['group_totals'],
                           dimension_cardinalities=evidence['dimension_cardinalities'],
                           period_years=evidence['period_years'],
                           period_membership=evidence['period_membership'],
                           rejected_numbers=rejected_numbers,
                           decision='rejected' if rejected_numbers or unsupported_money or unsupported_rank or date_range_errors or unsupported_quantity or unsupported_request_labels or comparison_errors else 'accepted',
                           reason='unsupported_comparison' if comparison_errors else 'unsupported_date_range' if date_range_errors else 'unsupported_rank' if unsupported_rank else 'unsupported_money' if unsupported_money else 'unsupported_numbers' if rejected_numbers else 'unsupported_quantity' if unsupported_quantity else 'unsupported_request_label' if unsupported_request_labels else 'numbers_match')
    if not rejected_numbers and not unsupported_money and not unsupported_rank and not date_range_errors and not unsupported_quantity and not unsupported_request_labels and not comparison_errors:
        return f'{ringkasan}\n\n{ranked_scope_note}' if ranked_scope_note else ringkasan
    dimensions = ([info.get('period_unit') or name for name,info in summary_metadata.items()
                   if info.get('kind') in {'dimension','period'}]
                  if sql or summary_metadata else requested_group_dimensions(question))
    labels={'day':'hari','month':'bulan','year':'tahun','week':'minggu','quarter':'kuartal','customer':'pelanggan','mechanic':'mekanik'}
    dimensions=[labels.get(name,name.replace('_',' ')) for name in dimensions]
    detail = ("Rincian per " + ", ".join(dimensions) + f" ada di tabel ({row_count} kelompok). "
              if dimensions else f"{row_count} baris hasilnya ada di tabel di bawah. ")
    if date_range_errors:
        return (detail + 'Rentang tanggalnya menggabungkan beberapa periode, jadi angkanya '
                'belum bisa dipastikan. Tabelnya tetap bisa dibaca.')
    # Narasi yang angkanya tak terbukti tidak ditampilkan; tidak perlu menjelaskan kegagalannya.
    # Pengguna cukup melihat hasilnya apa adanya.
    return detail.strip()
