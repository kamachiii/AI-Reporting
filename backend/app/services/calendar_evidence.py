"""Calendar evidence for presentation only; never edits or executes SQL.

Unknown predicates impose no proven calendar restriction. AND intersects known
bounds, OR keeps only restrictions proved in both arms, NOT proves none. Gaps
remain gaps. Constraints describe query filters, not observed transaction days.
"""
from dataclasses import dataclass
from datetime import date,timedelta
import re
from sqlglot import exp
from sqlglot.optimizer.scope import build_scope,Scope
from app.services.sql_analysis import parse_analysis


@dataclass(frozen=True)
class Bounds:
    intervals:tuple
    dates:frozenset


def _merge(intervals):
    ordered=sorted(intervals,key=lambda pair:pair[0] if pair[0] is not None else -1)
    result=[]
    for lower,upper in ordered:
        if lower is not None and upper is not None and lower>=upper:continue
        if result and (result[-1][1] is None or lower is None or lower<=result[-1][1]):
            previous=result.pop()
            result.append((previous[0],None if upper is None or previous[1] is None else max(upper,previous[1])))
        else:result.append((lower,upper))
    return tuple(result)


def _intersection(left,right):
    result=[]
    for a,b in left:
        for c,d in right:
            lower=c if a is None else a if c is None else max(a,c)
            upper=d if b is None else b if d is None else min(b,d)
            result.append((lower,upper))
    return _merge(result)


def _date_argument(node):
    """Only native, direct date conversions; never arbitrary literal search."""
    while node is not None:
        if isinstance(node,exp.Paren):node=node.this
        elif isinstance(node,(exp.Cast,exp.TryCast)):
            if str(node.args.get('to')).upper() not in {'DATE','TIMESTAMP','DATETIME','DATETIME2'}:return None
            node=node.this
        elif isinstance(node,exp.Convert):
            if str(node.this).upper() not in {'DATE','TIMESTAMP','DATETIME','DATETIME2'}:return None
            style=node.args.get('style')
            if style is not None and (not isinstance(style,exp.Literal) or str(style.this) not in {'23','120','121','126'}):return None
            node=node.expression
        elif isinstance(node,(exp.TsOrDsToDate,exp.Date)):
            if any(value is not None for key,value in node.args.items() if key!='this'):return None
            node=node.this
        elif isinstance(node,exp.Anonymous) and node.name.lower() in {'todate','todatetime','todate32'}:
            if len(node.expressions)!=1:return None
            node=node.expressions[0]
        else:return node
    return None


def _constant_date(node):
    node=_date_argument(node)
    if not isinstance(node,exp.Literal) or not node.is_string:return None
    # Non-midnight/tz literals need a time-aware proof, not a guessed day range.
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}(?:[ T]00:00:00(?:\.0+)?)?',str(node.this)):return None
    try:return date.fromisoformat(str(node.this)[:10])
    except ValueError:return None


def _source_key(node,scope=None,seen=None):
    node=_date_argument(node)
    if not isinstance(node,exp.Column):return None
    if scope is None:return node.sql()
    seen=seen or set();identity=(id(scope),node.sql())
    if identity in seen:return None
    sources=[source for alias,(_,source) in scope.selected_sources.items()
             if not node.table or alias==node.table]
    if len(sources)!=1:return None
    source=sources[0]
    if isinstance(source,exp.Table):
        physical=source.copy();physical.set('alias',None)
        return physical.sql()+'.'+node.this.sql()
    if not isinstance(source,Scope) or not isinstance(source.expression,exp.Select):return None
    projections=source.expression.expressions
    projection=next((p for p in projections if p.alias_or_name==node.name),None)
    if projection is None and any(isinstance(p,exp.Star) or isinstance(p.this,exp.Star) for p in projections):
        return _source_key(exp.column(node.name),source,seen|{identity})
    body=projection.this if isinstance(projection,exp.Alias) else projection
    return _source_key(body,source,seen|{identity})


def _combine(left,right,conjunction):
    keys=left.keys()|right.keys() if conjunction else left.keys()&right.keys()
    result={}
    for key in keys:
        if key not in left:result[key]=right[key];continue
        if key not in right:result[key]=left[key];continue
        a,b=left[key],right[key]
        intervals=_intersection(a.intervals,b.intervals) if conjunction else _merge(a.intervals+b.intervals)
        dates=frozenset(d for d in a.dates|b.dates if any(
            (lo is None or lo-1<=d.toordinal()) and (hi is None or d.toordinal()<=hi) for lo,hi in intervals))
        if intervals==((None,None),):dates=frozenset()
        result[key]=Bounds(intervals,dates)
    return result


