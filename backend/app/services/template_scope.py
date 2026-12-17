"""Resolve form selections once on the server, without generating SQL."""
import hashlib
import json
import re
from copy import deepcopy
from datetime import date, timedelta
from typing import Literal
from fastapi import HTTPException
from pydantic import BaseModel, Field, model_validator
from app.services.waktu_tenant import hari_ini


class PeriodChoice(BaseModel):
    kind: Literal['question','today','month','3_months','6_months','12_months','custom','relative'] = 'question'
    start: date | None = None
    end: date | None = None
    amount: int = Field(default=2,ge=1,le=3660,strict=True)
    unit: Literal['day','week','month','year'] = 'month'
    complete: bool = False

    @model_validator(mode='after')
    def valid_range(self):
        if self.kind == 'custom' and (not self.start or not self.end or self.start > self.end or self.end == date.max):
            raise ValueError('Isi tanggal mulai dan akhir yang sah, mulai tidak boleh setelah akhir.')
        if self.kind == 'relative' and self.complete and self.unit not in ('month','year'):
            raise ValueError('Pilihan periode lengkap hanya berlaku untuk bulan atau tahun kalender.')
        return self


Grain = Literal['question','day','month','year']


class QuestionOptions(BaseModel):
    period: PeriodChoice | None = None
    grain: Grain | None = None
    replace_explicit: bool = False


class TemplateSettings(BaseModel):
    period: PeriodChoice = Field(default_factory=PeriodChoice)
    grain: Grain = 'question'
    question_options: list[QuestionOptions] = Field(default_factory=list, max_length=20)


class TemplateScope(BaseModel):
    start: date | None = None
    end_exclusive: date | None = None
    grain: Grain = 'question'
    origin: str = 'template_form'
    replace_explicit: bool = False

    @model_validator(mode='after')
    def valid_bounds(self):
        if bool(self.start) != bool(self.end_exclusive) or self.start and self.start >= self.end_exclusive:
            raise ValueError('Batas periode tidak sah.')
        return self


def resolve_period(choice, today=None):
    # Fase 1.4: hari ini di zona data tenant (Asia/Jakarta di luar konteks permintaan chat).
    today = today or hari_ini()
    if choice.kind == 'question': return None
    if choice.kind == 'custom': return choice.start, choice.end+timedelta(days=1)
    if choice.kind == 'relative':
        try:
            if choice.unit in ('day','week'):
                days=choice.amount * (7 if choice.unit=='week' else 1)
                return today-timedelta(days=days-1),today+timedelta(days=1)
            if choice.unit=='year':
                end=today.replace(month=1,day=1) if choice.complete else today+timedelta(days=1)
                start=date(today.year-choice.amount+(0 if choice.complete else 1),1,1)
            else:
                absolute=today.year*12+today.month-1-choice.amount+(0 if choice.complete else 1)
                year,month=divmod(absolute,12)
                start=date(year,month+1,1)
                end=today.replace(day=1) if choice.complete else today+timedelta(days=1)
            return start,end
        except (ValueError,OverflowError) as exc:
            raise HTTPException(422,'Rentang berkala berada di luar batas tanggal yang didukung.') from exc
    if choice.kind == 'today': start = today
    else:
        months = {'month':1,'3_months':3,'6_months':6,'12_months':12}[choice.kind]
        absolute = today.year*12+today.month-1-(months-1)
        year,month = divmod(absolute,12)
        start = date(year,month+1,1)
    return start,today+timedelta(days=1)


