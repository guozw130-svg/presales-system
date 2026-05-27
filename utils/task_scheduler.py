from datetime import datetime, timedelta


DEFAULT_TASK_TEMPLATES = [
    ('阅读招标文件', -10, 'high'),
    ('梳理商务资料清单', -9, 'high'),
    ('准备资质与证明材料', -7, 'high'),
    ('准备业绩与合同证明', -6, 'medium'),
    ('编写技术方案', -5, 'high'),
    ('内部评审与报价确认', -3, 'high'),
    ('盖章与扫描归档', -2, 'medium'),
    ('上传投标文件', -1, 'urgent'),
]


def build_default_tasks(bid):
    deadline = bid.bid_deadline or datetime.utcnow()
    rows = []
    for idx, (name, offset_days, priority) in enumerate(DEFAULT_TASK_TEMPLATES, start=1):
        due_at = deadline + timedelta(days=offset_days)
        start_at = due_at - timedelta(days=1)
        rows.append({
            'title': name,
            'task_type': 'system',
            'priority': priority,
            'start_at': start_at,
            'due_at': due_at,
            'sort_order': idx,
        })
    return rows
