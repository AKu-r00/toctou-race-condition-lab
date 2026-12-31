import contextvars
import json
import logging
import sys
from datetime import datetime, timezone
from app.models import AuditLog

request_id = contextvars.ContextVar('request_id', default='system')
logger = logging.getLogger('racelab')
logger.setLevel(logging.INFO)
if not logger.handlers:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter('%(message)s'))
    logger.addHandler(handler)
logger.propagate = False


def emit(event, **details):
    logger.info(json.dumps({'timestamp': datetime.now(timezone.utc).isoformat(), 'source': 'backend',
                            'request_id': request_id.get(), 'event': event, **details}, ensure_ascii=False))


def audit(db, user_id, event, **details):
    db.add(AuditLog(request_id=request_id.get(), user_id=user_id, event=event, details=details,
                    created_at=datetime.now(timezone.utc)))
    emit(event, user_id=user_id, **details)

