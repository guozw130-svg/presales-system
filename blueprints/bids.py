from sqlalchemy.orm import joinedload
import os
import re
from datetime import datetime, date

from flask import (
    Blueprint, render_template, redirect, url_for,
    request, flash, send_from_directory, current_app, jsonify
)
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from sqlalchemy import or_

from extensions import db
from models import (
    BidProject, BidFile, AuditLog,
    Document, ContractRecord,
    BidAnalysisTask, BidRequirementItem, BidRequirementMatch
)

bp = Blueprint('bids', __name__, url_prefix='/bids')

STATUSMAP = BidProject.STATUSMAP
STATUSCOLOR = {
    0: 'secondary',
    1: 'primary',
    2: 'warning',
    3: 'success',
    4: 'danger',
    5: 'secondary'
}

RULES = [
    {
        'reqtype': 'business_license',
        'reqname': '营业执照',
        'category': '资质类',
        'patterns': [r'营业执照', r'统一社会信用代码'],
        'requiredlevel': 'required'
    },
    {
        'reqtype': 'authorization',
        'reqname': '法定代表人授权委托书',
        'category': '授权承诺类',
        'patterns': [r'授权委托书', r'法定代表人授权', r'法定代表人身份证明'],
        'requiredlevel': 'required'
    },
    {
        'reqtype': 'qualification',
        'reqname': '资质证书/许可证',
        'category': '资质类',
        'patterns': [r'资质证书', r'许可证', r'特定资格'],
        'requiredlevel': 'required'
    },
    {
        'reqtype': 'tax',
        'reqname': '纳税证明',
        'category': '财税类',
        'patterns': [r'依法缴纳税收', r'纳税证明', r'完税证明'],
        'requiredlevel': 'required'
    },
    {
        'reqtype': 'social_security',
        'reqname': '社保证明',
        'category': '财税类',
        'patterns': [r'社会保障资金', r'社保缴纳', r'社保证明'],
        'requiredlevel': 'required'
    },
    {
        'reqtype': 'finance',
        'reqname': '财务状况证明/审计报告',
        'category': '财税类',
        'patterns': [r'财务状况', r'审计报告', r'资信证明', r'财务会计制度'],
        'requiredlevel': 'required'
    },
    {
        'reqtype': 'performance',
        'reqname': '类似项目业绩合同',
        'category': '业绩类',
        'patterns': [r'类似项目业绩', r'业绩证明', r'合同复印件', r'相关业绩'],
        'requiredlevel': 'required'
    },
    {
        'reqtype': 'illegal_statement',
        'reqname': '无重大违法记录声明',
        'category': '授权承诺类',
        'patterns': [r'无重大违法记录', r'重大违法记录声明'],
        'requiredlevel': 'required'
    },
    {
        'reqtype': 'bid_letter',
        'reqname': '投标函/报价函',
        'category': '投标格式类',
        'patterns': [r'投标函', r'报价函'],
        'requiredlevel': 'required'
    },
    {
        'reqtype': 'sme_statement',
        'reqname': '中小企业声明函',
        'category': '声明函类',
        'patterns': [r'中小企业声明函'],
        'requiredlevel': 'conditional'
    },
]


def save_bid_file(f, bidid: int):
    if not f or not f.filename:
        return None

    folder = os.path.join(current_app.config['UPLOAD_FOLDER'], 'bids', str(bidid))
    os.makedirs(folder, exist_ok=True)

    safe = secure_filename(f.filename)
    base, ext = os.path.splitext(safe)
    path = os.path.join(folder, safe)
    counter = 1

    while os.path.exists(path):
        safe = f'{base}_{counter}{ext}'
        path = os.path.join(folder, safe)
        counter += 1

    f.save(path)
    return BidFile(bid_id=bidid, filename=f.filename, stored_name=safe)


def _get_bid_file_path(bidid, bid_file):
    folder = os.path.join(current_app.config['UPLOAD_FOLDER'], 'bids', str(bidid))
    stored = getattr(bid_file, 'stored_name', None) or bid_file.filename
    return os.path.join(folder, stored)