def resolve_items(questions, settings, today=None):
    from app.services.vanna_context import request_context
    today = today or hari_ini()
    if settings.question_options and len(settings.question_options) != len(questions):
        raise HTTPException(422,'Jumlah pengaturan pertanyaan tidak sesuai daftar pertanyaan.')
    items, conflicts = [], []
    for index,question in enumerate(questions):
        options = settings.question_options[index] if settings.question_options else QuestionOptions()
        period = options.period or settings.period
        grain = options.grain or settings.grain
        bounds = resolve_period(period,today)
        spec = request_context(question,question)
        explicit_years = set(spec.get('periods',[]))
        temporal = [d for d in spec.get('dimensions',[]) if d in ('day','month','year')]
        expected_dim = grain if grain!='question' else None
        comparison=bool(spec.get('comparison_periods'))
        relative=re.search(r'\b(?:seluruh periode|semua periode|hari ini|bulan ini|tahun ini|tahun lalu|bulan lalu|today|this month|this year)\b',question,re.I)
        relative_count=re.search(r'\b(\d+)\s*(hari|minggu|bulan|tahun)\s*(?:(lengkap|penuh)\s*)?terakhir\b',question,re.I)
        iso_dates=re.findall(r'\b\d{4}-\d{2}-\d{2}\b',question)
        # Date or month comparisons must survive optional form controls.
        date_pattern=r'\b(?:20\d{2}-\d{1,2}-\d{1,2}|\d{1,2}[/-]\d{1,2}[/-]20\d{2})\b'
        date_tokens=re.findall(date_pattern,question)
        comparison_cue=bool(re.search(r'\b(?:vs|versus|bandingkan|dibandingkan)\b',question,re.I))
        continuous_dates=bool(re.search(date_pattern+r'\s*(?:sampai|hingga|s/d|s\.d\.|-)\s*'+date_pattern,question,re.I))
        dated_comparison=bool(len(date_tokens)>=2 and comparison_cue and not continuous_dates)
        months=re.findall(r'\b(?:januari|februari|maret|april|mei|juni|juli|agustus|september|oktober|november|desember)\b',question,re.I)
        month_comparison=bool(len(set(m.lower() for m in months))>=2 and comparison_cue and not spec.get('month_window'))
        comparison=comparison or dated_comparison or month_comparison
        month_name=re.search(r'\b(?:januari|februari|maret|april|mei|juni|juli|agustus|september|oktober|november|desember)\b',question,re.I)
        relative_matches = bool(bounds and relative and (
            relative[0].lower() in ('hari ini','today') and bounds==(today,today+timedelta(days=1)) or
            relative[0].lower() in ('bulan ini','this month') and bounds==(today.replace(day=1),today+timedelta(days=1)) or
            relative[0].lower() in ('tahun ini','this year') and bounds==(today.replace(month=1,day=1),today+timedelta(days=1))))
        count_matches=False
        if bounds and relative_count:
            try:
                stated=PeriodChoice(kind='relative',amount=int(relative_count[1]),
                    unit={'hari':'day','minggu':'week','bulan':'month','tahun':'year'}[relative_count[2].lower()],
                    complete=bool(relative_count[3]))
                count_matches=bounds==resolve_period(stated,today)
                # Unqualified "2 bulan terakhir" may mean complete months or
                # include the current month. The explicit form resolves that
                # ambiguity. An explicit "lengkap" in the text still wins.
                if not relative_count[3] and stated.unit in ('month','year'):
                    count_matches = count_matches or bounds==resolve_period(stated.model_copy(update={'complete':True}),today)
            except (ValueError,HTTPException):
                pass
        iso_matches = bool(bounds and len(iso_dates)==2 and iso_dates==[bounds[0].isoformat(),(bounds[1]-timedelta(days=1)).isoformat()])
        full_year_matches = bool(bounds and len(explicit_years)==1 and bounds==(date(int(next(iter(explicit_years))),1,1),date(int(next(iter(explicit_years)))+1,1,1)))
        period_conflict = bool(bounds and (comparison or not iso_matches and (
            explicit_years and not full_year_matches
            or relative and not relative_matches or relative_count and not count_matches or iso_dates or month_name)))
        grain_conflict = bool(expected_dim and temporal and expected_dim not in temporal)
        loses_comparison=bool(comparison and bounds or dated_comparison and grain in ('month','year') or month_comparison and grain=='year')
        if (period_conflict or grain_conflict or loses_comparison) and (not options.replace_explicit or loses_comparison):
            conflicts.append({'index':index,'question':question,'can_replace':not loses_comparison,
                'message':'Periode/rincian dalam pertanyaan berbeda dari pilihan form. Pilih Sesuai pertanyaan atau konfirmasi penggantian. Perbandingan periode atau tanggal harus dipertahankan.'})
        scope = TemplateScope(start=bounds[0] if bounds else None,end_exclusive=bounds[1] if bounds else None,
                              grain=grain,replace_explicit=options.replace_explicit)
        items.append({'question':question,'status':'pending','template_scope':scope.model_dump(mode='json'),
                      'scope_label':scope_label(scope)})
    if conflicts:
        raise HTTPException(422,{'message':'Selesaikan konflik cakupan sebelum menjalankan.', 'conflicts':conflicts})
    fingerprint = hashlib.sha256(json.dumps({'items':items,'settings':settings.model_dump(mode='json'),'date':today.isoformat()},sort_keys=True).encode()).hexdigest()
    return {'items':items,'preview_fingerprint':fingerprint,'resolved_on':today.isoformat()}


