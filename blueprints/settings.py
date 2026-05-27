from flask import (Blueprint, render_template, redirect, url_for,
                   request, flash, abort, jsonify)
from flask_login import login_required, current_user
from extensions import db
from models import User, AuditLog, DictCategory, DictItem, SysConfig

bp = Blueprint('settings', __name__, url_prefix='/settings')

DEFAULT_CONFIGS = [
    ('site_name',     '',   '站点名称',    'general'),
    ('company_name',  '',   '公司名称',    'general'),
    ('upload_max_mb', '50', '上传限制(MB)', 'general'),
    ('page_size',     '20', '每页条数',    'general'),
    ('footer_text',   '',   '页脚文字',    'general'),
]

# (code, 名称, is_system, [(value, label, color), ...])
DEFAULT_DICTS = [
    ('contract_status', '合同状态', True, [
        ('draft',      '草稿',   'secondary'),
        ('reviewing',  '审核中', 'warning'),
        ('active',     '生效',   'success'),
        ('completed',  '已完成', 'primary'),
        ('cancelled',  '已取消', 'danger'),
    ]),
    ('project_type', '项目类型', True, [
        ('software',    '软件开发', 'primary'),
        ('hardware',    '硬件采购', 'secondary'),
        ('consulting',  '咨询服务', 'info'),
        ('integration', '系统集成', 'warning'),
        ('other',       '其他',     'secondary'),
    ]),
    ('customer_type', '客户类型', True, [
        ('gov',        '政府机关',  'danger'),
        ('enterprise', '大型企业',  'primary'),
        ('soe',        '国有企业',  'warning'),
        ('private',    '民营企业',  'success'),
    ]),
    ('amount_range', '金额范围', False, [
        ('0-10',  '10万以下',  'secondary'),
        ('10-50', '10-50万',  'info'),
        ('50-100','50-100万', 'primary'),
        ('100+',  '100万以上', 'warning'),
    ]),
    ('bid_type', '招标类型', False, [
        ('open',   '公开招标',   'primary'),
        ('invite', '邀请招标',   'info'),
        ('single', '单一来源',   'warning'),
        ('nego',   '竞争性谈判', 'secondary'),
    ]),
    # ★ 文档类型 — documents 模块下拉框数据来源
    ('doctype', '文档类型', False, [
        ('proposal', '技术方案', 'primary'),
        ('contract', '合同文件', 'success'),
        ('invoice',  '发票票据', 'warning'),
        ('report',   '项目报告', 'info'),
        ('bid',      '投标文件', 'danger'),
        ('other',    '其他',     'secondary'),
    ]),
    ('industry', '行业分类', False, [
        ('finance',   '金融',   'warning'),
        ('gov',       '政府',   'danger'),
        ('health',    '医疗',   'success'),
        ('education', '教育',   'primary'),
        ('energy',    '能源',   'info'),
        ('transport', '交通',   'secondary'),
        ('mfg',       '制造',   'secondary'),
        ('other',     '其他',   'secondary'),
    ]),
]


def ensure_defaults():
    """幂等初始化：按 key/value 逐条检查，缺什么补什么，重复运行安全"""
    # SysConfig
    for key, val, name, group in DEFAULT_CONFIGS:
        if not SysConfig.query.filter_by(key=key).first():
            db.session.add(SysConfig(key=key, value=val, name=name, group=group))

    # DictCategory + DictItem（按 value 幂等）
    for code, name, is_sys, items in DEFAULT_DICTS:
        cat = DictCategory.query.filter_by(code=code).first()
        if not cat:
            cat = DictCategory(code=code, name=name, is_system=is_sys)
            db.session.add(cat)
            db.session.flush()
        for i, (val, lbl, color) in enumerate(items):
            if not DictItem.query.filter_by(
                    category_id=cat.id, value=val).first():
                db.session.add(DictItem(
                    category_id=cat.id, value=val, label=lbl,
                    color=color, sort_order=i, is_active=True))

    db.session.commit()


# ─── 路由 ────────────────────────────────────

@bp.route('/', methods=['GET', 'POST'])
@login_required
def index():
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'profile':
            current_user.display_name = request.form.get('display_name', '').strip()
            db.session.commit()
            flash('个人信息已更新', 'success')
        elif action == 'password':
            old_pw  = request.form.get('old_password', '')
            new_pw  = request.form.get('new_password', '')
            confirm = request.form.get('confirm_password', '')
            if not current_user.check_password(old_pw):
                flash('原密码错误', 'danger')
            elif len(new_pw) < 6:
                flash('新密码不能少于6位', 'danger')
            elif new_pw != confirm:
                flash('两次密码不一致', 'danger')
            else:
                current_user.set_password(new_pw)
                db.session.commit()
                flash('密码已修改', 'success')
        return redirect(url_for('settings.index'))
    return render_template('settings/index.html', active='index')


