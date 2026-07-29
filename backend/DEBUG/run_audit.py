from database import SessionLocal
from audit_service import perform_audit

db = SessionLocal()
perform_audit(db)
db.close()