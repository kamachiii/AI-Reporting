"""Admin monitoring from the local core, with one read-only snapshot and scope."""
from datetime import datetime,timedelta
from decimal import Decimal
from math import ceil
from app.services.ai_usage import LOCAL_ZONE,local_day_bounds
from app.services.usage_reporting import usage_report,usage_period_bounds,_WHERE
from app.services.audit_reporting import RESULT_STATE_SQL
from app.services.dashboard_banding import periode_pembanding,ringkasan_pembanding,rincian_cabang

_STATE=RESULT_STATE_SQL


def chart_grain(period,earliest,end):
    if period=='today': return 'hour',1
    if period=='month': return 'day',1
    if period=='year': return 'month',1
    if period=='custom' and earliest and (end-earliest).days<=62: return 'day',1
    first=(earliest.astimezone(LOCAL_ZONE) if earliest else end.astimezone(LOCAL_ZONE))
    last=(end-timedelta(microseconds=1)).astimezone(LOCAL_ZONE)
    months=(last.year-first.year)*12+last.month-first.month+1
    return ('month',1) if months<=36 else ('year',max(1,ceil((last.year-first.year+1)/36)))


def bucket_expression(grain,stride):
    if grain=='year' and stride>1:
        return "make_date(1+(((extract(year FROM created_at AT TIME ZONE 'Asia/Jakarta')::int-1)/$4::int)*$4),1,1)::timestamp",stride
    return "date_trunc($4::text,created_at AT TIME ZONE 'Asia/Jakarta')",grain


def public_bucket(value):
    return value.replace(tzinfo=LOCAL_ZONE).isoformat()


