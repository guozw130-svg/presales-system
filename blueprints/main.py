from flask import Blueprint, render_template, jsonify
from flask_login import login_required
from models import Document, Contract, BidProject, BidPlatform, AuditLog
from datetime import datetime, timedelta

bp = Blueprint('main', __name__)

@bp.route('/')
@login_required
def dashboard():
    today = datetime.utcnow().date()
    soon = today + timedelta(days=30)
    stats = dict(
        doc_count=Document.query.filter_by(is_deleted=False).count(),
        doc_new=Document.query.filter(Document.created_at >= datetime.utcnow()-timedelta(days=30)).count(),
        contract_count=Contract.query.count(),
        contract_expiring=Contract.query.filter(Contract.expire_date.between(today,soon)).count(),
        bid_count=BidProject.query.count(),
        bid_active=BidProject.query.filter(BidProject.status.in_([0,1,2])).count(),
        platform_count=BidPlatform.query.count(),
        ca_expiring=BidPlatform.query.filter(BidPlatform.ca_expire_date.between(today,soon)).count())
    alerts = []
    for d in Document.query.filter(Document.expire_date.between(today,soon), Document.is_deleted==False):
        alerts.append({'name':d.name,'type':'文档','days_left':(d.expire_date-today).days})
    for c in Contract.query.filter(Contract.expire_date.between(today,soon)):
        alerts.append({'name':c.name,'type':'合同','days_left':(c.expire_date-today).days})
    alerts.sort(key=lambda x:x['days_left'])
    recent_logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(15).all()
    return render_template('dashboard.html', stats=stats, alerts=alerts, recent_logs=recent_logs)

@bp.route('/notifications')
@login_required
def notifications():
    return render_template('dashboard.html', stats={}, alerts=[], recent_logs=[])

@bp.route('/api/alerts')
@login_required
def api_alerts():
    today = datetime.utcnow().date(); soon = today + timedelta(days=30)
    count = (Document.query.filter(Document.expire_date.between(today,soon), Document.is_deleted==False).count()
           + Contract.query.filter(Contract.expire_date.between(today,soon)).count()
           + BidPlatform.query.filter(BidPlatform.ca_expire_date.between(today,soon)).count())
    return jsonify({'count': count})
