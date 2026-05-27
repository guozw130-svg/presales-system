import os
from app import create_app
from extensions import db
from models import BidProject, BidFile


def find_best_match(folder, filename):
    if not os.path.isdir(folder):
        return None

    direct = os.path.join(folder, filename)
    if os.path.exists(direct):
        return os.path.basename(direct)

    target_name = (filename or '').strip().lower()
    target_base, target_ext = os.path.splitext(target_name)

    candidates = []
    for name in os.listdir(folder):
        full = os.path.join(folder, name)
        if not os.path.isfile(full):
            continue
        low = name.lower()
        base, ext = os.path.splitext(low)

        if low == target_name:
            return name
        if target_base and target_ext and base == target_base and ext == target_ext:
            candidates.append((0, name))
        elif target_base and base.startswith(target_base) and ext == target_ext:
            candidates.append((1, name))
        elif target_ext and ext == target_ext:
            candidates.append((2, name))

    if candidates:
        candidates.sort(key=lambda x: (x[0], x[1]))
        return candidates[0][1]
    return None


def main():
    app = create_app()
    with app.app_context():
        total = 0
        fixed = 0
        missing = 0

        print('开始修复历史投标附件记录...')
        print('-' * 60)

        for bf in BidFile.query.order_by(BidFile.id.asc()).all():
            total += 1
            folder = os.path.join(app.config['UPLOAD_FOLDER'], 'bids', str(bf.bid_id))
            current_name = bf.filename or ''
            current_path = os.path.join(folder, current_name)

            if current_name and os.path.exists(current_path):
                print(f'[OK] BidFile#{bf.id} bid_id={bf.bid_id} filename={bf.filename}')
                continue

            match_name = find_best_match(folder, current_name)
            if match_name:
                old_name = bf.filename
                bf.filename = match_name
                fixed += 1
                print(f'[FIX] BidFile#{bf.id} bid_id={bf.bid_id} {old_name}  ->  {match_name}')
            else:
                missing += 1
                print(f'[MISS] BidFile#{bf.id} bid_id={bf.bid_id} filename={bf.filename} | folder={folder}')

        db.session.commit()

        print('-' * 60)
        print(f'总记录: {total}')
        print(f'修复数: {fixed}')
        print(f'缺失数: {missing}')
        print('完成。')


if __name__ == '__main__':
    main()
