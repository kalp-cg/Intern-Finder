"""Puts config/resume.pdf in the database, so GitHub Actions can attach it: python -m app.save_resume"""

import base64

from sqlalchemy.orm import Session

from app.db import get_engine
from app.models import Setting
from app.services.mailer import RESUME, RESUME_KEY

if __name__ == "__main__":
    with Session(get_engine()) as session:
        session.merge(Setting(key=RESUME_KEY, value={"pdf": base64.b64encode(RESUME.read_bytes()).decode()}))
        session.commit()
    print("Resume saved")