def extract_text_from_file(filepath):
    ext = os.path.splitext(filepath)[1].lower()

    if ext == '.pdf':
        try:
            import pdfplumber
            texts = []
            with pdfplumber.open(filepath) as pdf:
                for page in pdf.pages:
                    texts.append(page.extract_text() or '')
            return '\n'.join(texts)
        except Exception:
            return ''

    if ext == '.docx':
        try:
            from docx import Document as DocxDocument
            doc = DocxDocument(filepath)
            return '\n'.join(p.text for p in doc.paragraphs)
        except Exception:
            return ''

    if ext in ('.txt', '.md'):
        try:
            with open(filepath, 'r', encoding='utf-8', errors='ignore') as fp:
                return fp.read()
        except Exception:
            return ''

    return ''


def split_sentences(text):
    raw = re.split(r'[\n\r。！！？；;]+', text)
    return [x.strip() for x in raw if x and x.strip()]


def extract_time_scope(sentence):
    patterns = [r'近\d+年', r'近\d+个月', r'近半年', r'近三年', r'近一年', r'有效期内']
    for p in patterns:
        m = re.search(p, sentence)
        if m:
            return m.group(0)
    return ''


def extract_format_rule(sentence):
    hits = []
    for kw in ['加盖公章', '盖章', '复印件', '扫描件', '原件备查', '原件', '电子件']:
        if kw in sentence:
            hits.append(kw)
    return '、'.join(hits)


def parse_requirements(text):
    items = []
    seen = set()
    sentences = split_sentences(text)

    for idx, sentence in enumerate(sentences, start=1):
        for rule in RULES:
            if any(re.search(pattern, sentence, re.I) for pattern in rule['patterns']):
                if rule['reqtype'] in seen:
                    continue
                seen.add(rule['reqtype'])

                items.append({
                    'reqtype': rule['reqtype'],
                    'reqname': rule['reqname'],
                    'category': rule['category'],
                    'sourcequote': sentence[:500],
                    'requiredlevel': rule['requiredlevel'],
                    'timescope': extract_time_scope(sentence),
                    'formatrule': extract_format_rule(sentence),
                    'sortorder': idx
                })
                break

    return items


def _safe_text(v):
    return str(v).strip() if v is not None else ''


def match_requirement(requirement):
    results = []

    keyword_map = {
        'business_license': ['营业执照'],
        'authorization': ['授权委托书', '法定代表人'],
        'qualification': ['资质', '许可证'],
        'tax': ['纳税', '完税', '税收'],
        'social_security': ['社保', '社会保障'],
        'finance': ['审计', '财务', '资信'],
        'performance': ['合同', '业绩', '项目'],
        'illegal_statement': ['违法记录', '声明'],
        'bid_letter': ['投标函', '报价函'],
        'sme_statement': ['中小企业声明函']
    }

    keywords = keyword_map.get(requirement.req_type, [requirement.req_name])

    try:
        docs = Document.query.filter_by(is_deleted=False).order_by(Document.created_at.desc()).limit(200).all()
    except Exception:
        docs = []

    for doc in docs:
        hay = ' '.join(filter(None, [
            _safe_text(getattr(doc, 'name', '')),
            _safe_text(getattr(getattr(doc, 'category', None), 'name', '')),
            _safe_text(getattr(doc, 'description', '')),
        ]))
        score = sum(1 for kw in keywords if kw in hay)
        if score > 0:
            note = ''
            expiredate = getattr(doc, 'expire_date', None)
            if expiredate and expiredate < date.today():
                note = '文档已过期'

            results.append({
                'matchtype': 'document',
                'documentid': doc.id,
                'contractrecordid': None,
                'confidence': min(0.6 + score * 0.1, 0.95),
                'note': note
            })

    if requirement.req_type == 'performance':
        try:
            records = ContractRecord.query.order_by(ContractRecord.imported_at.desc()).limit(200).all()
        except Exception:
            records = []

        for rec in records:
            hay = ' '.join(filter(None, [
                _safe_text(getattr(rec, 'project_name', '')),
                _safe_text(getattr(rec, 'contract_name', '')),
                _safe_text(getattr(rec, 'client', '')),
                _safe_text(getattr(rec, 'summary', '')),
                _safe_text(getattr(rec, 'notes', '')),
            ]))
            score = sum(1 for kw in ['项目', '合同', '业绩'] if kw in hay)
            if score > 0:
                results.append({
                    'matchtype': 'contract_record',
                    'documentid': None,
                    'contractrecordid': rec.id,
                    'confidence': min(0.55 + score * 0.1, 0.9),
                    'note': '合同台账候选项'
                })

    results.sort(key=lambda x: x['confidence'], reverse=True)
    return results[:5]