def _month_restrictions(predicate,scope):
    """Guaranteed recurring months; no date/year is invented by this reader."""
    if isinstance(predicate,exp.Paren):return _month_restrictions(predicate.this,scope)
    if isinstance(predicate,(exp.And,exp.Or)):
        left=_month_restrictions(predicate.this,scope);right=_month_restrictions(predicate.expression,scope)
        conjunction=isinstance(predicate,exp.And)
        keys=left.keys()|right.keys() if conjunction else left.keys()&right.keys()
        return {key:(left[key]&right[key] if conjunction else left[key]|right[key])
                if key in left and key in right else left.get(key,right.get(key)) for key in keys}
    if not isinstance(predicate,(exp.EQ,exp.In)):return {}
    extract=predicate.this
    if not isinstance(extract,exp.Extract) or str(extract.this).upper()!='MONTH':return {}
    key=_source_key(extract.expression,scope)
    values=predicate.expressions if isinstance(predicate,exp.In) else [predicate.expression]
    if not key or not values or any(not isinstance(v,exp.Literal) or not re.fullmatch(r'\d{1,2}',str(v.this))
                                   or not 1<=int(v.this)<=12 for v in values):return {}
    return {key:frozenset(int(v.this) for v in values)}


def _apply_month_restrictions(bounds,months):
    result=dict(bounds)
    for key,selected in months.items():
        value=result.get(key)
        if value is None or any(low is None or high is None for low,high in value.intervals):continue
        narrowed=[]
        try:
            for low,high in value.intervals:
                first,last=date.fromordinal(low).year,date.fromordinal(high-1).year
                if last-first>200:
                    narrowed=None;break  # Bounded analysis budget; no invented proof.
                for year in range(first,last+1):
                    for month in selected:
                        start=date(year,month,1).toordinal()
                        end=date(year+(month==12),month%12+1,1).toordinal()
                        narrowed.extend(_intersection(((low,high),),((start,end),)))
        except (ValueError,OverflowError):continue
        if narrowed is None:continue
        intervals=_merge(narrowed)
        dates={day for day in value.dates if any(low-1<=day.toordinal()<=high for low,high in intervals)}
        dates.update(date.fromordinal(day) for low,high in intervals for day in (low,high-1))
        result[key]=Bounds(intervals,frozenset(dates))
    return result


def _restriction(predicate,*,year_dates,scope=None):
    if isinstance(predicate,exp.Paren):return _restriction(predicate.this,year_dates=year_dates,scope=scope)
    if isinstance(predicate,(exp.And,exp.Or)):
        left=_restriction(predicate.this,year_dates=year_dates,scope=scope)
        right=_restriction(predicate.expression,year_dates=year_dates,scope=scope)
        combined=_combine(left,right,isinstance(predicate,exp.And))
        return (_apply_month_restrictions(combined,_month_restrictions(predicate,scope))
                if isinstance(predicate,exp.And) else combined)
    # Do not walk into NOT/CASE/EXISTS or other opaque expressions.
    if not isinstance(predicate,(exp.EQ,exp.In,exp.Between,exp.GTE,exp.GT,exp.LTE,exp.LT)):return {}
    left=predicate.this
    if isinstance(left,exp.Extract) and str(left.this).upper()=='YEAR' and isinstance(predicate,(exp.EQ,exp.In)):
        key=_source_key(left.expression,scope)
        values=predicate.expressions if isinstance(predicate,exp.In) else [predicate.expression]
        if not key or not values:return {}
        intervals=[];dates=set()
        for value in values:
            if not isinstance(value,exp.Literal) or not re.fullmatch(r'20\d{2}',str(value.this)):return {}
            year=int(value.this);start=date(year,1,1);end=date(year+1,1,1)
            intervals.append((start.toordinal(),end.toordinal()))
            if year_dates:dates.update((start,end-timedelta(days=1)))
        return {key:Bounds(_merge(intervals),frozenset(dates))}
    key=_source_key(left,scope)
    if isinstance(predicate,(exp.In,exp.Between)):
        if not key:return {}
        values=predicate.expressions if isinstance(predicate,exp.In) else [predicate.args.get('low'),predicate.args.get('high')]
        parsed=[_constant_date(v) for v in values]
        if not parsed or any(d is None for d in parsed):return {}
        intervals=([(d.toordinal(),d.toordinal()+1) for d in parsed] if isinstance(predicate,exp.In)
                   else [(parsed[0].toordinal(),parsed[1].toordinal()+1)])
        return {key:Bounds(_merge(intervals),frozenset(parsed))}
    right=predicate.expression;bound=_constant_date(right);kind=type(predicate)
    if not key:
        key=_source_key(right,scope);bound=_constant_date(left)
        kind={exp.GT:exp.LT,exp.GTE:exp.LTE,exp.LT:exp.GT,exp.LTE:exp.GTE,exp.EQ:exp.EQ}[kind]
    if not key or bound is None:return {}
    ordinal=bound.toordinal()
    interval={exp.EQ:(ordinal,ordinal+1),exp.GTE:(ordinal,None),exp.GT:(ordinal+1,None),
              exp.LTE:(None,ordinal+1),exp.LT:(None,ordinal)}[kind]
    dates={bound}
    if kind is exp.LT and ordinal>1:dates.add(bound-timedelta(days=1))
    return {key:Bounds((interval,),frozenset(dates))}