async def dashboard_report(connection,period='month',branch=None,now=None,offset=0,*,bounds=None,branch_codes=None,company_code=None,branch_selection=None):
    now=now or datetime.now(LOCAL_ZONE)
    start,end=bounds if bounds is not None else usage_period_bounds(period,now)
    where=_WHERE
    selected_branch=branch
    if branch_codes is not None:
        from app.services.admin_report_scope import BRANCHES_WHERE
        where,selected_branch=BRANCHES_WHERE,branch_codes
    extra={'bounds':bounds,'branch_codes':branch_codes} if bounds is not None or branch_codes is not None else {}
    usage=await usage_report(connection,branch,None,period,offset=offset,limit=30,now=now,**extra)
    activity=dict(await connection.fetchrow(f"""WITH scoped AS MATERIALIZED (SELECT created_at,execution_time_ms,COALESCE(ai_json_filter->>'category','')='admin' AS is_admin, {_STATE} AS result_state FROM audit_logs WHERE {where})
        SELECT COUNT(*) AS total, COUNT(*) FILTER(WHERE result_state='success') AS success,
        COUNT(*) FILTER(WHERE result_state='partial') AS partial,
        COUNT(*) FILTER(WHERE result_state='error') AS error,
        COUNT(*) FILTER(WHERE result_state='rejected') AS rejected,
        COUNT(*) FILTER(WHERE result_state='other') AS other,
        COUNT(*) FILTER(WHERE is_admin) AS admin_actions,
        COUNT(*) FILTER(WHERE NOT is_admin) AS chat_total,
        COUNT(*) FILTER(WHERE NOT is_admin AND result_state='success') AS chat_success,
        AVG(execution_time_ms) FILTER(WHERE NOT is_admin AND result_state='success' AND execution_time_ms>=0) AS chat_avg_latency_ms,
        PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY execution_time_ms)
            FILTER(WHERE NOT is_admin AND result_state='success' AND execution_time_ms>=0) AS chat_p95_latency_ms,
        AVG(execution_time_ms) FILTER(WHERE result_state='success' AND execution_time_ms>=0) AS avg_latency_ms
        FROM scoped""",selected_branch,start,end))
    activity['success_rate']=round(activity['success']/activity['total']*100,1) if activity['total'] else None
    activity['chat_avg_latency_ms']=float(activity['chat_avg_latency_ms']) if activity.get('chat_avg_latency_ms') is not None else None
    activity['avg_latency_ms']=float(activity['avg_latency_ms']) if activity['avg_latency_ms'] is not None else None
    # p95: 1 dari 20 chat sukses lebih lambat dari angka ini; rata-rata saja menyembunyikan ekor yang lambat.
    activity['chat_p95_latency_ms']=float(activity['chat_p95_latency_ms']) if activity.get('chat_p95_latency_ms') is not None else None
    earliest=await connection.fetchval(f"""SELECT MIN(first_at) FROM (
        SELECT MIN(created_at) AS first_at FROM audit_logs WHERE {where}
        UNION ALL SELECT MIN(created_at) FROM ai_usage_calls WHERE {where}) source""",selected_branch,start,end)
    grain,stride=chart_grain(period,start if period=='custom' else earliest,end)
    bucket,parameter=bucket_expression(grain,stride)
    audit=await connection.fetch(f"""WITH scoped AS MATERIALIZED (SELECT created_at,execution_time_ms,COALESCE(ai_json_filter->>'category','')='admin' AS is_admin, {_STATE} AS result_state FROM audit_logs WHERE {where})
        SELECT {bucket} AS bucket, COUNT(*) AS total,
        COUNT(*) FILTER(WHERE result_state='success') AS success,
        COUNT(*) FILTER(WHERE result_state='partial') AS partial,
        COUNT(*) FILTER(WHERE result_state='error') AS error,
        COUNT(*) FILTER(WHERE result_state='rejected') AS rejected,
        COUNT(*) FILTER(WHERE result_state='other') AS other
        FROM scoped GROUP BY 1 ORDER BY 1""",selected_branch,start,end,parameter)
    tokens=await connection.fetch(f"""SELECT {bucket} AS bucket,
        COALESCE(SUM(total_tokens),0)::bigint AS reported_tokens,
        COALESCE(SUM(estimated_tokens) FILTER(WHERE total_tokens IS NULL),0)::bigint AS estimated_tokens,
        COALESCE(SUM(cached_input_tokens),0)::bigint AS cached_input_tokens,
        COUNT(*) AS calls FROM ai_usage_calls WHERE {where} GROUP BY 1 ORDER BY 1""",selected_branch,start,end,parameter)
    prices=await connection.fetch(f"""SELECT {bucket} AS bucket,currency,SUM(estimated_cost)::text AS estimated_cost,
        COUNT(*) FILTER(WHERE estimated_cost IS NULL) AS unpriced_calls
        FROM ai_usage_calls WHERE {where} GROUP BY 1,2 ORDER BY 1,2""",selected_branch,start,end,parameter)
    timeline={}
    for rows in (audit,tokens):
        for row in rows:
            values=dict(row);key=public_bucket(values.pop('bucket'))
            timeline.setdefault(key,{'date':key,'total':0,'success':0,'partial':0,'error':0,'rejected':0,'other':0,
                'reported_tokens':None,'estimated_tokens':None,'cached_input_tokens':None,'calls':0}).update(values)
    # Explicit failure identity only. Unknown history is not labeled security.
    from app.services.query_failure import MESSAGES
    identity="COALESCE(ai_json_filter#>>'{failure,code}',ai_json_filter#>>'{trace,failure,code}','unknown')"
    reasons=await connection.fetch(f"""SELECT CASE WHEN {identity}=ANY($4::text[]) THEN {identity} ELSE 'unknown' END AS code, COUNT(*) AS count
        FROM audit_logs WHERE {where} AND ({_STATE})<>'success'
        GROUP BY 1 ORDER BY 2 DESC,1 LIMIT 6""",selected_branch,start,end,list(MESSAGES))
    reason_counts={}
    for row in reasons:
        code=row['code'] if row['code'] in MESSAGES else 'unknown'
        reason_counts[code]=reason_counts.get(code,0)+row['count']
    # Quota is always today's WIB scope, independently of the selected report.
    today_start,today_end=local_day_bounds(now)
    quota_where='($1::text IS NULL OR t.branch_code=$1)' if branch_codes is None else '($1::text[] IS NULL OR t.branch_code=ANY($1))'
    branches=await connection.fetch(f"""WITH used AS (
        SELECT branch_code,COALESCE(SUM(total_tokens),0)::bigint AS reported_tokens,
        COALESCE(SUM(estimated_tokens) FILTER(WHERE total_tokens IS NULL),0)::bigint AS estimated_tokens,
        COUNT(*) FILTER(WHERE total_tokens IS NULL) AS unknown_calls,
        COALESCE(SUM(estimated_cost) FILTER(WHERE currency='USD'),0)::text AS usd_cost,
        COUNT(*) FILTER(WHERE currency IS DISTINCT FROM 'USD' OR estimated_cost IS NULL) AS usd_unknown_calls
        FROM ai_usage_calls WHERE created_at >= $2 AND created_at < $3 GROUP BY branch_code)
        SELECT t.branch_code,COALESCE(b.name,t.branch_code) AS branch_name,t.is_active,
        t.daily_token_quota AS quota,t.daily_cost_quota_usd::text AS usd_quota,
        COALESCE(u.reported_tokens,0) AS reported_tokens,
        COALESCE(u.estimated_tokens,0) AS estimated_tokens,COALESCE(u.unknown_calls,0) AS unknown_calls,
        COALESCE(u.usd_cost,'0') AS usd_cost,COALESCE(u.usd_unknown_calls,0) AS usd_unknown_calls
        FROM tenants t LEFT JOIN branches b ON b.code=t.branch_code LEFT JOIN used u ON u.branch_code=t.branch_code
        WHERE {quota_where} ORDER BY t.branch_code""",selected_branch,today_start,today_end)
    quotas=[]
    for row in branches:
        value=dict(row);used=value['reported_tokens']+value['estimated_tokens']
        usd_used=Decimal(value['usd_cost']);usd_quota=Decimal(value['usd_quota']) if value['usd_quota'] is not None else None
        token_pct=round(used/value['quota']*100,1) if value['quota'] else None
        usd_pct=round(float(usd_used/usd_quota*100),1) if usd_quota else None
        value.update(used=used,remaining=max(0,value['quota']-used) if value['quota'] is not None and value['quota']>0 else None,
            usd_cost=str(usd_used),usd_remaining=str(max(Decimal(0),usd_quota-usd_used)) if usd_quota is not None else None,
            token_percentage=token_pct,usd_percentage=usd_pct,
            percentage=max((pct for pct in (token_pct,usd_pct) if pct is not None),default=0),
            usd_cost_complete=value['usd_unknown_calls']==0)
        quotas.append(value)
    options=await connection.fetch('''SELECT COALESCE(b.code,t.branch_code) AS branch_code,COALESCE(b.name,t.branch_code) AS branch_name,
        COALESCE(t.is_active,b.is_active) AS is_active,b.company_code,c.name AS company_name
        FROM branches b FULL JOIN tenants t ON t.branch_code=b.code LEFT JOIN companies c ON c.code=b.company_code ORDER BY 1''')
    companies=await connection.fetch('SELECT code,name,is_active FROM companies ORDER BY name,code')
    # Pembanding dan rincian memakai klausa cakupan yang sama, jadi tidak keluar dari wilayah admin.
    comparison=await ringkasan_pembanding(connection,where,selected_branch,periode_pembanding(period,start,end,now))
    breakdown=await rincian_cabang(connection,where,selected_branch,start,end)
    return {'scope':{'period':period,'branch_code':branch,'start':start,'end_exclusive':end,'timezone':'UTC+07:00',
            'branch_codes':branch_selection if branch_selection is not None else branch_codes,
            'company_code':company_code,'generated_at':now,'grain':grain,'year_stride':stride,'first_recorded_at':earliest},
        'activity':activity,'usage':usage,'comparison':comparison,'branch_breakdown':breakdown,
        'timeline':[timeline[key] for key in sorted(timeline)],
        'cost_timeline':[{'date':public_bucket(row['bucket']),'currency':row['currency'],'estimated_cost':row['estimated_cost'],
            'unpriced_calls':row['unpriced_calls']} for row in prices],
        'reasons':[{'code':key,'count':value} for key,value in reason_counts.items()],
        'quotas':quotas,'branch_options':[dict(row) for row in options],
        'company_options':[dict(row) for row in companies],
        'quota_scope':{'start':today_start,'end_exclusive':today_end,'timezone':'UTC+07:00'}}
