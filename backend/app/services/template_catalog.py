"""Bounded private template catalog. Search is applied before pagination."""
import unicodedata
import re
from math import ceil


def search_words(value):
    text=''.join(c for c in unicodedata.normalize('NFKD',value.lower()) if not unicodedata.combining(c))
    return re.sub(r'[^\w]+',' ',text.replace('_',' '),flags=re.UNICODE).split()


# PostgreSQL normalize requires the UTF8 database used by this application.
# JSON array text includes every question. POSITION treats % and _ as text,
# and all user input stays in bound parameters.
_TEXT="regexp_replace(regexp_replace(lower(normalize(name || ' ' || questions::text, NFKD)), '[̀-ͯ]', '', 'g'), '[^[:alnum:]]+', ' ', 'g')"
_WHERE=f"user_id=$1 AND NOT EXISTS (SELECT 1 FROM unnest($2::text[]) word WHERE position(word in {_TEXT})=0)"


async def template_catalog(connection,user_id,page=1,per_page=10,q='',sort='updated'):
    words=search_words(q)
    total=await connection.fetchval(f'SELECT COUNT(*) FROM question_templates WHERE {_WHERE}',user_id,words)
    pages=max(1,ceil(total/per_page))
    actual_page=min(page,pages)
    order='lower(name),id' if sort=='name' else 'updated_at DESC,id DESC'
    rows=await connection.fetch(f'SELECT * FROM question_templates WHERE {_WHERE} ORDER BY {order} LIMIT $3 OFFSET $4',
                                user_id,words,per_page,(actual_page-1)*per_page)
    return rows,{'page':actual_page,'per_page':per_page,'total':total,'total_pages':pages}