@bp.route('/')
@login_required
def index():
    status = request.args.get('status', '').strip()
    q = request.args.get('q', '').strip()
    page = request.args.get('page', 1, type=int)

    query = BidProject.query

    if status != '':
        query = query.filter_by(status=int(status))

    if q:
        like = f'%{q}%'
        query = query.filter(or_(
            BidProject.project_name.ilike(like),
            BidProject.purchaser.ilike(like)
        ))

    pagination = query.options(joinedload(BidProject.owner)).order_by(
        BidProject.bid_deadline.asc().nullsfirst(),
        BidProject.created_at.desc()
    ).paginate(page=page, per_page=20)

    statuscounts = {k: BidProject.query.filter_by(status=k).count() for k in STATUSMAP}
    today = date.today()

    return render_template(
        'bids/index.html',
        pagination=pagination,
        statusmap=STATUSMAP,
        statuscolor=STATUSCOLOR,
        statuscounts=statuscounts,
        selectedstatus=status,
        q=q,
        today=today
    )


@bp.route('/calendar')
@login_required
def calendar():
    return render_template('bids/calendar.html')


@bp.route('/calendar-data')
@login_required
def calendar_data():
    events = []
    bs_to_hex = {
        'secondary': '#6c757d',
        'primary': '#0d6efd',
        'warning': '#e67e22',
        'success': '#198754',
        'danger': '#dc3545',
    }

    for bid in BidProject.query.all():
        color = bs_to_hex.get(STATUSCOLOR.get(bid.status, 'secondary'), '#6c757d')

        if bid.bid_deadline:
            events.append({
                'id': f'deadline-{bid.id}',
                'title': f'截标：{bid.project_name}',
                'start': bid.bid_deadline.strftime('%Y-%m-%dT%H:%M:%S'),
                'color': '#e67e22',
                'extendedProps': {
                    'bid_id': bid.id,
                    'type': '截标时间',
                    'status': bid.status_label,
                    'purchaser': bid.purchaser or ''
                }
            })

        if bid.open_date:
            events.append({
                'id': f'open-{bid.id}',
                'title': f'开标：{bid.project_name}',
                'start': bid.open_date.strftime('%Y-%m-%d'),
                'color': color,
                'extendedProps': {
                    'bid_id': bid.id,
                    'type': '开标时间',
                    'status': bid.status_label,
                    'purchaser': bid.purchaser or ''
                }
            })

    return jsonify(events)


@bp.route('/create', methods=['GET', 'POST'])
@login_required
def create():
    if request.method == 'POST':
        bid = BidProject(
            project_name=request.form.get('project_name', request.form.get('projectname', '')).strip(),
            purchaser=request.form.get('purchaser', '').strip() or None,
            budget=request.form.get('budget', type=float),
            status=request.form.get('status', 0, type=int),
            notes=request.form.get('notes', '').strip() or None,
            owner_id=current_user.id
        )

        dl = request.form.get('bid_deadline', request.form.get('biddeadline', '')).strip()
        if dl:
            try:
                bid.bid_deadline = datetime.fromisoformat(dl)
            except ValueError:
                pass

        od = request.form.get('open_date', request.form.get('opendate', '')).strip()
        if od:
            try:
                bid.open_date = date.fromisoformat(od)
            except ValueError:
                pass

        if not bid.project_name:
            flash('项目名称不能为空', 'danger')
            return redirect(request.url)

        db.session.add(bid)
        db.session.flush()

        for f in request.files.getlist('files'):
            bf = save_bid_file(f, bid.id)
            if bf:
                db.session.add(bf)

        db.session.add(AuditLog(
            user_id=current_user.id,
            action='新建投标项目',
            module='bids',
            target_name=bid.project_name
        ))
        db.session.commit()

        flash(f'已创建投标项目：{bid.project_name}', 'success')
        return redirect(url_for('bids.detail', bidid=bid.id))

    return render_template('bids/create.html', statusmap=STATUSMAP, status_map=STATUSMAP)


