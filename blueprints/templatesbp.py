import os, uuid
from flask import (Blueprint, render_template, redirect, url_for,
                   request, flash, send_from_directory, current_app, abort)
from flask_login import login_required, current_user
from extensions import db
from models import TechTemplate, AuditLog

bp = Blueprint('templatesbp', __name__, url_prefix='/tech-templates')


@bp.route('/')
@login_required
def index():
    q = request.args.get('q', '')
    query = TechTemplate.query
    if q:
        query = query.filter(TechTemplate.name.ilike(f'%{q}%'))
    pagination = (query.order_by(TechTemplate.created_at.desc())
                  .paginate(page=request.args.get('page', 1, int), per_page=12))
    return render_template('tech_templates/index.html',
                           templates=pagination.items,
                           pagination=pagination)


@bp.route('/create', methods=['GET', 'POST'])
@login_required
def create():
    if not current_user.is_admin:
        abort(403)
    if request.method == 'POST':
        f = request.files.get('file')
        saved = None
        if f and f.filename:
            ext = f.filename.rsplit('.', 1)[-1].lower()
            saved = f'{uuid.uuid4().hex}.{ext}'
            f.save(os.path.join(current_app.config['UPLOAD_FOLDER'], saved))
        t = TechTemplate(
            name=request.form['name'],
            description=request.form.get('description', ''),
            filename=saved,
            created_by=current_user.id,
        )
        db.session.add(t)
        db.session.add(AuditLog(user_id=current_user.id, action='新建技术模板',
                                module='templates', target_name=t.name))
        db.session.commit()
        flash(f'模板「{t.name}」已创建', 'success')
        return redirect(url_for('templatesbp.index'))
    return render_template('tech_templates/create.html')


@bp.route('/<int:tmpl_id>/download')
@login_required
def download(tmpl_id):
    t = TechTemplate.query.get_or_404(tmpl_id)
    if not t.filename:
        abort(404)
    return send_from_directory(current_app.config['UPLOAD_FOLDER'],
                               t.filename, as_attachment=True,
                               download_name=t.name)


@bp.route('/<int:tmpl_id>/edit', methods=['GET', 'POST'])
@login_required
def edit(tmpl_id):
    if not current_user.is_admin:
        abort(403)
    t = TechTemplate.query.get_or_404(tmpl_id)
    if request.method == 'POST':
        t.name = request.form['name']
        t.description = request.form.get('description', '')
        db.session.add(AuditLog(user_id=current_user.id, action='修改技术模板',
                                module='templates', target_name=t.name))
        db.session.commit()
        flash(f'模板「{t.name}」已更新', 'success')
        return redirect(url_for('templatesbp.index'))
    return render_template('tech_templates/edit.html', t=t)


@bp.route('/<int:tmpl_id>/delete', methods=['POST'])
@login_required
def delete(tmpl_id):
    if not current_user.is_admin:
        abort(403)
    t = TechTemplate.query.get_or_404(tmpl_id)
    if t.filename:
        path = os.path.join(current_app.config['UPLOAD_FOLDER'], t.filename)
        if os.path.exists(path):
            os.remove(path)
    db.session.add(AuditLog(user_id=current_user.id, action='删除技术模板',
                            module='templates', target_name=t.name))
    db.session.delete(t)
    db.session.commit()
    flash(f'模板「{t.name}」已删除', 'success')
    return redirect(url_for('templatesbp.index'))