def scope_label(scope):
    return (f"{scope.start.isoformat()} sampai {(scope.end_exclusive-timedelta(days=1)).isoformat()}" if scope.start else 'Periode sesuai pertanyaan') + ' · ' + {'question':'Rincian sesuai pertanyaan','day':'Harian','month':'Bulanan','year':'Tahunan'}[scope.grain]


def apply_scope(spec, scope):
    result = deepcopy(spec)
    if not scope: return result
    scope = TemplateScope.model_validate(scope)
    if scope.start:
        bounds = {'start':scope.start.isoformat(),'end_exclusive':scope.end_exclusive.isoformat(),'origin':'template_form'}
        result['date_range'] = bounds
        result.pop('date_ranges',None)
        years = [str(year) for year in range(scope.start.year,(scope.end_exclusive-timedelta(days=1)).year+1)]
        result.update(periods=years,comparison_periods=[],month_window=None)
        for domain in result.get('domains',{}).values():
            domain.pop('date_ranges',None)
            domain.update(date_range=deepcopy(bounds),periods=years,all_periods=False,period_kind='date_range',period_origin='template_form')
    if scope.grain != 'question':
        temporal = {'year','month','day','week','tahun','bulan','tanggal','hari'}
        result['dimensions'] = [d for d in result.get('dimensions',[]) if d not in temporal] + [scope.grain]
    result['template_scope'] = scope.model_dump(mode='json')
    result.setdefault('provenance',{})['template_scope'] = 'confirmed_template_form'
    return result


def scope_instruction(spec):
    bounds = spec.get('date_range')
    scope = spec.get('template_scope') or {}
    if not bounds and scope.get('grain','question') == 'question': return ''
    text = '\n\nCAKUPAN FORM YANG DIKONFIRMASI PENGGUNA (berlaku pada semua domain laporan ini): '
    if bounds:
        text += f"Tanggal sumber masing-masing domain >= {bounds['start']} dan < {bounds['end_exclusive']}. Gunakan batas persis ini, jangan memperluas ke satu tahun penuh. "
    if scope.get('grain','question') != 'question':
        text += 'Rincian waktu '+{'day':'per hari','month':'per bulan','year':'per tahun'}[scope['grain']]+'. Pertahankan dimensi non-waktu, metrik, ranking dan pengecualian pengguna. '
    if scope.get('replace_explicit'): text += 'Pilihan form ini menggantikan periode/rincian waktu lama yang bertentangan pada teks pertanyaan. '
    text += 'Harian harus memakai tanggal lengkap, bukan hanya nomor hari. Bulanan lintas tahun harus memakai tanggal bulan lengkap atau tahun+bulan, agar bulan dari tahun berbeda tidak dijumlahkan bersama. Jangan mengganti sumber tanggal/rumus metrik KB. Simpan cakupan ini saat pengguna hanya mengubah rincian hasil.'
    return text