@bp.route('/config', methods=['GET', 'POST'])
@login_required
def config():
    if not current_user.is_admin:
        abort(403)
    if request.method == 'POST':
        for key in request.form:
            if key == 'csrf_token':
                continue
            cfg = SysConfig.query.filter_by(key=key).first()
            if cfg:
                cfg.value      = request.form.get(key, '').strip()
                cfg.updated_by = current_user.id
            else:
                db.session.add(SysConfig(
                    key=key, value=request.form.get(key, '').strip(),
                    updated_by=current_user.id))
        db.session.commit()
        flash('配置已保存', 'success')
        return redirect(url_for('settings.config'))
    cfgs = {c.key: c for c in SysConfig.query.order_by(
        SysConfig.group, SysConfig.id).all()}
    return render_template('settings/config.html', cfgs=cfgs, active='config')


@bp.route('/dicts')
@login_required
def dicts():
    if not current_user.is_admin:
        abort(403)
    categories = DictCategory.query.order_by(
        DictCategory.sort_order, DictCategory.id).all()
    return render_template('settings/dicts.html',
                           categories=categories, active='dicts')


@bp.route('/dicts/create', methods=['POST'])
@login_required
def create_dict():
    if not current_user.is_admin:
        abort(403)
    code = request.form.get('code', '').strip()
    name = request.form.get('name', '').strip()
    if not code or not name:
        flash('代码和名称必填', 'danger')
        return redirect(url_for('settings.dicts'))
    if DictCategory.query.filter_by(code=code).first():
        flash(f'代码"{code}"已存在', 'danger')
        return redirect(url_for('settings.dicts'))
    db.session.add(DictCategory(
        code=code, name=name,
        description=request.form.get('description', '')))
    db.session.commit()
    flash(f'字典"{name}"已创建', 'success')
    return redirect(url_for('settings.dicts'))


@bp.route('/dicts/<int:cid>/delete', methods=['POST'])
@login_required
def delete_dict(cid):
    if not current_user.is_admin:
        abort(403)
    cat = db.get_or_404(DictCategory, cid)
    if cat.is_system:
        flash('系统内置字典不可删除', 'danger')
        return redirect(url_for('settings.dicts'))
    db.session.delete(cat)
    db.session.commit()
    flash(f'字典"{cat.name}"已删除', 'success')
    return redirect(url_for('settings.dicts'))


@bp.route('/dicts/<int:cid>/items')
@login_required
def dict_items(cid):
    if not current_user.is_admin:
        abort(403)
    cat   = db.get_or_404(DictCategory, cid)
    items = (DictItem.query.filter_by(category_id=cid)
             .order_by(DictItem.sort_order, DictItem.id).all())
    return render_template('settings/dict_items.html',
                           cat=cat, items=items, active='dicts')


@bp.route('/dicts/<int:cid>/items/create', methods=['POST'])
@login_required
def create_dict_item(cid):
    if not current_user.is_admin:
        abort(403)
    val = request.form.get('value', '').strip()
    lbl = request.form.get('label', '').strip()
    if not val or not lbl:
        flash('值和标签必填', 'danger')
        return redirect(url_for('settings.dict_items', cid=cid))
    db.session.add(DictItem(
        category_id=cid, value=val, label=lbl,
        color=request.form.get('color', 'secondary'),
        sort_order=request.form.get('sort_order', 0, type=int)))
    db.session.commit()
    flash(f'"{lbl}"已添加', 'success')
    return redirect(url_for('settings.dict_items', cid=cid))


@bp.route('/dicts/items/<int:iid>/toggle', methods=['POST'])
@login_required
def toggle_dict_item(iid):
    if not current_user.is_admin:
        abort(403)
    item           = db.get_or_404(DictItem, iid)
    item.is_active = not item.is_active
    db.session.commit()
    return redirect(url_for('settings.dict_items', cid=item.category_id))


