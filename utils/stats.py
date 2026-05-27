"""
统一的统计与告警数据来源。
仪表盘和消息通知铃铛都调用这里，确保数据完全一致。
"""
from datetime import date, timedelta
from sqlalchemy import func
from extensions import db
from models import BidProject, BidPlatform, Contract, Document

# 告警窗口（天）— 全局唯一定义
WARN_DAYS = 30


def _deadline(days=WARN_DAYS):
    return date.today() + timedelta(days=days)


def bid_alerts():
    today    = date.today()
    deadline = _deadline()
    return BidProject.query.filter(
        BidProject.bid_deadline.isnot(None),
        func.date(BidProject.bid_deadline) >= today,
        func.date(BidProject.bid_deadline) <= deadline,
        BidProject.status.in_([0, 1, 2]),
    ).order_by(BidProject.bid_deadline.asc()).all()


def ca_alerts():
    today    = date.today()
    deadline = _deadline()
    return BidPlatform.query.filter(
        BidPlatform.ca_expire_date.isnot(None),
        BidPlatform.ca_expire_date >= today,
        BidPlatform.ca_expire_date <= deadline,
    ).order_by(BidPlatform.ca_expire_date.asc()).all()


def contract_alerts():
    today    = date.today()
    deadline = _deadline()
    return Contract.query.filter(
        Contract.expire_date.isnot(None),
        Contract.expire_date >= today,
        Contract.expire_date <= deadline,
    ).order_by(Contract.expire_date.asc()).all()


def document_alerts():
    today    = date.today()
    deadline = _deadline()
    return Document.query.filter(
        Document.expire_date.isnot(None),
        Document.expire_date >= today,
        Document.expire_date <= deadline,
        Document.is_deleted.is_(False),
    ).order_by(Document.expire_date.asc()).all()


def get_all_alerts():
    """返回所有告警，仪表盘与消息通知页面共用。"""
    bids      = bid_alerts()
    cas       = ca_alerts()
    contracts = contract_alerts()
    documents = document_alerts()
    return {
        'bids':      bids,
        'cas':       cas,
        'contracts': contracts,
        'documents': documents,
        'total':     len(bids) + len(cas) + len(contracts) + len(documents),
    }
