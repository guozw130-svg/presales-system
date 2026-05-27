import os
from flask import Flask
from extensions import db, login_manager, csrf
from models import User


def create_app():
    app = Flask(__name__)
    app.config.from_object('config.Config')

    os.makedirs(app.instance_path,           exist_ok=True)
    os.makedirs(app.config['UPLOAD_FOLDER'],  exist_ok=True)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    @login_manager.user_loader
    def load_user(uid):
        return db.session.get(User, int(uid))

    # ── 注册蓝图（文件名与 blueprints/ 目录完全对应）──
    from blueprints.auth            import bp as auth_bp
    from blueprints.main            import bp as main_bp
    from blueprints.documents       import bp as doc_bp
    from blueprints.contracts       import bp as contract_bp
    from blueprints.bids            import bp as bid_bp
    from blueprints.platforms       import bp as platform_bp
    from blueprints.templatesbp     import bp as tmpl_bp        # templatesbp.py
    from blueprints.settings        import bp as settings_bp
    from blueprints.search          import bp as search_bp
    from blueprints.weekly_reports  import bp as wr_bp          # weekly_reports.py
    from blueprints.contract_import import bp as contractimport_bp  # contract_import.py
    from blueprints.bid_analysis import bp as bidanalysis_bp
    from blueprints.bid_tasks import bp as bidtasks_bp

    for bp in (auth_bp, main_bp, doc_bp, contract_bp, bid_bp,
           platform_bp, tmpl_bp, settings_bp, search_bp,
           wr_bp, contractimport_bp, bidanalysis_bp, bidtasks_bp):
        app.register_blueprint(bp)

    # ── 全局 context_processor：铃铛计数 + today ──
    from flask_login import current_user
    from datetime import date as _date

    @app.context_processor
    def inject_globals():
        ctx = {'today': _date.today()}
        try:
            if current_user.is_authenticated:
                from utils.stats import get_all_alerts
                alerts = get_all_alerts()
                ctx['navbar_alerts']      = alerts
                ctx['navbar_alert_count'] = alerts['total']
        except Exception:
            ctx['navbar_alerts']      = None
            ctx['navbar_alert_count'] = 0
        return ctx

    # ── 其他初始化 ──
    from blueprints.settings import ensure_defaults

    with app.app_context():
        db.create_all()

        # --- 自动迁移：将旧的 Category 映射到 DictItem ---
        try:
            result = db.session.execute(db.text("PRAGMA table_info(document)")).fetchall()
            cols = [row[1] for row in result]
            if 'dict_item_id' not in cols:
                db.session.execute(db.text("ALTER TABLE document ADD COLUMN dict_item_id INTEGER REFERENCES dict_items(id)"))
                db.session.commit()

                db.session.execute(db.text('''
                    UPDATE document 
                    SET dict_item_id = (
                        SELECT di.id 
                        FROM dict_items di 
                        JOIN dict_categories dc ON di.category_id = dc.id 
                        JOIN category c ON c.id = document.category_id 
                        WHERE dc.code = 'doctype' AND di.label = c.name
                    )
                    WHERE category_id IS NOT NULL
                '''))
                db.session.commit()
        except Exception as e:
            print("Document category migration failed:", e)
            db.session.rollback()

        ensure_defaults()

    from filters import register_filters
    register_filters(app)

    return app


if __name__ == '__main__':
    app = create_app()

    with app.app_context():
        db.create_all()

        # --- 自动迁移：将旧的 Category 映射到 DictItem ---
        try:
            result = db.session.execute(db.text("PRAGMA table_info(document)")).fetchall()
            cols = [row[1] for row in result]
            if 'dict_item_id' not in cols:
                db.session.execute(db.text("ALTER TABLE document ADD COLUMN dict_item_id INTEGER REFERENCES dict_items(id)"))
                db.session.commit()

                db.session.execute(db.text('''
                    UPDATE document 
                    SET dict_item_id = (
                        SELECT di.id 
                        FROM dict_items di 
                        JOIN dict_categories dc ON di.category_id = dc.id 
                        JOIN category c ON c.id = document.category_id 
                        WHERE dc.code = 'doctype' AND di.label = c.name
                    )
                    WHERE category_id IS NOT NULL
                '''))
                db.session.commit()
        except Exception as e:
            print("Document category migration failed:", e)
            db.session.rollback()

        if not User.query.filter_by(username='admin').first():
            u = User(username='admin', display_name='管理员', is_admin=True)
            u.set_password('admin123')
            db.session.add(u)
            db.session.commit()
            print('初始用户已创建  admin / admin123')
    app.run(host='0.0.0.0', port=5000, debug=False)
