from sqlalchemy.orm import joinedload
from datetime import date
from flask import (Blueprint, render_template, redirect, url_for,
                   request, flash, abort)
from flask_login import login_required, current_user
from extensions import db
from models import WeeklyReport, User, AuditLog

bp = Blueprint('weekly_reports', __name__, url_prefix='/weekly-reports')


def _current_iso():
    today = date.today()
    iso = today.isocalendar()
    return iso[0], iso[1]


# ── 我的周报列表 ──
@bp.route('/')
@login_required
def index():
    year = request.args.get('year', type=int) or date.today().year
    reports = (WeeklyReport.query
               .filter_by(user_id=current_user.id, year=year)
               .order_by(WeeklyReport.week_num.desc()).all())
    cur_year, cur_week = _current_iso()
    return render_template('weekly_reports/index.html',
                           reports=reports, year=year,
                           cur_year=cur_year, cur_week=cur_week)


# ── 新建 / 编辑 ──
@bp.route('/edit', methods=['GET', 'POST'])
@bp.route('/edit/<int:report_id>', methods=['GET', 'POST'])
@login_required
def edit(report_id=None):
    cur_year, cur_week = _current_iso()
    if report_id:
        report = db.get_or_404(WeeklyReport, report_id)
        if report.user_id != current_user.id and not current_user.is_admin:
            abort(403)
    else:
        year = request.args.get('year', type=int) or cur_year
        week = request.args.get('week', type=int) or cur_week
        report = (WeeklyReport.query
                  .filter_by(user_id=current_user.id, year=year, week_num=week)
                  .first())
        if not report:
            report = WeeklyReport(user_id=current_user.id,
                                  year=year, week_num=week)

    if request.method == 'POST':
        action      = request.form.get('action', 'save')
        task_names  = request.form.getlist('task_name[]')
        completions = request.form.getlist('completion[]')
        task_notes  = request.form.getlist('task_notes[]')
        tasks = []
        for i, name in enumerate(task_names):
            name = name.strip()
            if not name:
                continue
            comp_val = completions[i] if i < len(completions) else '0'
            tasks.append({
                'task':       name,
                'completion': int(comp_val) if comp_val.isdigit() else 0,
                'notes':      task_notes[i].strip() if i < len(task_notes) else '',
            })
        report.tasks     = tasks
        report.summary   = request.form.get('summary', '').strip()
        report.next_plan = request.form.get('next_plan', '').strip()
        report.status    = 'submitted' if action == 'submit' else 'draft'

        if not report.id:
            report.year     = request.form.get('year', type=int) or cur_year
            report.week_num = request.form.get('week_num', type=int) or cur_week

        db.session.add(report)
        db.session.flush()
        db.session.add(AuditLog(
            user_id=current_user.id,
            action='提交' if action == 'submit' else '保存草稿',
            module='weekly_reports',
            target_name=report.week_label))
        db.session.commit()
        flash('周报已提交' if action == 'submit' else '草稿已保存', 'success')
        return redirect(url_for('weekly_reports.index'))

    return render_template('weekly_reports/edit.html', report=report,
                           cur_year=cur_year, cur_week=cur_week)


# ── 只读详情 ──
@bp.route('/<int:report_id>')
@login_required
def detail(report_id):
    report = db.get_or_404(WeeklyReport, report_id)
    if report.user_id != current_user.id and not current_user.is_admin:
        abort(403)
    return render_template('weekly_reports/detail.html', report=report)


# ── 撤回 ──
@bp.route('/<int:report_id>/recall', methods=['POST'])
@login_required
def recall(report_id):
    report = db.get_or_404(WeeklyReport, report_id)
    if report.user_id != current_user.id:
        abort(403)
    report.status = 'draft'
    db.session.commit()
    flash('已撤回为草稿', 'success')
    return redirect(url_for('weekly_reports.index'))


# ── 删除 ──
@bp.route('/<int:report_id>/delete', methods=['POST'])
@login_required
def delete(report_id):
    report = db.get_or_404(WeeklyReport, report_id)
    if report.user_id != current_user.id and not current_user.is_admin:
        abort(403)
    db.session.delete(report)
    db.session.commit()
    flash('已删除', 'success')
    return redirect(url_for('weekly_reports.index'))


# ── 管理员：部门汇总 ──
@bp.route('/summary')
@login_required
def summary():
    if not current_user.is_admin:
        abort(403)
    cur_year, cur_week = _current_iso()
    year = request.args.get('year', type=int) or cur_year
    week = request.args.get('week', type=int) or cur_week
    reports = (WeeklyReport.query
               .filter_by(year=year, week_num=week, status='submitted')
               .join(User).order_by(User.display_name).all())
    week_options = (db.session.query(WeeklyReport.year, WeeklyReport.week_num)
                   .filter_by(status='submitted')
                   .distinct()
                   .order_by(WeeklyReport.year.desc(), WeeklyReport.week_num.desc())
                   .limit(52).all())
    return render_template('weekly_reports/summary.html',
                           reports=reports, year=year, week=week,
                           week_options=week_options,
                           cur_year=cur_year, cur_week=cur_week)


# ── 管理员：所有人周报 ──
@bp.route('/all')
@login_required
def all_reports():
    if not current_user.is_admin:
        abort(403)
    year = request.args.get('year', type=int) or date.today().year
    uid  = request.args.get('user_id', type=int)
    query = WeeklyReport.query.filter_by(year=year)
    if uid:
        query = query.filter_by(user_id=uid)
    reports = query.order_by(WeeklyReport.week_num.desc(),
                             WeeklyReport.user_id).all()
    users = User.query.order_by(User.display_name).all()
    return render_template('weekly_reports/all.html',
                           reports=reports, users=users,
                           year=year, selected_uid=uid)
