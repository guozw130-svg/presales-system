# migrate_add_stored_name.py
from app import create_app
from extensions import db

app = create_app()

with app.app_context():
    with db.engine.connect() as conn:
        # 检查字段是否已存在，避免重复执行报错
        result = conn.execute(db.text("PRAGMA table_info(bid_file)"))
        columns = [row[1] for row in result]

        if 'stored_name' not in columns:
            conn.execute(db.text(
                "ALTER TABLE bid_file ADD COLUMN stored_name VARCHAR(300)"
            ))
            conn.execute(db.text(
                "UPDATE bid_file SET stored_name = filename WHERE stored_name IS NULL"
            ))
            conn.commit()
            print("✅ 迁移完成：已添加 stored_name 字段")
        else:
            print("ℹ️  字段已存在，无需迁移")