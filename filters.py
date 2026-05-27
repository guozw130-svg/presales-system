"""
presales_system/filters.py
全局 Jinja2 过滤器注册模块
在 create_app() 中调用 register_filters(app) 即可
"""


def register_filters(app):
    """注册所有自定义 Jinja2 过滤器"""

    # ── 文件图标 ──
    @app.template_filter('file_icon')
    def file_icon(filename: str) -> str:
        """根据文件扩展名返回对应的 Bootstrap Icons class 名"""
        if not filename:
            return 'bi-file-earmark'
        ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''
        mapping = {
            'pdf':  'bi-file-earmark-pdf',
            'doc':  'bi-file-earmark-word',
            'docx': 'bi-file-earmark-word',
            'xls':  'bi-file-earmark-excel',
            'xlsx': 'bi-file-earmark-excel',
            'csv':  'bi-file-earmark-spreadsheet',
            'ppt':  'bi-file-earmark-ppt',
            'pptx': 'bi-file-earmark-ppt',
            'jpg':  'bi-file-earmark-image',
            'jpeg': 'bi-file-earmark-image',
            'png':  'bi-file-earmark-image',
            'gif':  'bi-file-earmark-image',
            'webp': 'bi-file-earmark-image',
            'svg':  'bi-file-earmark-image',
            'zip':  'bi-file-earmark-zip',
            'rar':  'bi-file-earmark-zip',
            '7z':   'bi-file-earmark-zip',
            'tar':  'bi-file-earmark-zip',
            'gz':   'bi-file-earmark-zip',
            'txt':  'bi-file-earmark-text',
            'md':   'bi-file-earmark-text',
            'log':  'bi-file-earmark-text',
            'mp4':  'bi-file-earmark-play',
            'avi':  'bi-file-earmark-play',
            'mov':  'bi-file-earmark-play',
            'mp3':  'bi-file-earmark-music',
            'wav':  'bi-file-earmark-music',
        }
        return mapping.get(ext, 'bi-file-earmark')

    # ── 文件大小格式化 ──
    @app.template_filter('filesize')
    def filesize(size_bytes):
        """将字节数转换为可读字符串，如 1.2 MB"""
        if not size_bytes:
            return '—'
        try:
            size_bytes = int(size_bytes)
        except (TypeError, ValueError):
            return '—'
        if size_bytes < 1024:
            return f'{size_bytes} B'
        elif size_bytes < 1024 ** 2:
            return f'{size_bytes / 1024:.1f} KB'
        elif size_bytes < 1024 ** 3:
            return f'{size_bytes / 1024 ** 2:.2f} MB'
        return f'{size_bytes / 1024 ** 3:.2f} GB'

    # ── 日期格式化 ──
    @app.template_filter('datefmt')
    def datefmt(value, fmt='%Y-%m-%d %H:%M'):
        """格式化 datetime 对象，value 为 None 时返回 —"""
        if not value:
            return '—'
        try:
            return value.strftime(fmt)
        except Exception:
            return str(value)
