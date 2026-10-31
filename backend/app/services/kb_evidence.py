"""Small provenance-only records; never persist prompt/provider secrets here."""
import hashlib


def delivery_evidence(available, delivered):
    available = available or []
    delivered = delivered or []
    mandatory = {item['id'] for item in available if item.get('policy_key') and item.get('selalu')}
    ids = {item['id'] for item in delivered}
    return {
        'version': 1,
        'available_count': len(available),
        'mandatory_available': len(mandatory),
        'mandatory_delivered': len(mandatory & ids),
        'missing_mandatory_ids': sorted(mandatory - ids),
        'items': [{
            **{key: item[key] for key in ('id', 'sumber', 'kb_scope', 'policy_key', 'scope_version', 'kb_review') if key in item},
            'content_sha256': hashlib.sha256(str(item.get('isi') or '').encode('utf-8')).hexdigest(),
        } for item in delivered],
    }
