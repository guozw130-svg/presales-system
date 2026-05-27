import os
from datetime import datetime
from flask import Blueprint, current_app, redirect, request, url_for, flash
from flask_login import login_required, current_user
from extensions import db
from models import BidProject, BidFile, AuditLog, BidAnalysisTask, BidRequirementItem, BidRequirementMatch
from utils.tender_parser import extract_text, parse_requirements
from utils.material_matcher import match_documents_for_requirement, match_contracts_for_requirement

bp = Blueprint('bidanalysis', __name__, url_prefix='/bids')


def _resolve_bid_file_path(bf):
    stored = getattr(bf, 'stored_name', None) or bf.filename
    return os.path.join(current_app.config['UPLOAD_FOLDER'], 'bids', str(bf.bid_id), stored)


@bp.route('/<int:bid_id>/analysis/run', methods=['POST'])
@login_required
def run_analysis(bid_id):
    bid = db.get_or_404(BidProject, bid_id)
    bid_file_id = request.form.get('bid_file_id', type=int)
    bid_file = db.get_or_404(BidFile, bid_file_id)
    text = extract_text(_resolve_bid_file_path(bid_file))
    if not (text or '').strip():
        flash('未能从文件中提取有效文本，请确认上传的是可解析的 PDF 或 DOCX。', 'warning')
        return redirect(url_for('bids.detail', bidid=bid.id))

    task = BidAnalysisTask(
        bid_id=bid.id,
        bid_file_id=bid_file.id,
        filename=bid_file.filename,
        status='running',
        source_text=text[:200000],
        created_by=current_user.id,
        created_at=datetime.utcnow(),
    )
    db.session.add(task)
    db.session.flush()

    old_ids = [x.id for x in BidRequirementItem.query.filter_by(bid_id=bid.id).all()]
    if old_ids:
        BidRequirementMatch.query.filter(BidRequirementMatch.requirement_id.in_(old_ids)).delete(synchronize_session=False)
        BidRequirementItem.query.filter(BidRequirementItem.id.in_(old_ids)).delete(synchronize_session=False)

    reqs = parse_requirements(text)
    created = 0
    for item in reqs:
        req = BidRequirementItem(
            bid_id=bid.id,
            analysis_task_id=task.id,
            req_type=item['req_type'],
            req_name=item['req_name'],
            category=item['category'],
            source_quote=item['source_quote'],
            required_level=item['required_level'],
            time_scope=item['time_scope'],
            format_rule=item['format_rule'],
            status='pending',
            sort_order=item['sort_order'],
        )
        db.session.add(req)
        db.session.flush()

        top_score = 0.0
        doc_matches = match_documents_for_requirement(req)
        for i, m in enumerate(doc_matches):
            top_score = max(top_score, m['score'])
            db.session.add(BidRequirementMatch(
                requirement_id=req.id,
                match_type='document',
                document_id=m['document'].id,
                confidence=m['score'],
                is_selected=(i == 0),
                note='自动匹配',
            ))

        contract_matches = match_contracts_for_requirement(req)
        for i, m in enumerate(contract_matches):
            top_score = max(top_score, m['score'])
            db.session.add(BidRequirementMatch(
                requirement_id=req.id,
                match_type='contract_record',
                contract_record_id=m['contract_record'].id,
                confidence=m['score'],
                is_selected=(i == 0),
                note='自动匹配',
            ))

        req.status = 'matched' if top_score >= 0.6 else 'pending'
        created += 1

    task.status = 'done'
    task.finished_at = datetime.utcnow()
    task.result_summary = f'共识别 {created} 条商务资料需求。'
    db.session.add(AuditLog(user_id=current_user.id, action='分析招标文件', module='bids', target_name=bid.project_name))
    db.session.commit()
    flash(f'已完成解析，共生成 {created} 条清单。', 'success')
    return redirect(url_for('bids.detail', bidid=bid.id))


@bp.route('/<int:bid_id>/analysis/rematch', methods=['POST'])
@login_required
def rematch(bid_id):
    bid = db.get_or_404(BidProject, bid_id)
    requirements = BidRequirementItem.query.filter_by(bid_id=bid.id).all()
    count = 0
    for req in requirements:
        BidRequirementMatch.query.filter_by(requirement_id=req.id).delete()
        top_score = 0.0
        doc_matches = match_documents_for_requirement(req)
        for i, m in enumerate(doc_matches):
            top_score = max(top_score, m['score'])
            db.session.add(BidRequirementMatch(
                requirement_id=req.id,
                match_type='document',
                document_id=m['document'].id,
                confidence=m['score'],
                is_selected=(i == 0),
                note='重新匹配',
            ))
        contract_matches = match_contracts_for_requirement(req)
        for i, m in enumerate(contract_matches):
            top_score = max(top_score, m['score'])
            db.session.add(BidRequirementMatch(
                requirement_id=req.id,
                match_type='contract_record',
                contract_record_id=m['contract_record'].id,
                confidence=m['score'],
                is_selected=(i == 0),
                note='重新匹配',
            ))
        req.status = 'matched' if top_score >= 0.6 else 'pending'
        count += 1
    db.session.commit()
    flash(f'已重新匹配 {count} 条清单。', 'success')
    return redirect(url_for('bids.detail', bidid=bid.id))
