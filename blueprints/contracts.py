from sqlalchemy.orm import joinedload
from flask import Blueprint, render_template, redirect, url_for, request, flash, abort
from flask_login import login_required, current_user
from extensions import db
from models import Contract, AuditLog
from datetime import datetime

bp = Blueprint('contracts', __name__, url_prefix='/contracts')

def _date(key):
    v = request.form.get(key)
    return datetime.strptime(v, '%Y-%m-%d').date() if v else None

@bp.route('/')
@login_required
def index():
    q = request.args.get('q', '')
    status = request.args.get('status', '')
    query = Contract.query
    if q:
        query = query.filter(Contract.name.ilike(f'%{q}%') | Contract.party_a.ilike(f'%{q}%'))
    if status:
        query = query.filter_by(status=status)
    pagination = query.order_by(Contract.created_at.desc()).paginate(
        page=request.args.get('page', 1, int), per_page=20)
    return render_template('contracts/index.html',
                           contracts=pagination.items, pagination=pagination)

@bp.route('/create', methods=['GET', 'POST'])
@login_required
def create():
    if request.method == 'POST':
        c = Contract(
            name=request.form['name'],
            party_a=request.form.get('party_a'),
            party_b=request.form.get('party_b'),
            amount=request.form.get('amount', type=float),
            sign_date=_date('sign_date'),
            expire_date=_date('expire_date'),
            status=request.form.get('status', '执行中'),
            description=request.form.get('description'),
            created_by=current_user.id)
        db.session.add(c)
        db.session.add(AuditLog(user_id=current_user.id, action='新建',
                                module='contracts', target_name=c.name))
        db.session.commit()
        flash('合同已创建', 'success')
        return redirect(url_for('contracts.index'))
    return render_template('contracts/detail.html', contract=None)

@bp.route('/<int:contract_id>')
@login_required
def detail(contract_id):
    c = db.get_or_404(Contract, contract_id)
    return render_template('contracts/detail.html', contract=c)

@bp.route('/<int:contract_id>/edit', methods=['GET', 'POST'])
@login_required
def edit(contract_id):
    if not current_user.is_admin:
        abort(403)
    c = db.get_or_404(Contract, contract_id)
    if request.method == 'POST':
        c.name        = request.form['name']
        c.party_a     = request.form.get('party_a')
        c.party_b     = request.form.get('party_b')
        c.amount      = request.form.get('amount', type=float)
        c.sign_date   = _date('sign_date')
        c.expire_date = _date('expire_date')
        c.status      = request.form.get('status', '执行中')
        c.description = request.form.get('description')
        db.session.add(AuditLog(user_id=current_user.id, action='编辑',
                                module='contracts', target_name=c.name))
        db.session.commit()
        flash('合同已更新', 'success')
        return redirect(url_for('contracts.detail', contract_id=c.id))
    return render_template('contracts/detail.html', contract=c)

@bp.route('/<int:contract_id>/delete', methods=['POST'])
@login_required
def delete(contract_id):
    if not current_user.is_admin:
        abort(403)
    c = db.get_or_404(Contract, contract_id)
    db.session.delete(c)
    db.session.commit()
    flash('已删除', 'success')
    return redirect(url_for('contracts.index'))
# 为合同管理首页提供导入统计数据
from models import ContractRecord          # 新增 import

@bp.route('/import-stats')
@login_required
def import_stats():
    """供合同首页 AJAX 刷新用，返回导入统计（可选）"""
    total   = ContractRecord.query.count()
    batches = (db.session.query(ContractRecord.import_batch,
                                db.func.count(ContractRecord.id))
               .group_by(ContractRecord.import_batch)
               .order_by(db.func.max(ContractRecord.imported_at).desc())
               .limit(5).all())
    return {'total': total, 'batches': [
        {'name': b, 'count': c} for b, c in batches]}