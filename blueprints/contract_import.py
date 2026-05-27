import os, uuid
from datetime import datetime
from flask import (Blueprint, render_template, redirect, url_for,
                   request, flash, current_app)
from flask_login import login_required, current_user
from extensions import db
from models import ContractRecord, AuditLog

bp = Blueprint('contract_import', __name__, url_prefix='/contracts/import')

# Excel 模板表头 → 模型字段映射
COL_MAP = {
    '序号':      'seq_no',
    '项目名称':  'project_name',
    '项目客户':  'client',
    '合同名称':  'contract_name',
    '签订时间':  'sign_date',
    '金额区间':  'amount_range',
    '金额（万元）': 'amount_wan',
    '联系方式':  'contact',
    '有无合同':  'has_contract',
    '收款凭证':  'payment_receipt',
    '验收报告':  'acceptance',
    '中标通知':  'bid_notice',
    '发票':      'invoice',
    '内容概述':  'summary',
    '备注':      'notes',
}


def _parse_excel(filepath):
    """解析 Excel，返回 (records, errors)"""
    try:
        import openpyxl
        wb = openpyxl.load_workbook(filepath, data_only=True)
        ws = wb.active
    except Exception as e:
        return [], [f'文件读取失败：{e}']

    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return [], ['文件为空']

    # 找表头行（第一行含"项目名称"或"合同名称"的行）
    header_row_idx = None
    for i, row in enumerate(rows):
        row_vals = [str(c).strip() if c else '' for c in row]
        if '项目名称' in row_vals or '合同名称' in row_vals:
            header_row_idx = i
            break

    if header_row_idx is None:
        return [], ['未找到表头行，请确认文件格式与模板一致（需包含"项目名称"或"合同名称"列）']

    headers = [str(c).strip() if c else '' for c in rows[header_row_idx]]
    records, errors = [], []

    for row_idx, row in enumerate(rows[header_row_idx + 1:], start=header_row_idx + 2):
        if all(c is None or str(c).strip() == '' for c in row):
            continue  # 跳过空行
        obj = {}
        for col_idx, header in enumerate(headers):
            field = COL_MAP.get(header)
            if not field:
                continue
            val = row[col_idx] if col_idx < len(row) else None
            if field == 'amount_wan':
                try:
                    obj[field] = float(val) if val not in (None, '') else None
                except (ValueError, TypeError):
                    obj[field] = None
            else:
                obj[field] = str(val).strip() if val not in (None, '') else ''
        records.append(obj)

    return records, errors


# ── 上传 & 导入 ──
@bp.route('/', methods=['GET', 'POST'])
@login_required
def upload():
    if request.method == 'POST':
        f = request.files.get('file')
        if not f or not f.filename:
            flash('请选择文件', 'danger')
            return redirect(url_for('contract_import.upload'))

        ext = f.filename.rsplit('.', 1)[-1].lower()
        if ext not in ('xlsx', 'xls'):
            flash('只支持 .xlsx / .xls 格式', 'danger')
            return redirect(url_for('contract_import.upload'))

        # 保存临时文件
        saved_name = f'{uuid.uuid4().hex}.{ext}'
        save_path  = os.path.join(current_app.config['UPLOAD_FOLDER'], saved_name)
        f.save(save_path)

        records, errors = _parse_excel(save_path)

        if errors:
            flash('；'.join(errors), 'danger')
            return redirect(url_for('contract_import.upload'))

        if not records:
            flash('文件中无有效数据行', 'warning')
            return redirect(url_for('contract_import.upload'))

        batch = f.filename
        count = 0
        for r in records:
            r['import_batch'] = batch
            r['imported_by']  = current_user.id
            db.session.add(ContractRecord(**r))
            count += 1

        db.session.add(AuditLog(
            user_id=current_user.id,
            action=f'导入合同列表 {count} 条',
            module='contracts',
            target_name=batch))
        db.session.commit()

        flash(f'成功导入 {count} 条合同记录', 'success')
        return redirect(url_for('contract_import.search'))

    # 统计
    total   = ContractRecord.query.count()
    batches = (db.session.query(ContractRecord.import_batch,
                                db.func.count(ContractRecord.id))
               .group_by(ContractRecord.import_batch)
               .order_by(db.func.max(ContractRecord.imported_at).desc())
               .limit(10).all())
    return render_template('contracts/import_upload.html',
                           total=total, batches=batches)


# ── 检索 ──
@bp.route('/search')
@login_required
def search():
    q            = request.args.get('q', '').strip()
    client       = request.args.get('client', '').strip()
    has_contract = request.args.get('has_contract', '').strip()
    amount_min   = request.args.get('amount_min', type=float)
    amount_max   = request.args.get('amount_max', type=float)
    sign_from    = request.args.get('sign_from', '').strip()
    sign_to      = request.args.get('sign_to', '').strip()
    batch        = request.args.get('batch', '').strip()

    query = ContractRecord.query

    if q:
        like = f'%{q}%'
        query = query.filter(
            db.or_(
                ContractRecord.project_name.ilike(like),
                ContractRecord.contract_name.ilike(like),
                ContractRecord.client.ilike(like),
                ContractRecord.summary.ilike(like),
                ContractRecord.notes.ilike(like),
            )
        )
    if client:
        query = query.filter(ContractRecord.client.ilike(f'%{client}%'))
    if has_contract:
        query = query.filter(ContractRecord.has_contract.ilike(f'%{has_contract}%'))
    if amount_min is not None:
        query = query.filter(ContractRecord.amount_wan >= amount_min)
    if amount_max is not None:
        query = query.filter(ContractRecord.amount_wan <= amount_max)
    if sign_from:
        query = query.filter(ContractRecord.sign_date >= sign_from)
    if sign_to:
        query = query.filter(ContractRecord.sign_date <= sign_to)
    if batch:
        query = query.filter(ContractRecord.import_batch == batch)

    pagination = query.order_by(
        ContractRecord.sign_date.desc(),
        ContractRecord.id.desc()
    ).paginate(page=request.args.get('page', 1, int), per_page=20)

    batches = (db.session.query(ContractRecord.import_batch)
               .distinct()
               .order_by(ContractRecord.import_batch)
               .all())

    return render_template('contracts/import_search.html',
                           records=pagination.items,
                           pagination=pagination,
                           batches=[b[0] for b in batches],
                           total=ContractRecord.query.count())


# ── 删除单条 ──
@bp.route('/<int:rid>/delete', methods=['POST'])
@login_required
def delete(rid):
    r = db.get_or_404(ContractRecord, rid)
    db.session.delete(r)
    db.session.commit()
    flash('已删除', 'success')
    return redirect(request.referrer or url_for('contract_import.search'))


# ── 删除整批 ──
@bp.route('/batch-delete', methods=['POST'])
@login_required
def batch_delete():
    batch = request.form.get('batch', '')
    if not batch:
        flash('未指定批次', 'danger')
        return redirect(url_for('contract_import.upload'))
    count = ContractRecord.query.filter_by(import_batch=batch).count()
    ContractRecord.query.filter_by(import_batch=batch).delete()
    db.session.commit()
    flash(f'已删除批次「{batch}」共 {count} 条记录', 'success')
    return redirect(url_for('contract_import.upload'))
