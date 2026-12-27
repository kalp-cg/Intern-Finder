"""Reads email addresses that a job post or website shows in public."""

import re

EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
# People hide addresses from bots: "jobs at acme dot com", "jobs [at] acme [dot] com"
HIDDEN_EMAIL = re.compile(
    r"\b([\w.+-]+)\s*(?:\[at\]|\(at\)|\sat\s)\s*([\w-]+)\s*(?:\[dot\]|\(dot\)|\sdot\s)\s*([a-z]{2,})\b", re.I)
HIRING = re.compile(r"^(careers?|jobs?|hr|hiring|recruit\w*|talent\w*|people|interns?(hips?)?|join(us)?|work|apply)([._+-]|$)|"
                    r"[._+-](careers?|jobs|hr|hiring|recruit\w*|talent)$", re.I)
NOT_FOR_APPLICATIONS = re.compile(
    r"no-?reply|do-?not-?reply|privacy|legal|support|help|press|media|security|abuse|fraud|accommodat|accessib|billing"
    r"|sales|dpo|gdpr|compliance|unsubscribe|example|sentry|\.(png|jpe?g|gif|svg|webp)$", re.I)
BAD_CONTEXT = re.compile(r"accommodat|disabilit|fraud|scam|phishing|privacy|impersonat|suspicious|legitimate", re.I)


def in_post(text: str) -> str | None:
    """The address a job post gives for applying. Skips addresses for privacy, fraud reports and similar."""
    found = []
    for m in EMAIL.finditer(text):
        sentence = re.split(r"[\n!?]|\.\s", text[max(0, m.start() - 250):m.start()])[-1]
        if not NOT_FOR_APPLICATIONS.search(m.group(0)) and not BAD_CONTEXT.search(sentence):
            found.append(m.group(0))
    if found:
        return next((e for e in found if HIRING.match(e.split("@")[0])), found[0])
    if m := HIDDEN_EMAIL.search(text):
        return f"{m[1]}@{m[2]}.{m[3]}"
    return None
