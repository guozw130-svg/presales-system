from datetime import datetime
from flask import Blueprint, redirect, request, url_for, flash
from flask_login import login_required, current_user
from extensions import db
from models import BidProject, BidTask, AuditLog
from utils.task_scheduler import build_default_tasks

bp = Blueprint('bidtasks', __name__, url_prefix='/bids')


@bp.route('/<int:bid_id>/tasks/generate', methods=['POST'])
@login_required
def generate_tasks(bid_id):
    bid = db.get_or_404(BidProject, bid_id)
    if BidTask.query.filter_by(bid_id=bid.id).count() > 0:
        flash('该项目已存在任务，如需重新生成请先清空或扩展覆盖逻辑。', 'warning')
        return redirect(url_for('bids.detail', bidid=bid.id))
    rows = build_default_tasks(bid)
    for row in rows:
        db.session.add(BidTask(
            bid_id=bid.id,
            title=row['title'],
            task_type=row['task_type'],
            priority=row['priority'],
            start_at=row['start_at'],
            due_at=row['due_at'],
            status='todo',
            owner_id=bid.owner_id or current_user.id,
            sort_order=row['sort_order'],
            created_by=current_user.id,
        ))
    db.session.add(AuditLog(user_id=current_user.id, action='生成投标任务', module='bids', target_name=bid.project_name))
    db.session.commit()
    flash(f'已生成 {len(rows)} 条默认任务。', 'success')
    return redirect(url_for('bids.detail', bidid=bid.id))


@bp.route('/tasks/<int:task_id>/status', methods=['POST'])
@login_required
def update_task_status(task_id):
    task = db.get_or_404(BidTask, task_id)
    status = request.form.get('status', 'todo').strip()
    if status not in ('todo', 'doing', 'done', 'cancelled'):
        flash('不支持的任务状态。', 'danger')
        return redirect(url_for('bids.detail', bidid=task.bid_id))
    task.status = status
    if status == 'done':
        task.completed_at = datetime.utcnow()
    db.session.commit()
    flash('任务状态已更新。', 'success')
    return redirect(url_for('bids.detail', bidid=task.bid_id))