def sql_calendar_constraints(sql):
    """Reachable FROM/UNION scopes only, excluding unused and EXISTS subqueries."""
    seen=set();scopes=[]
    def collect(scope):
        if scope is None or id(scope) in seen:return
        seen.add(id(scope));scopes.append(scope)
        for _,source in scope.selected_sources.values():
            if isinstance(source,Scope):collect(source)
        for source in scope.set_operation_scopes:collect(source)
    def narrowed(where):
        return any(str(e.this).upper()!='YEAR' for e in where.find_all(exp.Extract)) or any(
            literal.is_string and re.match(r'^\d{4}-\d{2}-\d{2}',str(literal.this)) for literal in where.find_all(exp.Literal))
    def visit(scope):
        if scope is None:return {}
        if scope.set_operation_scopes:
            children=[visit(child) for child in scope.set_operation_scopes]
            result=children[0]
            # EXCEPT's right arm is excluded evidence, not a positive period.
            if isinstance(scope.expression,exp.Except):return result
            for child in children[1:]:result=_combine(result,child,isinstance(scope.expression,exp.Intersect))
            return result
        result={}
        where=scope.expression.args.get('where')
        if where:
            # YEAR plus a narrower, unsupported calendar predicate cannot prove
            # whole-year endpoints. Explicit date literals remain literal bounds.
            result=_restriction(where.this,year_dates=year_dates,scope=scope)
        for _,source in scope.selected_sources.values():
            if isinstance(source,Scope):result=_combine(result,visit(source),True)
        return result
    try:
        root=build_scope(parse_analysis(sql));collect(root)
        year_dates=not any(narrowed(s.expression.args['where']) for s in scopes if s.expression.args.get('where'))
        return [value for value in visit(root).values() if value.intervals and value.intervals!=((None,None),)]
    except (ValueError,TypeError,AttributeError):return []
    except Exception:
        # Unsupported analysis is unavailable evidence, never permission.
        return []


def sql_boundary_dates(sql):
    return set().union(*(value.dates for value in sql_calendar_constraints(sql)))


MONTHS='januari februari maret april mei juni juli agustus september oktober november desember'.split()
MONTH_INDEX={name:i+1 for i,name in enumerate(MONTHS)}
MONTH_INDEX.update({name[:3]:i+1 for i,name in enumerate(MONTHS)})
MONTH_INDEX.update(ags=8,sept=9)
NAMED_DATE=r'\d{1,2}\s+(?:'+('|'.join(sorted(MONTH_INDEX,key=len,reverse=True)))+r')\.?\s+(?:20\d{2})'
DATE_TEXT=r'(?:20\d{2}-\d{1,2}-\d{1,2}|\d{1,2}/\d{1,2}/20\d{2}|\d{1,2}-\d{1,2}-20\d{2}|'+NAMED_DATE+r')'
DATE_LEFT_BOUNDARY=r'(?<![\w./-])'
DATE_RIGHT_BOUNDARY=r'(?![\w/-]|\.\w)'
RANGE_PATTERN=re.compile(DATE_LEFT_BOUNDARY+r'(?P<start>'+DATE_TEXT+r')\s*(?:s\.?\s*d\.?|sampai|hingga|[-–—])\s*(?P<exclusive><|sebelum\s+)?\s*(?P<end>'+DATE_TEXT+r')'+DATE_RIGHT_BOUNDARY,re.I)