@bp.route('/<int:bidid>')
@login_required
def detail(bidid):
    bid = db.get_or_404(BidProject, bidid)
    today = date.today()

    latest_task = BidAnalysisTask.query.filter_by(bid_id=bid.id).order_by(BidAnalysisTask.created_at.desc()).first()
    requirements = BidRequirementItem.query.filter_by(bid_id=bid.id).order_by(
        BidRequirementItem.sort_order.asc(),
        BidRequirementItem.id.asc()
    ).all()

    return render_template(
        'bids/detail.html',
        bid=bid,
        today=today,
        statusmap=STATUSMAP,
        statuscolor=STATUSCOLOR,
        latest_task=latest_task,
        requirements=requirements
    )


@bp.route('/<int:bidid>/edit', methods=['POST'])
@login_required
def edit(bidid):
    bid = db.get_or_404(BidProject, bidid)

    bid.project_name = request.form.get('projectname', bid.project_name).strip()
    bid.purchaser = request.form.get('purchaser', '').strip() or None
    bid.budget = request.form.get('budget', type=float)
    bid.status = request.form.get('status', bid.status, type=int)
    bid.notes = request.form.get('notes', '').strip() or None

    dl = request.form.get('bid_deadline', request.form.get('biddeadline', '')).strip()
    if dl:
        try:
            bid.bid_deadline = datetime.fromisoformat(dl)
        except ValueError:
            pass
    else:
        bid.bid_deadline = None

    od = request.form.get('open_date', request.form.get('opendate', '')).strip()
    if od:
        try:
            bid.open_date = date.fromisoformat(od)
        except ValueError:
            pass
    else:
        bid.open_date = None

    db.session.add(AuditLog(
        user_id=current_user.id,
        action='编辑投标项目',
        module='bids',
        target_name=bid.project_name
    ))
    db.session.commit()

    flash('投标项目已更新', 'success')
    return redirect(url_for('bids.detail', bidid=bidid))


@bp.route('/<int:bidid>/upload', methods=['POST'])
@login_required
def upload_file(bidid):
    bid = db.get_or_404(BidProject, bidid)
    count = 0

    for f in request.files.getlist('files'):
        bf = save_bid_file(f, bid.id)
        if bf:
            db.session.add(bf)
            count += 1

    if count:
        db.session.add(AuditLog(
            user_id=current_user.id,
            action=f'上传投标附件 {count} 个',
            module='bids',
            target_name=bid.project_name
        ))
        db.session.commit()
        flash(f'已上传 {count} 个附件', 'success')
    else:
        flash('未选择文件', 'warning')

    return redirect(url_for('bids.detail', bidid=bidid))



import threading
from flask import current_app

def _run_analysis_task(app, task_id, bid_id, filepath):
    with app.app_context():
        try:
            task = BidAnalysisTask.query.get(task_id)
            if not task:
                return

            text = extract_text_from_file(filepath)
            task.source_text = text or ''
            db.session.commit()

            old_req_ids = [
                x.id for x in BidRequirementItem.query.filter_by(bid_id=bid_id).all()
            ]
            if old_req_ids:
                BidRequirementMatch.query.filter(
                    BidRequirementMatch.requirement_id.in_(old_req_ids)
                ).delete(synchronize_session=False)

            BidRequirementItem.query.filter_by(bid_id=bid_id).delete(synchronize_session=False)
            db.session.commit()

            parsed = parse_requirements(text)
            created = []

            for item in parsed:
                req = BidRequirementItem(
                    bid_id=bid_id,
                    analysis_task_id=task.id,
                    req_type=item['req_type'],
                    req_name=item.get('req_name', item.get('req_type', '')),
                    category=item.get('category', ''),
                    source_quote=item.get('source_quote', ''),
                    required_level=item.get('required_level', 'required'),
                    time_scope=item.get('time_scope', ''),
                    format_rule=item.get('format_rule', ''),
                    status='pending',
                    sort_order=item.get('sort_order', 0),
                )
                db.session.add(req)
                created.append(req)

            db.session.commit()

            # Run material matcher
            for req in created:
                match_requirement(req)

            task.status = 'matched'
            task.result_summary = f'成功提取并处理了 {len(created)} 条商务要求'
            task.finished_at = datetime.utcnow()
            db.session.commit()

        except Exception as e:
            db.session.rollback()
            task = BidAnalysisTask.query.get(task_id)
            if task:
                task.status = 'failed'
                task.result_summary = f'解析失败: {str(e)}'
                task.finished_at = datetime.utcnow()
                db.session.commit()

