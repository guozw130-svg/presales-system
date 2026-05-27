from flask import Blueprint, render_template, request
from flask_login import login_required
from models import Document, Contract, BidProject

bp = Blueprint('search', __name__, url_prefix='/search')

@bp.route('/')
@login_required
def index():
    q = request.args.get('q','').strip()
    results = {'documents':[],'contracts':[],'bids':[]}
    if q:
        results['documents'] = Document.query.filter(Document.name.ilike(f'%{q}%'),Document.is_deleted==False).limit(20).all()
        results['contracts'] = Contract.query.filter(Contract.name.ilike(f'%{q}%')|Contract.party_a.ilike(f'%{q}%')).limit(20).all()
        results['bids'] = BidProject.query.filter(BidProject.project_name.ilike(f'%{q}%')).limit(20).all()
    return render_template('search.html', q=q, results=results)
