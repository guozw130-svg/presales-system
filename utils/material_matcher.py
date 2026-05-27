from models import Document, ContractRecord


def match_documents_for_requirement(requirement):
    rows = []
    docs = Document.query.filter_by(is_deleted=False).order_by(Document.created_at.desc()).limit(300).all()
    req_name = (requirement.req_name or '').lower()
    req_type = (requirement.req_type or '').lower()
    for d in docs:
        hay = f"{d.name or ''} {d.description or ''}".lower()
        score = 0.0
        if req_name and req_name in hay:
            score += 0.8
        if req_type and req_type in hay:
            score += 0.5
        if requirement.category and d.category and d.category.name == requirement.category:
            score += 0.2
        if score > 0:
            rows.append({'type': 'document', 'document': d, 'score': min(score, 1.0)})
    return sorted(rows, key=lambda x: x['score'], reverse=True)[:5]


def match_contracts_for_requirement(requirement):
    if requirement.req_type != 'performance_contract':
        return []
    rows = []
    items = ContractRecord.query.order_by(ContractRecord.imported_at.desc()).limit(200).all()
    for r in items:
        hay = f"{r.project_name or ''} {r.contract_name or ''} {r.client or ''} {r.summary or ''}".lower()
        score = 0.0
        if '项目' in hay:
            score += 0.2
        if r.amount_wan:
            score += 0.1
        if r.has_contract in ('有', 'yes', 'Y', '1'):
            score += 0.3
        if score > 0:
            rows.append({'type': 'contract_record', 'contract_record': r, 'score': min(score, 1.0)})
    return sorted(rows, key=lambda x: x['score'], reverse=True)[:5]
