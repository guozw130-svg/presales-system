from flask import Blueprint, render_template, request
from flask_login import login_required
from sqlalchemy import or_
from models import Document, Contract, BidProject, WeeklyReport, User, Category

bp = Blueprint('search', __name__, url_prefix='/search')

PAGE_SIZE = 20
MODULES = {
    'all': '全部',
    'documents': '文档资料',
    'contracts': '合同',
    'bids': '投标项目',
    'weekly_reports': '周报',
}
SORTS = {
    'relevance': '相关度',
    'newest': '最新优先',
    'oldest': '最早优先',
}


def _hl(text, q, limit=120):
    text = (text or '').strip()
    if not text:
        return ''
    ql = q.lower().strip()
    if not ql:
        return text[:limit]
    tl = text.lower()
    idx = tl.find(ql)
    if idx < 0:
        return text[:limit]
    start = max(0, idx - 20)
    end = min(len(text), idx + len(q) + 60)
    snippet = text[start:end]
    if start > 0:
        snippet = '...' + snippet
    if end < len(text):
        snippet = snippet + '...'
    return snippet


def _score(texts, q):
    q = (q or '').strip().lower()
    if not q:
        return 0
    score = 0
    for i, txt in enumerate(texts):
        t = (txt or '').lower()
        if not t:
            continue
        if q == t:
            score += 100 - i * 5
        if q in t:
            score += 20 - i * 2
            score += t.count(q) * 3
    return score


@bp.route('/')
@login_required
def index():
    q = request.args.get('q', '').strip()
    module = request.args.get('module', 'all').strip()
    sort = request.args.get('sort', 'relevance').strip()
    page = request.args.get('page', 1, type=int)
    if module not in MODULES:
        module = 'all'
    if sort not in SORTS:
        sort = 'relevance'

    results = []
    counts = {'documents': 0, 'contracts': 0, 'bids': 0, 'weekly_reports': 0}

    if q:
        like = f'%{q}%'

        docs = (Document.query.outerjoin(Category, Document.category_id == Category.id)
                .filter(Document.is_deleted == False)
                .filter(or_(Document.name.ilike(like), Document.description.ilike(like), Category.name.ilike(like)))
                .all())
        for d in docs:
            counts['documents'] += 1
            results.append({
                'module': 'documents',
                'title': d.name,
                'url': f'/documents/{d.id}',
                'meta': d.category.name if d.category else '未分类',
                'snippet': _hl((d.description or d.name), q),
                'created_at': d.created_at,
                'score': _score([d.name, d.description, d.category.name if d.category else ''], q),
            })

        contracts = Contract.query.filter(or_(
            Contract.name.ilike(like),
            Contract.party_a.ilike(like),
            Contract.party_b.ilike(like),
            Contract.description.ilike(like)
        )).all()
        for c in contracts:
            counts['contracts'] += 1
            results.append({
                'module': 'contracts',
                'title': c.name,
                'url': f'/contracts/{c.id}',
                'meta': ' / '.join([x for x in [c.party_a, c.party_b] if x]) or '合同',
                'snippet': _hl(c.description or c.name, q),
                'created_at': c.created_at,
                'score': _score([c.name, c.party_a, c.party_b, c.description], q),
            })

        bids = BidProject.query.filter(or_(
            BidProject.project_name.ilike(like),
            BidProject.purchaser.ilike(like),
            BidProject.notes.ilike(like)
        )).all()
        for b in bids:
            counts['bids'] += 1
            results.append({
                'module': 'bids',
                'title': b.project_name,
                'url': f'/bids/{b.id}',
                'meta': f'{b.purchaser or "未填写采购人"} · {b.status_label}',
                'snippet': _hl(b.notes or b.project_name, q),
                'created_at': b.created_at,
                'score': _score([b.project_name, b.purchaser, b.notes], q),
            })

        weekly_reports = (WeeklyReport.query.join(User)
                          .filter(or_(
                              WeeklyReport.summary.ilike(like),
                              WeeklyReport.next_plan.ilike(like),
                              User.display_name.ilike(like),
                              User.username.ilike(like)
                          )).all())
        for r in weekly_reports:
            counts['weekly_reports'] += 1
            title = f'{r.user.display_name or r.user.username} · {r.week_label}'
            results.append({
                'module': 'weekly_reports',
                'title': title,
                'url': f'/weekly-reports/{r.id}',
                'meta': r.status,
                'snippet': _hl(r.summary or r.next_plan or title, q),
                'created_at': r.updated_at or r.created_at,
                'score': _score([r.summary, r.next_plan, r.user.display_name, r.user.username, r.week_label], q),
            })

    if module != 'all':
        results = [r for r in results if r['module'] == module]

    if sort == 'newest':
        results.sort(key=lambda x: x['created_at'] or 0, reverse=True)
    elif sort == 'oldest':
        results.sort(key=lambda x: x['created_at'] or 0)
    else:
        results.sort(key=lambda x: ((x['score']), (x['created_at'].timestamp() if x['created_at'] else 0)), reverse=True)

    total = len(results)
    start = max((page - 1) * PAGE_SIZE, 0)
    end = start + PAGE_SIZE
    page_items = results[start:end]
    total_pages = max((total + PAGE_SIZE - 1) // PAGE_SIZE, 1)

    return render_template(
        'search.html',
        q=q,
        results=page_items,
        counts=counts,
        total=total,
        module=module,
        sort=sort,
        modules=MODULES,
        sorts=SORTS,
        page=page,
        total_pages=total_pages,
    )
