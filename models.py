from datetime import datetime, timedelta, date
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from extensions import db

try:
    from cryptography.fernet import Fernet
except ImportError:
    Fernet = None


doctags = db.Table(
    'doctags',
    db.Column('doc_id', db.Integer, db.ForeignKey('document.id'), primary_key=True),
    db.Column('tag_id', db.Integer, db.ForeignKey('tag.id'), primary_key=True),
)


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    display_name = db.Column(db.String(120))
    password_hash = db.Column(db.String(256), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, pwd):
        self.password_hash = generate_password_hash(pwd)

    def check_password(self, pwd):
        return check_password_hash(self.password_hash, pwd)


class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False)
    documents = db.relationship('Document', backref='category', lazy='dynamic')


class Tag(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(60), unique=True, nullable=False)
    color = db.Column(db.String(20), default='secondary')


class Document(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    filename = db.Column(db.String(300))
    description = db.Column(db.Text)
    version = db.Column(db.Integer, default=1)
    category_id = db.Column(db.Integer, db.ForeignKey('category.id'))
    dict_item_id = db.Column(db.Integer, db.ForeignKey('dict_items.id'))
    dict_item = db.relationship('DictItem', foreign_keys=[dict_item_id])
    uploader_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    expire_date = db.Column(db.Date)
    is_deleted = db.Column(db.Boolean, default=False)
    parent_id = db.Column(db.Integer, db.ForeignKey('document.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    uploader = db.relationship('User', backref='documents')
    tags = db.relationship('Tag', secondary=doctags, backref='documents')
    children = db.relationship('Document', backref=db.backref('parent', remote_side=[id]))

    @property
    def is_expiring_soon(self):
        if not self.expire_date:
            return False
        return (self.expire_date - datetime.utcnow().date()).days <= 30


class Contract(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    party_a = db.Column(db.String(200))
    party_b = db.Column(db.String(200))
    amount = db.Column(db.Float)
    sign_date = db.Column(db.Date)
    expire_date = db.Column(db.Date)
    status = db.Column(db.String(20), default='draft')
    description = db.Column(db.Text)
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    @property
    def is_expiring_soon(self):
        if not self.expire_date:
            return False
        return (self.expire_date - datetime.utcnow().date()).days <= 30


class BidProject(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    project_name = db.Column(db.String(300), nullable=False)
    purchaser = db.Column(db.String(200))
    budget = db.Column(db.Float)
    bid_deadline = db.Column(db.DateTime)
    open_date = db.Column(db.Date)
    status = db.Column(db.Integer, default=0)
    notes = db.Column(db.Text)
    owner_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    owner = db.relationship('User', backref='bids')
    files = db.relationship('BidFile', backref='bid', cascade='all, delete-orphan')

    STATUSMAP = {
        0: '待跟进',
        1: '报名中',
        2: '编制中',
        3: '已投标',
        4: '已废标',
        5: '已结束',
    }

    @property
    def status_label(self):
        return self.STATUSMAP.get(self.status, '未知')


class BidFile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    bid_id = db.Column(db.Integer, db.ForeignKey('bid_project.id'), nullable=False)
    filename = db.Column(db.String(300))
    stored_name = db.Column(db.String(300))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    @property
    def createdat(self):
        return self.created_at


class BidPlatform(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    url = db.Column(db.String(500))
    username = db.Column(db.String(200))
    password = db.Column('password', db.String(500))
    ca_expire_date = db.Column(db.Date)
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, pwd):
        from flask import current_app
        key = current_app.config.get('FERNET_KEY')
        if not key or not Fernet:
            self.password = pwd
            return
        self.password = Fernet(key.encode() if isinstance(key, str) else key).encrypt(pwd.encode()).decode()

    def get_password(self):
        from flask import current_app
        key = current_app.config.get('FERNET_KEY')
        if not key or not Fernet:
            return self.password
        try:
            return Fernet(key.encode() if isinstance(key, str) else key).decrypt(self.password.encode()).decode()
        except Exception:
            return self.password

    @property
    def ca_expiring_soon(self):
        if not self.ca_expire_date:
            return False
        return (self.ca_expire_date - datetime.utcnow().date()).days <= 30


class TechTemplate(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    filename = db.Column(db.String(300))
    version = db.Column(db.Integer, default=1)
    parent_id = db.Column(db.Integer, db.ForeignKey('tech_template.id'))
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    ratings = db.relationship('TemplateRating', backref='template', cascade='all, delete-orphan')
    favorites = db.relationship('TemplateFavorite', backref='template', cascade='all, delete-orphan')

    @property
    def avg_rating(self):
        if not self.ratings:
            return 0
        return sum(r.score for r in self.ratings) / len(self.ratings)


class TemplateRating(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    template_id = db.Column(db.Integer, db.ForeignKey('tech_template.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    score = db.Column(db.Integer, nullable=False)
    __table_args__ = (db.UniqueConstraint('template_id', 'user_id', name='uq_template_rating_user'),)


class TemplateFavorite(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    template_id = db.Column(db.Integer, db.ForeignKey('tech_template.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    __table_args__ = (db.UniqueConstraint('template_id', 'user_id', name='uq_template_favorite_user'),)


class AuditLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    action = db.Column(db.String(50))
    module = db.Column(db.String(50))
    target_name = db.Column(db.String(300))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user = db.relationship('User')


import json as _json


class WeeklyReport(db.Model):
    __tablename__ = 'weekly_reports'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    year = db.Column(db.Integer, nullable=False)
    week_num = db.Column(db.Integer, nullable=False)
    tasks_json = db.Column('tasks_json', db.Text, default='[]')
    summary = db.Column(db.Text)
    next_plan = db.Column(db.Text)
    status = db.Column(db.String(10), default='draft')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    user = db.relationship('User', backref=db.backref('weekly_reports', lazy='dynamic'))
    __table_args__ = (db.UniqueConstraint('user_id', 'year', 'week_num', name='uq_user_week'),)

    @property
    def tasks(self):
        try:
            return _json.loads(self.tasks_json or '[]')
        except Exception:
            return []

    @tasks.setter
    def tasks(self, val):
        self.tasks_json = _json.dumps(val, ensure_ascii=False)

    @property
    def week_label(self):
        return f'{self.year}年第{self.week_num}周'

    @property
    def week_start_date(self):
        try:
            return date.fromisocalendar(int(self.year), int(self.week_num), 1)
        except Exception:
            return date.today()

    @property
    def week_end_date(self):
        try:
            return date.fromisocalendar(int(self.year), int(self.week_num), 7)
        except Exception:
            return date.today()

    @property
    def avg_completion(self):
        tasks = self.tasks or []
        if not tasks:
            return 0
        vals = []
        for item in tasks:
            try:
                vals.append(max(0, min(100, int(item.get('completion', 0)))))
            except Exception:
                vals.append(0)
        return round(sum(vals) / len(vals)) if vals else 0


class ContractRecord(db.Model):
    __tablename__ = 'contract_records'
    id = db.Column(db.Integer, primary_key=True)
    seq_no = db.Column(db.String(50))
    project_name = db.Column(db.String(200))
    client = db.Column(db.String(200))
    contract_name = db.Column(db.String(200))
    sign_date = db.Column(db.String(50))
    amount_range = db.Column(db.String(100))
    amount_wan = db.Column(db.Float)
    contact = db.Column(db.String(200))
    has_contract = db.Column(db.String(20))
    payment_receipt = db.Column(db.String(20))
    acceptance = db.Column(db.String(20))
    bid_notice = db.Column(db.String(20))
    invoice = db.Column(db.String(20))
    summary = db.Column(db.Text)
    notes = db.Column(db.Text)
    import_batch = db.Column(db.String(100))
    imported_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    imported_at = db.Column(db.DateTime, default=datetime.utcnow)
    importer = db.relationship('User', backref=db.backref('contract_imports', lazy='dynamic'))


class DictCategory(db.Model):
    __tablename__ = 'dict_categories'
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(50), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.String(200))
    sort_order = db.Column(db.Integer, default=0)
    is_system = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    items = db.relationship('DictItem', backref='category', lazy='dynamic', cascade='all, delete-orphan')


class DictItem(db.Model):
    __tablename__ = 'dict_items'
    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(db.Integer, db.ForeignKey('dict_categories.id'), nullable=False)
    value = db.Column(db.String(100), nullable=False)
    label = db.Column(db.String(100), nullable=False)
    color = db.Column(db.String(20), default='secondary')
    sort_order = db.Column(db.Integer, default=0)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class SysConfig(db.Model):
    __tablename__ = 'sys_configs'
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(100), unique=True, nullable=False)
    value = db.Column(db.Text)
    name = db.Column(db.String(100))
    group = db.Column(db.String(50), default='general')
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    updated_by = db.Column(db.Integer, db.ForeignKey('user.id'))


class BidAnalysisTask(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    bid_id = db.Column(db.Integer, db.ForeignKey('bid_project.id'), nullable=False)
    bid_file_id = db.Column(db.Integer, db.ForeignKey('bid_file.id'))
    filename = db.Column(db.String(300))
    status = db.Column(db.String(20), default='pending')
    source_text = db.Column(db.Text)
    result_summary = db.Column(db.Text)
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    finished_at = db.Column(db.DateTime)

    bid = db.relationship('BidProject', backref=db.backref('analysis_tasks', lazy='dynamic', cascade='all, delete-orphan'))
    bid_file = db.relationship('BidFile', backref=db.backref('analysis_tasks', lazy='dynamic'))
    creator = db.relationship('User', backref=db.backref('bid_analysis_tasks', lazy='dynamic'))


class BidRequirementItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    bid_id = db.Column(db.Integer, db.ForeignKey('bid_project.id'), nullable=False)
    analysis_task_id = db.Column(db.Integer, db.ForeignKey('bid_analysis_task.id'))
    req_type = db.Column(db.String(50))
    req_name = db.Column(db.String(200), nullable=False)
    category = db.Column(db.String(50))
    source_quote = db.Column(db.Text)
    required_level = db.Column(db.String(20), default='required')
    time_scope = db.Column(db.String(100))
    format_rule = db.Column(db.String(200))
    status = db.Column(db.String(20), default='pending')
    sort_order = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    bid = db.relationship('BidProject', backref=db.backref('requirement_items', lazy='dynamic', cascade='all, delete-orphan'))
    analysis_task = db.relationship('BidAnalysisTask', backref=db.backref('requirements', lazy='dynamic', cascade='all, delete-orphan'))

    @property
    def requiredlevel(self):
        return self.required_level

    @property
    def timescope(self):
        return self.time_scope

    @property
    def formatrule(self):
        return self.format_rule

    @property
    def sourcequote(self):
        return self.source_quote


class BidRequirementMatch(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    requirement_id = db.Column(db.Integer, db.ForeignKey('bid_requirement_item.id'), nullable=False)
    match_type = db.Column(db.String(20), nullable=False)
    document_id = db.Column(db.Integer, db.ForeignKey('document.id'))
    contract_record_id = db.Column(db.Integer, db.ForeignKey('contract_records.id'))
    confidence = db.Column(db.Float, default=0.0)
    is_selected = db.Column(db.Boolean, default=True)
    note = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    requirement = db.relationship('BidRequirementItem', backref=db.backref('matches', lazy='dynamic', cascade='all, delete-orphan'))
    document = db.relationship('Document', backref=db.backref('bid_requirement_matches', lazy='dynamic'))
    contract_record = db.relationship('ContractRecord', backref=db.backref('bid_requirement_matches', lazy='dynamic'))

    @property
    def matchtype(self):
        return self.match_type

    @property
    def contractrecord(self):
        return self.contract_record


class BidTask(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    bid_id = db.Column(db.Integer, db.ForeignKey('bid_project.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    task_type = db.Column(db.String(50), default='manual')
    priority = db.Column(db.String(20), default='medium')
    status = db.Column(db.String(20), default='todo')
    owner_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    start_at = db.Column(db.DateTime)
    due_at = db.Column(db.DateTime)
    completed_at = db.Column(db.DateTime)
    note = db.Column(db.Text)
    sort_order = db.Column(db.Integer, default=0)
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    bid = db.relationship('BidProject', backref=db.backref('tasks', lazy='dynamic', cascade='all, delete-orphan'))
    owner = db.relationship('User', foreign_keys=[owner_id], backref=db.backref('owned_bid_tasks', lazy='dynamic'))
    creator = db.relationship('User', foreign_keys=[created_by], backref=db.backref('created_bid_tasks', lazy='dynamic'))

    @property
    def is_overdue(self):
        return bool(self.due_at and self.status not in ('done', 'cancelled') and self.due_at < datetime.utcnow())