@bp.route('/<int:bidid>/analyze', methods=['POST'])
@login_required
def analyze(bidid):
    bid = db.get_or_404(BidProject, bidid)
    bidfileid = request.form.get('bidfileid', type=int)

    bid_file = None
    if bidfileid:
        bid_file = BidFile.query.filter_by(id=bidfileid, bid_id=bid.id).first()

    if not bid_file:
        flash('请选择要解析的招标文件', 'warning')
        return redirect(url_for('bids.detail', bidid=bidid))

    filepath = _get_bid_file_path(bid.id, bid_file)
    if not os.path.exists(filepath):
        flash('所选文件不存在，无法解析', 'danger')
        return redirect(url_for('bids.detail', bidid=bidid))

    # Create task
    task = BidAnalysisTask(
        bid_id=bid.id,
        bid_file_id=bid_file.id,
        filename=bid_file.filename,
        status='running',
        created_by=current_user.id
    )
    db.session.add(task)
    db.session.commit()

    # Spawn background thread
    app = current_app._get_current_object()
    thread = threading.Thread(target=_run_analysis_task, args=(app, task.id, bid.id, filepath))
    thread.daemon = True
    thread.start()

    flash('招标文件解析任务已在后台启动，请稍候刷新查看结果。', 'success')
    return redirect(url_for('bids.detail', bidid=bidid))

@bp.route('/<int:bidid>/analyze/<int:taskid>/status', methods=['GET'])
@login_required
def analyze_status(bidid, taskid):
    task = BidAnalysisTask.query.filter_by(id=taskid, bid_id=bidid).first_or_404()
    return {'status': task.status, 'summary': task.result_summary}
@bp.route('/<int:bidid>/requirements/<int:reqid>/status', methods=['POST'])
@login_required
def update_requirement_status(bidid, reqid):
    bid = db.get_or_404(BidProject, bidid)
    req = BidRequirementItem.query.filter_by(id=reqid, bid_id=bid.id).first_or_404()
    new_status = request.form.get('status', '').strip()

    if new_status not in ('pending', 'matched', 'missing', 'confirmed', 'ignored'):
        flash('状态值不合法', 'warning')
        return redirect(url_for('bids.detail', bidid=bidid))

    req.status = new_status
    db.session.add(AuditLog(
        user_id=current_user.id,
        action='更新商务资料清单状态',
        module='bids',
        target_name=req.req_name
    ))
    db.session.commit()

    flash('清单状态已更新', 'success')
    return redirect(url_for('bids.detail', bidid=bidid))


@bp.route('/<int:bidid>/files/<int:fileid>/download')
@login_required
def download_file(bidid, fileid):
    bf = BidFile.query.filter_by(id=fileid, bid_id=bidid).first_or_404()
    folder = os.path.join(current_app.config['UPLOAD_FOLDER'], 'bids', str(bidid))
    stored = getattr(bf, 'stored_name', None) or bf.filename
    return send_from_directory(folder, stored, as_attachment=True, download_name=bf.filename)


@bp.route('/<int:bidid>/files/<int:fileid>/delete', methods=['POST'])
@login_required
def delete_file(bidid, fileid):
    bf = BidFile.query.filter_by(id=fileid, bid_id=bidid).first_or_404()
    folder = os.path.join(current_app.config['UPLOAD_FOLDER'], 'bids', str(bidid))
    stored = getattr(bf, 'stored_name', None) or bf.filename
    path = os.path.join(folder, stored)

    if os.path.exists(path):
        os.remove(path)

    db.session.delete(bf)
    db.session.add(AuditLog(
        user_id=current_user.id,
        action='删除投标附件',
        module='bids',
        target_name=bf.filename
    ))
    db.session.commit()

    flash(f'已删除附件：{bf.filename}', 'success')
    return redirect(url_for('bids.detail', bidid=bidid))


@bp.route('/<int:bidid>/delete', methods=['POST'])
@login_required
def delete(bidid):
    bid = db.get_or_404(BidProject, bidid)

    db.session.add(AuditLog(
        user_id=current_user.id,
        action='删除投标项目',
        module='bids',
        target_name=bid.project_name
    ))
    db.session.delete(bid)
    db.session.commit()

    flash('投标项目已删除', 'success')
    return redirect(url_for('bids.index'))
