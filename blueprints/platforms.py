from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_required, current_user
from extensions import db
from models import BidPlatform, AuditLog
from datetime import datetime

bp = Blueprint('platforms', __name__, url_prefix='/platforms')

@bp.route('/')
@login_required
def index():
    platforms = BidPlatform.query.order_by(BidPlatform.name).all()
    return render_template('platforms/index.html', platforms=platforms)

@bp.route('/create', methods=['GET', 'POST'])
@login_required
def create():
    if request.method == 'POST':
        p = BidPlatform(
            name=request.form['name'],
            url=request.form.get('url'),
            username=request.form.get('username'),
            notes=request.form.get('notes'))
        ed = request.form.get('ca_expire_date')
        if ed:
            p.ca_expire_date = datetime.strptime(ed, '%Y-%m-%d').date()
        if request.form.get('password'):
            p.set_password(request.form['password'])
        db.session.add(p)
        db.session.add(AuditLog(
            user_id=current_user.id, action='\u65b0\u5efa',
            module='platforms', target_name=p.name))
        db.session.commit()
        flash('\u5e73\u53f0\u5df2\u6dfb\u52a0', 'success')
        return redirect(url_for('platforms.index'))
    return redirect(url_for('platforms.index'))

@bp.route('/<int:platform_id>/edit', methods=['GET', 'POST'])
@login_required
def edit(platform_id):
    p = BidPlatform.query.get_or_404(platform_id)
    if request.method == 'POST':
        p.name     = request.form['name']
        p.url      = request.form.get('url')
        p.username = request.form.get('username')
        p.notes    = request.form.get('notes')
        ed = request.form.get('ca_expire_date')
        if ed:
            p.ca_expire_date = datetime.strptime(ed, '%Y-%m-%d').date()
        if request.form.get('password'):
            p.set_password(request.form['password'])
        db.session.commit()
        flash('\u5df2\u66f4\u65b0', 'success')
        return redirect(url_for('platforms.index'))
    return render_template('platforms/index.html',
                           platforms=BidPlatform.query.order_by(BidPlatform.name).all(),
                           edit_platform=p)

@bp.route('/<int:platform_id>/delete', methods=['POST'])
@login_required
def delete(platform_id):
    p = BidPlatform.query.get_or_404(platform_id)
    db.session.delete(p)
    db.session.commit()
    flash('\u5df2\u5220\u9664', 'success')
    return redirect(url_for('platforms.index'))