@bp.route('/dicts/items/<int:iid>/delete', methods=['POST'])
@login_required
def delete_dict_item(iid):
    if not current_user.is_admin:
        abort(403)
    item = db.get_or_404(DictItem, iid)
    cid  = item.category_id
    db.session.delete(item)
    db.session.commit()
    flash('已删除', 'success')
    return redirect(url_for('settings.dict_items', cid=cid))


@bp.route('/users')
@login_required
def users():
    if not current_user.is_admin:
        abort(403)
    return render_template('settings/users.html',
                           users=User.query.order_by(User.id).all(),
                           active='users')


@bp.route('/users/create', methods=['POST'])
@login_required
def create_user():
    if not current_user.is_admin:
        abort(403)
    username = request.form.get('username', '').strip()
    display  = request.form.get('display_name', '').strip()
    password = request.form.get('password', '')
    if not username:
        flash('用户名必填', 'danger')
        return redirect(url_for('settings.users'))
    if len(password) < 6:
        flash('密码不能少于6位', 'danger')
        return redirect(url_for('settings.users'))
    if User.query.filter_by(username=username).first():
        flash(f'用户名"{username}"已存在', 'danger')
        return redirect(url_for('settings.users'))
    u = User(username=username,
             display_name=display or username,
             is_admin=bool(request.form.get('is_admin')))
    u.set_password(password)
    db.session.add(u)
    db.session.add(AuditLog(user_id=current_user.id, action='创建用户',
                            module='settings', target_name=username))
    db.session.commit()
    flash(f'用户"{display or username}"已创建', 'success')
    return redirect(url_for('settings.users'))


@bp.route('/users/<int:uid>/edit', methods=['POST'])
@login_required
def edit_user(uid):
    if not current_user.is_admin:
        abort(403)
    u              = db.get_or_404(User, uid)
    u.display_name = request.form.get('display_name', u.display_name).strip()
    u.is_admin     = bool(request.form.get('is_admin'))
    new_pw         = request.form.get('password', '').strip()
    if new_pw:
        if len(new_pw) < 6:
            flash('密码不能少于6位', 'danger')
            return redirect(url_for('settings.users'))
        u.set_password(new_pw)
    db.session.commit()
    flash(f'用户"{u.display_name}"已更新', 'success')
    return redirect(url_for('settings.users'))


@bp.route('/users/<int:uid>/toggle', methods=['POST'])
@login_required
def toggle_user(uid):
    if not current_user.is_admin:
        abort(403)
    if uid == current_user.id:
        flash('不能禁用自己', 'danger')
        return redirect(url_for('settings.users'))
    u           = db.get_or_404(User, uid)
    u.is_active = not getattr(u, 'is_active', True)
    db.session.commit()
    flash(f'"{u.display_name}"已{"启用" if u.is_active else "禁用"}', 'success')
    return redirect(url_for('settings.users'))


@bp.route('/users/<int:uid>/delete', methods=['POST'])
@login_required
def delete_user(uid):
    if not current_user.is_admin:
        abort(403)
    if uid == current_user.id:
        flash('不能删除自己', 'danger')
        return redirect(url_for('settings.users'))
    u    = db.get_or_404(User, uid)
    name = u.display_name or u.username
    db.session.delete(u)
    db.session.add(AuditLog(user_id=current_user.id, action='删除用户',
                            module='settings', target_name=name))
    db.session.commit()
    flash(f'用户"{name}"已删除', 'success')
    return redirect(url_for('settings.users'))


@bp.route('/logs')
@login_required
def logs():
    if not current_user.is_admin:
        abort(403)
    module = request.args.get('module', '')
    uid    = request.args.get('user_id', type=int)
    query  = AuditLog.query
    if module:
        query = query.filter_by(module=module)
    if uid:
        query = query.filter_by(user_id=uid)
    pagination = query.order_by(AuditLog.created_at.desc()).paginate(
        page=request.args.get('page', 1, int), per_page=30)
    user_list = User.query.order_by(User.display_name).all()
    modules   = [m[0] for m in db.session.query(AuditLog.module).distinct().all()]
    return render_template('settings/logs.html',
                           pagination=pagination,
                           user_list=user_list,
                           modules=modules,
                           active='logs')


@bp.route('/api/dict/<code>')
@login_required
def api_dict(code):
    cat   = DictCategory.query.filter_by(code=code).first_or_404()
    items = (DictItem.query
             .filter_by(category_id=cat.id, is_active=True)
             .order_by(DictItem.sort_order).all())
    return jsonify([{'value': i.value, 'label': i.label,
                     'color': i.color} for i in items])
