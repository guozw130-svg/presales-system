from sqlalchemy.orm import joinedload
import os, mimetypes, time
from pathlib import Path
from flask import (Blueprint, render_template, redirect, url_for,
                   request, flash, send_file, current_app, abort, jsonify)
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from extensions import db
from models import Document, Category, AuditLog, DictCategory, DictItem

bp = Blueprint('documents', __name__, url_prefix='/documents')

# ── 工具函数 ──────────────────────────────────

def get_doctypes():
    """返回 (DictItem列表, dict_cat_id)"""
    cat = DictCategory.query.filter_by(code='doctype').first()
    if not cat:
        return [], None
    items = (DictItem.query
             .filter_by(category_id=cat.id, is_active=True)
             .order_by(DictItem.sort_order).all())
    return items, cat.id

def _upload_folder() -> Path:
    return Path(current_app.config['UPLOAD_FOLDER']).resolve()

def _upload_path(filename: str) -> Path:
    return _upload_folder() / filename

def _find_or_create_category(name: str):
    """按名称查找或创建 Category，name 可为 DictItem.label 或任意字符串"""
    if not name:
        return None
    cat = Category.query.filter_by(name=name).first()
    if not cat:
        cat = Category(name=name)
        db.session.add(cat)
        db.session.flush()
    return cat

def _category_from_value(doctype_value: str):
    """表单 doctype value → Category（兼容 value 和 label 两种传参方式）"""
    if not doctype_value:
        return None
    item = DictItem.query.filter_by(value=doctype_value).first()
    if item:
        return _find_or_create_category(item.label)
    return _find_or_create_category(doctype_value)


def _resolve_doctype(doctype_value: str):
    """返回 (category, dict_item)，兼容 value 或 label，并兼容历史数据。"""
    if not doctype_value:
        return None, None
    item = DictItem.query.filter_by(value=doctype_value).first()
    if item:
        return _find_or_create_category(item.label), item
    item = DictItem.query.filter_by(label=doctype_value).first()
    if item:
        return _find_or_create_category(item.label), item
    return _find_or_create_category(doctype_value), None

def _safe_filename(original: str) -> str:
    """生成磁盘安全文件名，中文文件名不丢扩展名"""
    safe = secure_filename(original)
    ext  = Path(original).suffix          # 保留原始扩展名
    if not safe or safe == ext.lstrip('.'):
        # secure_filename 把中文名清空了，用时间戳兜底
        safe = f'file_{int(time.time() * 1000)}{ext}'
    return safe

def _preview_type(filename: str) -> str:
    if not filename:
        return 'none'
    ext = Path(filename).suffix.lower().lstrip('.')
    if ext == 'pdf':                                           return 'pdf'
    if ext in {'jpg','jpeg','png','gif','webp','bmp','svg'}:  return 'image'
    if ext in {'txt','md','csv','json','xml','log','py','js','html','css'}: return 'text'
    if ext in {'doc','docx','xls','xlsx','ppt','pptx'}:       return 'office'
    return 'other'

# ── 列表 ─────────────────────────────────────

@bp.route('/')
@login_required
def index():
    q           = request.args.get('q', '').strip()
    # 兼容 index 模板传 label、也兼容传 value
    doctype_val = request.args.get('doctype', '').strip()
    page        = request.args.get('page', 1, type=int)
    query       = Document.query.filter_by(is_deleted=False)
    if q:
        query = query.filter(Document.name.ilike(f'%{q}%'))
    if doctype_val:
        item = DictItem.query.filter_by(value=doctype_val).first()
        if item:
            query = query.outerjoin(Category, Document.category_id == Category.id).filter(
                (Document.dict_item_id == item.id) |
                ((Document.dict_item_id.is_(None)) & (Category.name == item.label))
            )
        else:
            query = query.join(Category, Document.category_id == Category.id).filter(Category.name == doctype_val)
    pagination  = query.options(joinedload(Document.uploader), joinedload(Document.dict_item)).order_by(Document.created_at.desc()).paginate(
        page=page, per_page=20)
    doctypes, _ = get_doctypes()
    return render_template('documents/index.html',
                           pagination=pagination, doctypes=doctypes,
                           q=q, selected_type=doctype_val)

# ── 上传 ─────────────────────────────────────