def _narrative_date(text):
    try:
        if re.fullmatch(r'20\d{2}-\d{1,2}-\d{1,2}',text):
            year,month,day=map(int,text.split('-'))
            return date(year,month,day)
        if re.fullmatch(r'\d{1,2}/\d{1,2}/20\d{2}|\d{1,2}-\d{1,2}-20\d{2}',text):
            day,month,year=map(int,re.split(r'[/-]',text))
            return date(year,month,day)
        day,month,year=text.split()
        return date(int(year),MONTH_INDEX[month.rstrip('.').casefold()],int(day))
    except (ValueError,KeyError):return None


def is_calendar_date_text(text):
    """Calendar endpoints must not be hidden as returned entity identities."""
    return _narrative_date(text.strip()) is not None or bool(re.fullmatch(
        r'20\d{2}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?',text.strip()))


def unsupported_date_ranges(narrative,sql):
    """Do not let two proved endpoints turn an OR gap into continuous scope.

    This checks explicit date spans only where SQL proves a disjoint calendar.
    It does not claim to understand all free-language period assertions.
    """
    statements=[sql] if isinstance(sql,str) else sql
    constraints=[value for statement in statements for value in sql_calendar_constraints(statement)]
    disjoint=any(len(value.intervals)>1 for value in constraints)
    rejected=[]
    # Compact same-month ranges need the same scope proof as full endpoints.
    # Otherwise their day numbers can accidentally match a money/count cell.
    years=set()
    for value in constraints:
        for a,b in value.intervals:
            if a is not None and b is not None and a<b:
                years.update(range(date.fromordinal(a).year,date.fromordinal(b-1).year+1))
    short=re.compile(r'(?<![\w./-])(?P<first>\d{1,2})\s*[-–—]\s*(?P<last>\d{1,2})\s+'
        r'(?P<month>'+('|'.join(sorted(MONTH_INDEX,key=len,reverse=True)))+r')\b'
        r'(?:\.?\s+(?P<year>20\d{2})\b)?',re.I)
    for match in short.finditer(narrative or ''):
        prefix=(narrative or '')[max(0,match.start()-40):match.start()]
        if re.search(r'\b(?:bukan|tidak mencakup)\s*(?:rentang\s*)?$',prefix,re.I):continue
        if not constraints or not disjoint and not re.search(
                r'\b(?:cakupan|periode|rentang)(?:\s+tanggal)?\s*$',prefix,re.I):continue
        declared=match['year']
        if declared is None and len(years)!=1:continue
        year=int(declared) if declared else next(iter(years))
        try:
            month=MONTH_INDEX[match['month'].casefold()]
            start,end=date(year,month,int(match['first'])),date(year,month,int(match['last']))
        except ValueError:
            rejected.append({'text':match[0],'reason':'invalid_date_range'})
            continue
        low,high=start.toordinal(),end.toordinal()+1
        if low<high and any(a is not None and b is not None and a<=low and b>=high
                           for value in constraints for a,b in value.intervals):continue
        rejected.append({'text':match[0],'start':start.isoformat(),'end':end.isoformat(),
                         'end_exclusive':False,'reason':'span_not_covered_by_query_calendar'})
    if not disjoint:return rejected
    for match in RANGE_PATTERN.finditer(narrative or ''):
        prefix=(narrative or '')[max(0,match.start()-24):match.start()]
        if re.search(r'\b(?:bukan|tidak mencakup)\s*(?:rentang\s*)?$',prefix,re.I):continue
        start,end=_narrative_date(match['start']),_narrative_date(match['end'])
        if not start or not end:continue
        low,high=start.toordinal(),end.toordinal()+(0 if match['exclusive'] else 1)
        covers=lambda value:any((a is None or a<=low) and (b is None or b>=high) for a,b in value.intervals)
        if low<high and any(covers(value) for value in constraints):continue
        rejected.append({'text':match[0],'start':start.isoformat(),'end':end.isoformat(),
                         'end_exclusive':bool(match['exclusive']),'reason':'span_not_covered_by_query_calendar'})
    return rejected
