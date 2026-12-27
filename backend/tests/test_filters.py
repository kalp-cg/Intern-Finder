import pytest

from app.services.filters import evaluate, find_stipend, role_type


def check(title="Backend Intern", location="Remote - India", description="Build APIs.", **kw):
    return evaluate(title, location, description, min_stipend=15000, **kw)


@pytest.mark.parametrize("title,role", [
    ("Full Stack Intern", "fullstack"), ("Full-Stack Developer Internship", "fullstack"),
    ("AI Engineer Intern", "ai"), ("Machine Learning Intern", "ai"), ("Backend Engineering Intern", "backend"),
    ("Back-end Intern", "backend"), ("Software Engineer Intern", "software"), ("SDE Intern", "software"),
    ("Marketing Intern", None), ("Product Management Intern", None), ("Frontend Intern", None),
    ("AI Content Writer Intern", None), ("Talent Acquisition Intern", None), ("Hardware Engineer Intern", None),
])
def test_role(title, role):
    assert role_type(title) == role


@pytest.mark.parametrize("title,reason", [
    ("Senior Backend Engineer", "Senior"), ("Staff Software Engineer", "Senior"),
    ("Backend Engineer", "Not an internship"), ("Internal Tools Backend Engineer", "Not an internship"),
    ("Marketing Intern", "Role is not"),
])
def test_rejects_titles(title, reason):
    v = check(title)
    assert not v.ok and v.reason.startswith(reason)


@pytest.mark.parametrize("location,remote", [
    ("Ahmedabad", None), ("Gandhinagar, Gujarat", None), ("Hybrid - Ahmedabad", None), ("Remote - India", None),
    ("India (Remote)", None), ("Remote, Worldwide", None), ("Remote - APAC", None), ("Bengaluru", True),
    ("Bengaluru; Ahmedabad", None), ("Remote - US; Remote - India", None), ("Anywhere", True),
])
def test_good_locations(location, remote):
    v = check(location=location, remote=remote)
    assert v.ok and not v.flags, v


@pytest.mark.parametrize("location,remote", [
    ("Bengaluru", None), ("Bangalore, India", False), ("San Francisco", None), ("Remote - US", None),
    ("Remote, Netherlands", None), ("London", True), ("Hybrid - Mumbai", None), ("Hybrid Remote, Pune", True),
])
def test_bad_locations(location, remote):
    assert not check(location=location, remote=remote).ok


@pytest.mark.parametrize("location", ["Remote", "Fully Remote", ""])
def test_unclear_location_is_kept_and_flagged(location):
    v = check(location=location)
    assert v.ok and v.flags[0].startswith("Check location")


@pytest.mark.parametrize("text", [
    "This is an unpaid internship.", "There is no stipend for this role.", "Stipend: Nil", "Stipend: 0", "A volunteer position."])
def test_rejects_unpaid(text):
    assert check(description=text).reason.startswith("Unpaid")


@pytest.mark.parametrize("text", [
    "We offer unpaid leave.", "Unpaid time off is available.", "Stipend: 20,000 per month", "No salary cap."])
def test_not_unpaid(text):
    assert check(description=text).ok


@pytest.mark.parametrize("text", [
    "Pay a registration fee of Rs 999 to join.", "A refundable security deposit is required.", "Training fees: 5000"])
def test_rejects_fee(text):
    assert check(description=text).reason.startswith("Asks for a fee")


@pytest.mark.parametrize("text", [
    "We never charge an application fee.", "There is no registration fee.",
    "Beware of scams that ask for a security deposit.", "We don't take any training fee."])
def test_fee_warnings_are_fine(text):
    assert check(description=text).ok


def test_real_fee_next_to_a_warning_is_still_rejected():
    assert not check(description="Beware of scams. Pay a registration fee of Rs 500.").ok


@pytest.mark.parametrize("text", [
    "You must be authorized to work in the United States.", "Must have the right to work in the UK.",
    "Must be based in the US.", "US citizenship required.", "Requires a valid work permit for Germany."])
def test_rejects_foreign_work_permission(text):
    assert check(description=text).reason.startswith("Needs work permission")


def test_indian_work_permission_is_fine():
    assert check(description="Must be authorized to work in India. Our customers are in the US.").ok


@pytest.mark.parametrize("text,low,high", [
    ("Stipend: ₹15,000 - ₹20,000 per month", 15000, 20000), ("INR 25000/month", 25000, 25000),
    ("Rs. 10,000 pm", 10000, 10000), ("15k-20k per month", 15000, 20000), ("CTC 6 LPA", 50000, 50000),
    ("Salary 3-6 LPA", 25000, 50000), ("₹6 lakh per annum", 50000, 50000), ("Stipend of Rs 18,000", 18000, 18000),
])
def test_reads_stipend(text, low, high):
    assert find_stipend(text)[:2] == (low, high)


@pytest.mark.parametrize("text", [
    "We raised ₹500 crore.", "Serving 10,000 users per month", "$30 per hour", "Paid internship", "Founded in 2019."])
def test_does_not_invent_stipend(text):
    assert find_stipend(text) is None


def test_stipend_rule():
    assert check(description="Stipend: ₹10,000 per month").reason.startswith("Stipend is below")
    assert check(description="Stipend: ₹15,000 per month").ok
    assert check(description="Stipend: ₹10,000 - ₹20,000 per month").flags == ["Stipend range starts below INR 15,000"]
    unknown = check(description="Great team.")
    assert unknown.ok and unknown.stipend_inr is None


@pytest.mark.parametrize("text,ok", [
    ("This position is fully remote and can be based anywhere in the U.S.", False),
    ("Work from anywhere in the United States.", False),
    ("Work from anywhere in the world.", True), ("You can be based anywhere in India.", True)])
def test_remote_only_inside_one_country(text, ok):
    assert check(location="Remote", description=text).ok is ok