@bp.route('/upload', methods=['GET', 'POST'])
@login_required
def upload():
    doctypes, dict_cat_id = get_doctypes()
    upload_max_mb = int(current_app.config.get(
        'MAX_CONTENT_LENGTH', 50 * 1024 * 1024)) // (1024 * 1024)

    if request.method == 'POST':
        uploaded_files = request.files.getlist('files')
        doctype_val    = request.form.get('doctype', '').strip()
        description    = request.form.get('description', '').strip()

        real_files = [f for f in uploaded_files if f and f.filename]
        if not real_files:
            flash('请至少选择一个文件', 'danger')
            return redirect(request.url)

        folder = _upload_folder()
        folder.mkdir(parents=True, exist_ok=True)
        category, dict_item = _resolve_doctype(doctype_val)
        saved = 0

        for f in real_files:
            safe_name = _safe_filename(f.filename)
            base, ext = os.path.splitext(safe_name)

            # 磁盘文件名去重
            save_path = folder / safe_name
            counter   = 1
            while save_path.exists():
                safe_name = f'{base}_{counter}{ext}'
                save_path = folder / safe_name
                counter  += 1

            # 自定义显示名（来自表单 docname_xxx 字段）
            field_key = 'docname_' + ''.join(
                c if c.isalnum() or c in '-_.' else '_' for c in f.filename)
            doc_name = request.form.get(field_key, '').strip()
            if not doc_name:
                doc_name = Path(f.filename).stem or safe_name

            f.save(str(save_path))  # 先存文件

            doc = Document(
                name=doc_name,
                filename=safe_name,
                category_id=category.id if category else None,
                dict_item_id=dict_item.id if dict_item else None,
                description=description or None,
                uploader_id=current_user.id,
            )
            db.session.add(doc)
            db.session.add(AuditLog(
                user_id=current_user.id, action='上传文档',
                module='documents', target_name=doc_name))
            saved += 1

        db.session.commit()
        flash(f'成功上传 {saved} 个文件', 'success')
        return redirect(url_for('documents.index'))

    return render_template('documents/upload.html',
                           doctypes=doctypes,
                           dict_cat_id=dict_cat_id,
                           upload_max_mb=upload_max_mb)

# ── 详情 ─────────────────────────────────────

@bp.route('/<int:doc_id>')
@login_required
def detail(doc_id):
    doc         = db.get_or_404(Document, doc_id)
    doctypes, _ = get_doctypes()
    type_item   = None
    if doc.category:
        type_item = next(
            (dt for dt in doctypes if dt.label == doc.category.name), None)
    ptype = _preview_type(doc.filename or '')
    return render_template('documents/detail.html',
                           doc=doc, doctypes=doctypes,
                           type_item=type_item, ptype=ptype)

# ── 下载 ─────────────────────────────────────

@bp.route('/<int:doc_id>/download')
@login_required
def download(doc_id):
    doc = db.get_or_404(Document, doc_id)
    if not doc.filename:
        flash('该文档没有关联文件', 'warning')
        return redirect(url_for('documents.detail', doc_id=doc_id))

    file_path = _upload_path(doc.filename)
    current_app.logger.info(f'[download] path={file_path}, exists={file_path.exists()}')

    if not file_path.exists():
        flash(f'磁盘文件不存在（{doc.filename}），请重新上传', 'danger')
        return redirect(url_for('documents.detail', doc_id=doc_id))

    ext           = Path(doc.filename).suffix
    download_name = doc.name + ext   # 中文名 + 原始扩展名

    return send_file(
        str(file_path),
        as_attachment=True,
        download_name=download_name,
    )

# ── 预览 ─────────────────────────────────────

@bp.route('/<int:doc_id>/preview')
@login_required
def preview(doc_id):
    doc = db.get_or_404(Document, doc_id)
    if not doc.filename:
        abort(404)
    file_path = _upload_path(doc.filename)
    if not file_path.exists():
        abort(404)

    ptype = _preview_type(doc.filename)
    if ptype == 'text':
        try:
            content = file_path.read_text(encoding='utf-8', errors='replace')[:50000]
            return jsonify({'content': content})
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    mime, _ = mimetypes.guess_type(doc.filename)
    return send_file(str(file_path),
                     mimetype=mime or 'application/octet-stream',
                     as_attachment=False)

# ── 编辑 ─────────────────────────────────────

@bp.route('/<int:doc_id>/edit', methods=['POST'])
@login_required
def edit(doc_id):
    doc             = db.get_or_404(Document, doc_id)
    doc.name        = request.form.get('name', doc.name).strip()
    doc.description = request.form.get('description', '').strip() or None
    category, dict_item = _resolve_doctype(request.form.get('doctype', '').strip())
    doc.category_id = category.id if category else None
    doc.dict_item_id = dict_item.id if dict_item else None
    expire          = request.form.get('expire_date', '').strip()
    if expire:
        from datetime import date
        try:
            doc.expire_date = date.fromisoformat(expire)
        except ValueError:
            pass
    else:
        doc.expire_date = None
    db.session.add(AuditLog(user_id=current_user.id, action='修改文档',
                            module='documents', target_name=doc.name))
    db.session.commit()
    flash(f'文档「{doc.name}」已更新', 'success')
    return redirect(url_for('documents.detail', doc_id=doc_id))

# ── 删除 ─────────────────────────────────────

@bp.route('/<int:doc_id>/delete', methods=['POST'])
@login_required
def delete(doc_id):
    doc = db.get_or_404(Document, doc_id)
    if doc.filename:
        fp = _upload_path(doc.filename)
        if fp.exists():
            fp.unlink()
    db.session.add(AuditLog(user_id=current_user.id, action='删除文档',
                            module='documents', target_name=doc.name))
    db.session.delete(doc)
    db.session.commit()
    flash(f'文档「{doc.name}」已删除', 'success')
    return redirect(url_for('documents.index'))
