"""One short autopilot run, for GitHub Actions: python -m app.daily

The logs there are public, so this prints no company names, addresses or error details.
"""

import logging
import sys
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.db import get_engine
from app.services import autopilot, mailer

STEPS = 3  # search, then the plan email, then one application


def main() -> int:
    logging.disable(logging.CRITICAL)
    try:
        if "test" in sys.argv[1:]:
            mailer.send_note("JobPilot test from GitHub", "This email came from GitHub Actions. Sending works.")
            print("Test email sent")
            return 0
        with Session(get_engine()) as session:
            for _ in range(STEPS):
                autopilot.tick(session, datetime.now(UTC))
            print(f"Done. Sent in the last 24 hours: {mailer.sent_today(session)}. Waiting: {len(autopilot.queue(session))}")
        return 0
    except mailer.SetupError as e:
        print(f"Could not send: {e}")
    except Exception as e:
        print(f"Failed: {type(e).__name__}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
