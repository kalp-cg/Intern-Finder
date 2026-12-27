"""Prints a login link that works for 5 minutes: python -m app.login_link"""

from app.auth import make_login_link
from app.config import get_settings

if __name__ == "__main__":
    if get_settings().google_client_id:
        print("Google login is set up. Use the Log in button instead.")
    else:
        print(make_login_link())
