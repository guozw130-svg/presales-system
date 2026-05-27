import os
from flask import Flask
from extensions import db, login_manager, csrf
from models import User


def create_app():
    app = Flask(__name__)
    app.config.from_object('config.Config')
    os.makedirs(app.instance_path, exist_ok=True)
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    @login_manager.user_loader
    def load_user(uid):
        return db.session.get(User, int(uid))

    from blueprints.auth import bp as auth_bp
    from blueprints.main import bp as main_bp
    from blueprints.documents import bp as doc_bp
    from blueprints.contracts import bp as contract_bp
    from blueprints.bids import bp as bid_bp
    from blueprints.platforms import bp as platform_bp
    from blueprints.templates_bp import bp as tmpl_bp
    from blueprints.settings import bp as settings_bp
    from blueprints.search import bp as search_bp
    from blueprints.weekly_reports import bp as wr_bp
    from blueprints.contract_import import bp as contract_import_bp

    for bp in [auth_bp, main_bp, doc_bp, contract_bp, bid_bp,
               platform_bp, tmpl_bp, settings_bp, search_bp, wr_bp,
               contract_import_bp]:
        app.register_blueprint(bp)

    # 初始化数据库 & 默认数据
    from blueprints.settings import ensure_defaults
    with app.app_context():
        db.create_all()
        ensure_defaults()

    # 注册自定义 Jinja2 过滤器（必须在 with 块外部）
    from filters import register_filters
    register_filters(app)

    return app


if __name__ == '__main__':
    app = create_app()
    with app.app_context():
        db.create_all()
        if not User.query.filter_by(username='admin').first():
            u = User(username='admin', display_name='管理员', is_admin=True)
            u.set_password('admin123')
            db.session.add(u)
            db.session.commit()
            print("默认管理员已创建: admin / admin123")
    app.run(host='0.0.0.0', port=5000, debug=False)
