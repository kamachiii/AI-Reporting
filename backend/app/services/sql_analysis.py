"""Canonical date-part AST for analysis only. Never used by the SQL runner.

Fase 1.3 (kalender kanonik): SQL logis yang sama harus menghasilkan pohon yang sama di semua dialek, supaya gerbang
makna (grain bulan, filter tahun) memberi vonis yang sama. Bentuk kanonik:
- bagian tanggal  -> EXTRACT(<unit> FROM kolom)   (YEAR()/MONTH()/toYear()/toMonth()/toQuarter())
- potong tanggal  -> TimestampTrunc(kolom, unit)   (DATE_TRUNC, DATETRUNC, toStartOf*, toYYYYMM, format '%Y-%m')
- literal tanggal -> CAST('...' AS DATE/DATETIME)  (toDate('...'), toDateTime('...'))
Pembungkus tanggal implisit dari parser (TsOrDsToDate/TsOrDsToTimestamp di SQL Server/MySQL) dibuang dari kolom.
"""
import sqlglot
from sqlglot import exp
from app.services.database_source import current_dialect
from app.services.native_sql_dialect import parser_dialect

_BAGIAN = {'toyear': 'YEAR', 'tomonth': 'MONTH', 'toquarter': 'QUARTER', 'todayofmonth': 'DAY'}
_POTONG = {'tostartofyear': 'YEAR', 'tostartofquarter': 'QUARTER', 'tostartofmonth': 'MONTH',
           'tostartofweek': 'WEEK', 'tomonday': 'WEEK', 'tostartofday': 'DAY', 'toyyyymm': 'MONTH'}
_LITERAL = {'todate': exp.DataType.Type.DATE, 'todate32': exp.DataType.Type.DATE,
            'todatetime': exp.DataType.Type.DATETIME, 'todatetime64': exp.DataType.Type.DATETIME}
# Format teks tanggal yang setara dengan memotong ke satu grain (DATE_FORMAT MySQL, TO_CHAR PostgreSQL,
# formatDateTime ClickHouse setelah dinormalisasi sqlglot ke format strftime).
_FORMAT_GRAIN = {'%Y': 'YEAR', '%Y-%m': 'MONTH', '%Y%m': 'MONTH', '%Y/%m': 'MONTH', '%m-%Y': 'MONTH',
                 '%m/%Y': 'MONTH', '%Y-%m-01': 'MONTH'}
# Format harian sengaja tidak dikanonikkan: pemeriksa lama membaca token bulan/tahun dari formatnya langsung.


def _tanpa_pembungkus(node):
    while isinstance(node, (exp.TsOrDsToDate, exp.TsOrDsToTimestamp)) and node.this is not None:
        node = node.this
    return node


def _potong(kolom, unit):
    return exp.TimestampTrunc(this=_tanpa_pembungkus(kolom).copy(), unit=exp.Var(this=unit))


def parse_analysis(sql,**kwargs):
    tree=sqlglot.parse_one(sql,read=parser_dialect(kwargs.pop('read',current_dialect())),**kwargs)
    return kanonikkan(tree)


def kanonikkan(tree):
    """Bentuk kanonik pohon yang sudah diurai (salinan baru; pohon asli tidak diubah)."""
    def canonical(node):
        if isinstance(node, exp.Anonymous) and len(node.expressions) == 1:
            nama = node.name.lower()
            arg = node.expressions[0]
            if nama in _BAGIAN:
                return exp.Extract(this=exp.Var(this=_BAGIAN[nama]), expression=_tanpa_pembungkus(arg).copy())
            if nama in _POTONG:
                return _potong(arg, _POTONG[nama])
            if nama in _LITERAL and isinstance(arg, exp.Literal) and arg.is_string:
                return exp.Cast(this=arg.copy(), to=exp.DataType.build(_LITERAL[nama]))
        # toDateTime64('2023-01-01 00:00:00', 3): argumen kedua hanya presisi; zona waktu (string) tidak diratakan.
        if (isinstance(node, exp.Anonymous) and node.name.lower() == 'todatetime64' and len(node.expressions) == 2
                and isinstance(node.expressions[0], exp.Literal) and node.expressions[0].is_string
                and isinstance(node.expressions[1], exp.Literal) and not node.expressions[1].is_string):
            return exp.Cast(this=node.expressions[0].copy(), to=exp.DataType.build(_LITERAL['todatetime64']))
        for cls,unit in ((exp.Year,'YEAR'),(exp.Month,'MONTH'),(exp.Day,'DAY')):
            if isinstance(node,cls):
                return exp.Extract(this=exp.Var(this=unit),expression=_tanpa_pembungkus(node.this).copy())
        if isinstance(node, exp.Extract):
            inti = _tanpa_pembungkus(node.expression)
            if inti is not node.expression:
                return exp.Extract(this=node.this.copy(), expression=inti.copy())
        if isinstance(node, (exp.TimestampTrunc, exp.DateTrunc)) and node.args.get('unit') is not None:
            inti = _tanpa_pembungkus(node.this)
            if inti is not node.this:
                return node.__class__(this=inti.copy(), unit=node.args['unit'].copy())
        if isinstance(node, exp.TimeToStr):
            fmt = node.args.get('format')
            unit = _FORMAT_GRAIN.get(fmt.this) if isinstance(fmt, exp.Literal) else None
            # Hanya format atas kolom mentah yang setara potong tanggal. TO_CHAR(DATE_TRUNC('month', x),
            # 'YYYY-MM-DD') tetap bergrain bulan: potongan di dalamnya yang menentukan.
            inti = _tanpa_pembungkus(node.this)
            while isinstance(inti, (exp.Cast, exp.Paren)):
                inti = inti.this
            if unit and isinstance(inti, exp.Column):
                return _potong(inti, unit)
        return node
    return tree.transform(canonical)
