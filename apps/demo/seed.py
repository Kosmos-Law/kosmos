"""The demo's made-up law firm: Ashby & Rowe, three people, a few dozen
matters at every stage, and enough tasks, hearings, time, invoices, trust
money and intakes around today's date that each page has something on it.

Everything is invented, and built the same way on every run (the random
choices are seeded), but placed relative to the day it is built:
`manage.py demo_build` runs nightly so "today" stays today. No file is
written: there are no documents, logos or stored PDFs in the seed.
"""

import random
from datetime import time, timedelta
from decimal import Decimal

from django.utils import timezone

from apps.demo import DEMO_USER_EMAIL

MATTERS = [
    # name, practice area, status, work status, forum, case number
    (
        "Abernathy v. Lakeshore Transit",
        "Personal Injury",
        "Open",
        "Preparing for deposition",
        "Superior Court",
        "25CV004417",
    ),
    (
        "Alvarez v. Northgate Logistics",
        "Employment",
        "Open",
        "Discovery responses due",
        "Superior Court",
        "26CV010932",
    ),
    (
        "Bexley Commons HOA",
        "HOA",
        "Open",
        "Assessment dispute: demand letter out",
        None,
        None,
    ),
    (
        "Bhatt v. Summit Ridge Builders",
        "Construction",
        "Open",
        "Waiting on ruling on motion to compel",
        "State Court",
        "26-A-02291-4",
    ),
    (
        "Calloway Employment Agreement",
        "Employment",
        "Pending",
        "Awaiting signed fee agreement",
        None,
        None,
    ),
    (
        "Castellano v. Pinewood Medical",
        "Personal Injury",
        "Open",
        "Mediation scheduled",
        "Superior Court",
        "25CV018846",
    ),
    (
        "Delacroix Probate",
        "Probate",
        "Open",
        "Inventory due to the court",
        "Probate Court",
        "26PR00381",
    ),
    ("Dunmore Family Trust", "Probate", "Open", "Drafting trust amendment", None, None),
    (
        "Eastbrook Bakery Lease Renewal",
        "Commercial",
        "Open",
        "Landlord's redline under review",
        None,
        None,
    ),
    (
        "Ellison v. Harbor Point Insurance",
        "Commercial",
        "Open",
        "Motion for summary judgment filed",
        "Superior Court",
        "26CV007315",
    ),
    (
        "Estate of Margaret Whitlock",
        "Probate",
        "Open",
        "Waiting on letters testamentary",
        "Probate Court",
        "26PR00112",
    ),
    (
        "Fairweather v. Tri-County Paving",
        "Construction",
        "Open",
        "Reviewing document production",
        "State Court",
        "26-A-06140-2",
    ),
    (
        "Garrity v. Bluestone Property",
        "LLT-T",
        "Open",
        "Settlement negotiations",
        "Magistrate Court",
        "26M-11873",
    ),
    (
        "Greenfield Dental Dissolution",
        "Commercial",
        "Open",
        "Drafting separation agreement",
        None,
        None,
    ),
    (
        "Hadley v. Ironwood Freight",
        "Personal Injury",
        "Open",
        "Trial preparation",
        "Superior Court",
        "24CV022051",
    ),
    (
        "Imani v. Crestview Auto Sales",
        "Fraud",
        "Open",
        "Drafting complaint",
        None,
        None,
    ),
    (
        "Kessler v. Marlowe Construction",
        "Construction",
        "Open",
        "Expert report due",
        "Superior Court",
        "25CV015570",
    ),
    (
        "Kowalczyk Purchase of Business",
        "Purchase / Sale",
        "Open",
        "Due diligence",
        None,
        None,
    ),
    (
        "Lindqvist v. Redfern Hospitality",
        "Employment",
        "Open",
        "Appeal briefing",
        "Court of Appeals",
        "A26A0914",
    ),
    ("Lockhart Farms Easement", "Easement", "Open", "Survey ordered", None, None),
    ("Mbeki v. Stonegate Apartments", "LLT-T", "Pending", "Conflict check", None, None),
    (
        "Moreno Wage Claim",
        "Employment",
        "Open",
        "Waiting on client documents",
        None,
        None,
    ),
    (
        "Nakamura v. Falcon Ridge Roofing",
        "Construction",
        "Complete",
        "Closing letter sent",
        "State Court",
        "25-A-09982-1",
    ),
    (
        "Okafor v. Coastal Freight",
        "Personal Injury",
        "Closed",
        "Settled and disbursed",
        "Superior Court",
        "24CV008127",
    ),
    ("Osgood Estate Planning", "Probate", "Open", "Will signing scheduled", None, None),
    (
        "Santangelo Business Formation",
        "Commercial",
        "Complete",
        "Operating agreement delivered",
        None,
        None,
    ),
]
ADMIN_MATTERS = ["Firm administration", "Business development", "Continuing education"]

FIRST_NAMES = [
    "Renee",
    "Thomas",
    "Aisha",
    "Victor",
    "Hannah",
    "Luis",
    "Grace",
    "Owen",
    "Noor",
    "Walter",
    "Elena",
    "Jonah",
    "Tessa",
    "Samir",
    "Claire",
    "Andre",
    "Miriam",
    "Felix",
    "Ruth",
    "Desmond",
    "Ingrid",
    "Paolo",
    "Vera",
    "Nolan",
    "Yusuf",
    "Carmen",
]

OPPOSING = [
    ("Gerald Finch", "Finch & Abara LLP"),
    ("Monica Reyes", "Reyes Trial Group"),
    ("Stephen Auld", "Auld Whitmore PC"),
    ("Latoya Briggs", "Briggs Defense Counsel"),
    ("Daniel Mercer", "Mercer Kline LLP"),
    ("Sunita Rao", "Rao Litigation"),
]
OTHERS = [
    ("Hon. Evelyn Marsh", "Superior Court", "Court"),
    ("Hon. Peter Yoon", "State Court", "Court"),
    ("Clerk of Probate Court", "Probate Court", "Court"),
    ("Dr. Alan Whitaker", "Whitaker Orthopedics", "Other"),
    ("Brightline Court Reporting", "Brightline Court Reporting", "Other"),
    ("Karen Liu, PE", "Liu Structural Engineering", "Other"),
    ("Harold Vance", "Vance Mediation Services", "Other"),
]

TASKS = [
    "Draft responses to first interrogatories",
    "Call client about settlement offer",
    "Calendar expert disclosure deadline",
    "Review opposing party's document production",
    "Prepare deposition outline",
    "File notice of appearance",
    "Send engagement letter",
    "Request medical records",
    "Draft demand letter",
    "Confirm mediation date with all counsel",
    "Prepare exhibit list",
    "Review and approve monthly invoice",
    "Serve subpoena on records custodian",
    "Research statute of limitations question",
    "Draft proposed order",
    "Follow up on unsigned fee agreement",
    "Update client on case status",
    "Prepare witness for deposition",
    "File certificate of service",
    "Order hearing transcript",
]
TIME_ACTIONS = [
    ("Telephone conference with client regarding case status and next steps", 0.4),
    ("Draft and revise responses to interrogatories", 2.6),
    ("Review opposing party's document production", 3.2),
    ("Legal research regarding motion to compel", 1.8),
    ("Prepare for and attend hearing", 2.5),
    ("Email correspondence with opposing counsel regarding scheduling", 0.3),
    ("Draft demand letter", 1.4),
    ("Conference with client to prepare for deposition", 1.5),
    ("Review and annotate deposition transcript", 2.1),
    ("Draft motion for summary judgment", 4.5),
    ("Review file and outline strategy", 0.9),
    ("Draft settlement agreement", 2.2),
    ("Prepare exhibit binder", 1.1),
    ("Attend mediation", 5.0),
    ("Review lease and draft comments", 1.7),
]
EXPENSES = [
    ("Filing fee", "Complaint filing fee", "218.00"),
    ("Service of process", "Sheriff's service on defendant", "65.00"),
    ("Court reporter", "Deposition transcript", "742.50"),
    ("Postage", "Certified mail, return receipt", "9.35"),
    ("Records", "Medical records request", "84.20"),
    ("Mediation", "Mediator's fee, client's share", "900.00"),
]
EVENTS = [
    # description, type, location, start hour, hours long
    ("Hearing on motion to compel", "In-person", "Courtroom 4B", 9, 1),
    ("Deposition of plaintiff", "In-person", "Brightline Court Reporting", 10, 4),
    ("Client meeting", "Zoom", "", 14, 1),
    ("Mediation", "In-person", "Vance Mediation Services", 9, 6),
    ("Status conference", "Virtual", "", 11, 1),
    ("Call with opposing counsel", "Phone", "", 15, 1),
    ("Calendar call", "In-person", "Courtroom 2A", 9, 2),
    ("Will signing", "In-person", "Office", 13, 1),
    ("Expert consultation", "Zoom", "", 16, 1),
    ("Pretrial conference", "In-person", "Courtroom 4B", 10, 1),
]
INTAKES = [
    # name, status, channel, practice area, value, summary
    (
        "Marguerite Feld",
        "Open",
        "Internet",
        "LLT-T",
        12000,
        "Landlord kept the security deposit after move-out and will not return calls.",
    ),
    (
        "Dev Raman",
        "Open",
        "Attorney - External",
        "Employment",
        85000,
        "Terminated two weeks after reporting a safety violation. Has the emails.",
    ),
    (
        "Pinecrest Cabinetry LLC",
        "Pending",
        "Agent",
        "Commercial",
        46000,
        "Supplier shipped nonconforming goods and is demanding payment in full.",
    ),
    (
        "Louisa Hart",
        "Accepted",
        "Internet",
        "Probate",
        0,
        "Named executor of her aunt's estate; needs to open probate.",
    ),
    (
        "Carl Odum",
        "Referred Out",
        "Other",
        "General",
        0,
        "Criminal matter. Referred to defense counsel.",
    ),
    (
        "Beatriz Solano",
        "Open",
        "Internet",
        "Personal Injury",
        60000,
        "Rear-ended on the interstate in March; the insurer has made a low offer.",
    ),
    (
        "Three Rivers Co-op",
        "Unresponsive",
        "Agent",
        "Easement",
        0,
        "Dispute with a neighbor over a shared drive. No reply to two messages.",
    ),
    (
        "Tobias Lund",
        "Client Declined",
        "Attorney - Internal",
        "Construction",
        30000,
        "Contractor abandoned a remodel. Decided not to pursue it.",
    ),
]


def _workday(day, step):
    """The nearest working day at or after (step 1) or before (step -1)."""
    while day.weekday() > 4:
        day += timedelta(days=step)
    return day


def seed():
    from apps.accounts.models import CustomUser
    from apps.activity.expenses.models import ExpenseEntry
    from apps.activity.time.models import TimeEntry
    from apps.calendar.models import Event
    from apps.contacts.models import Contact
    from apps.intakes.models import Intake, Note
    from apps.invoicing.applications.models import PaymentApplication
    from apps.invoicing.invoices.models import Invoice
    from apps.invoicing.payments.models import Payment
    from apps.matters.models import Group, Matter, PracticeArea, Relationship, Role
    from apps.matters.proceedings.models import Proceeding
    from apps.settings.models import Firm
    from apps.tasks.models import Task
    from apps.trust.models import Transaction
    from utils.middleware import set_current_user

    rng = random.Random(7)
    today = timezone.localdate()

    firm = Firm.objects.first() or Firm()
    firm.name = "Ashby & Rowe LLP"
    firm.address_line_1 = "400 Meridian Street"
    firm.address_line_2 = "Suite 210"
    firm.city, firm.state, firm.zip_code = "Fairhaven", "GA", "30000"
    firm.phone = "(555) 010-0142"
    firm.email = "office@ashbyrowe.example"
    firm.billing_email = "billing@ashbyrowe.example"
    # The case builder is made of documents, and the demo takes no
    # uploads, so it would be an empty room.
    firm.case_file_enabled = False
    firm.save()

    def person(name, email, initials, title, rate, attorney, admin=False):
        user = CustomUser(
            username=name,
            first_name=name.split()[0],
            last_name=name.split()[-1],
            email=email,
            initials=initials,
            title=title,
            user_rate=rate,
            is_attorney=attorney,
            role="ADMIN" if admin else "USER",
            perm_all_matters=True,
            perm_financial=True,
            perm_intakes=True,
            perm_reports=True,
            last_dash_check=today,
            digest_enabled=False,
        )
        user.set_unusable_password()
        user.save()
        return user

    dana = person("Dana Ashby", DEMO_USER_EMAIL, "DA", "Partner", 350, True, admin=True)
    marcus = person(
        "Marcus Rowe", "marcus@ashbyrowe.example", "MR", "Partner", 325, True
    )
    priya = person(
        "Priya Nair", "priya@ashbyrowe.example", "PN", "Paralegal", 150, False
    )
    people = [dana, marcus, priya]
    set_current_user(dana)

    areas = {}
    for _, area, *_ in MATTERS:
        areas[area], _ = PracticeArea.objects.get_or_create(name=area)
    for *_, area, _, _ in INTAKES:
        areas[area], _ = PracticeArea.objects.get_or_create(name=area)

    def contact(name, company="", n=0):
        slug = "".join(c for c in name.lower() if c.isalnum())[:18]
        return Contact.objects.create(
            user=dana,
            name=name,
            company=company,
            phone1=f"(555) 01{n % 10}-{1000 + (n * 37) % 9000:04d}",
            phone1_label="Mobile" if not company else "Office",
            email=f"{slug}@example.com",
            address=f"{100 + n * 13} {rng.choice(['Oak', 'Birch', 'Laurel', 'Chestnut', 'Mill'])} "
            f"{rng.choice(['Street', 'Avenue', 'Road'])}, Fairhaven, GA 30000",
        )

    counsel = [contact(name, company, i) for i, (name, company) in enumerate(OPPOSING)]
    others = [
        (contact(name, company, 20 + i), group)
        for i, (name, company, group) in enumerate(OTHERS)
    ]
    groups = {group.name: group for group in Group.objects.filter(matter__isnull=True)}
    counsel_role, _ = Role.objects.get_or_create(name="Opposing Counsel")
    judge_role, _ = Role.objects.get_or_create(name="Judge")
    expert_role, _ = Role.objects.get_or_create(name="Expert")

    def client_for(matter_name, n):
        """The client named in the matter: the person before "v.", or the
        organisation the matter is named for."""
        if " v. " in matter_name:
            surname = matter_name.split(" v. ")[0]
            return contact(f"{FIRST_NAMES[n % len(FIRST_NAMES)]} {surname}", n=40 + n)
        words = matter_name.split()
        if words[0] in ("Estate",):
            return contact(f"{FIRST_NAMES[n % len(FIRST_NAMES)]} Whitlock", n=40 + n)
        org = len(words) > 2 and words[1] in (
            "Commons",
            "Family",
            "Bakery",
            "Dental",
            "Farms",
        )
        if org:
            name = " ".join(words[:2])
            return contact(
                f"{FIRST_NAMES[n % len(FIRST_NAMES)]} {FIRST_NAMES[(n + 9) % len(FIRST_NAMES)][0]}. Marsh",
                name,
                40 + n,
            )
        return contact(f"{FIRST_NAMES[n % len(FIRST_NAMES)]} {words[0]}", n=40 + n)

    matters = []
    for n, (name, area, status, work, forum, number) in enumerate(MATTERS):
        started = today - timedelta(days=rng.randint(40, 520))
        lead = dana if n % 3 else marcus
        matter = Matter.objects.create(
            user=lead,
            name=name,
            description=f"{area} matter",
            status=status,
            work_status=work,
            date_start=started,
            practice_area=areas[area],
            client=client_for(name, n),
            jurisdiction="Georgia",
            billing_type="FLAT_FEE"
            if name in ("Osgood Estate Planning", "Santangelo Business Formation")
            else "HOURLY",
            flat_fee_amount=Decimal("2500.00")
            if name in ("Osgood Estate Planning", "Santangelo Business Formation")
            else None,
        )
        matter.members.add(lead, priya)
        if forum:
            Proceeding.objects.create(
                user=lead,
                matter=matter,
                date_filed=started + timedelta(days=rng.randint(10, 35)),
                forum=forum,
                case_number=number,
                status="Concluded" if status in Matter.INACTIVE_STATUSES else "Ongoing",
                primary=True,
            )
            Relationship.objects.create(
                matter=matter,
                contact=counsel[n % len(counsel)],
                role=counsel_role,
                group=groups["Adversary"],
            )
            if n % 2 == 0:
                judge = others[n % 2][0]
                Relationship.objects.create(
                    matter=matter, contact=judge, role=judge_role, group=groups["Court"]
                )
        if area in ("Personal Injury", "Construction"):
            Relationship.objects.create(
                matter=matter,
                contact=others[3 + n % 3][0],
                role=expert_role,
                group=groups["Other"],
            )
        matters.append(matter)
    for name in ADMIN_MATTERS:
        Matter.objects.create(
            user=dana,
            name=name,
            status="Open",
            date_start=today - timedelta(days=900),
            billable=False,
        )

    active = [m for m in matters if m.status == "Open"]
    hourly = [m for m in active if m.billing_type == "HOURLY"]

    # Tasks: a few overdue, some today, most ahead, and a tail of done ones.
    for n in range(44):
        matter = active[n % len(active)]
        description = TASKS[n % len(TASKS)]
        done = n % 4 == 3
        due = _workday(
            today
            + timedelta(
                days=rng.choice([-6, -3, -1, 0, 0, 1, 2, 3, 5, 7, 9, 12, 16, 21])
            ),
            1,
        )
        Task.objects.create(
            user=people[n % 3],
            assigned_by=dana if n % 3 else None,
            matter=matter,
            description=description,
            date_due=due - timedelta(days=14) if done else due,
            date_completed=_workday(due - timedelta(days=15), -1) if done else None,
            status="Complete" if done else "Pending",
            importance=rng.choice([4, 4, 4, 5, 5, 6, 3]),
        )

    # The calendar: the week behind and the four ahead.
    for n in range(34):
        description, kind, location, hour, length = EVENTS[n % len(EVENTS)]
        matter = active[(n * 5) % len(active)]
        day = _workday(today + timedelta(days=n - 6), 1)
        Event.objects.create(
            user=people[n % 2],
            matter=matter,
            date=day,
            start_time=time(hour, 0 if n % 3 else 30),
            end_time=time(min(hour + length, 18), 0 if n % 3 else 30),
            party=matter.client.name,
            description=description,
            event_type=kind,
            location=location,
        )

    # Time and expenses over the last three months.
    for n in range(260):
        matter = hourly[(n * 7) % len(hourly)]
        who = people[rng.choice([0, 0, 1, 1, 2])]
        actions, hours = TIME_ACTIONS[n % len(TIME_ACTIONS)]
        TimeEntry.objects.create(
            matter=matter,
            user=who,
            date=_workday(today - timedelta(days=rng.randint(0, 95)), -1),
            actions=actions,
            hours=Decimal(str(round(hours * rng.uniform(0.6, 1.3), 1)))
            or Decimal("0.1"),
            rate=who.user_rate,
        )
    for n in range(24):
        matter = hourly[(n * 3) % len(hourly)]
        category, description, amount = EXPENSES[n % len(EXPENSES)]
        ExpenseEntry.objects.create(
            matter=matter,
            user=priya,
            date=_workday(today - timedelta(days=rng.randint(0, 95)), -1),
            category=category,
            description=description,
            amount=Decimal(amount),
        )

    # Invoices. A draft gathers the matter's unbilled entries up to its
    # cut-off when it is saved (Invoice.save), so each is made a draft and
    # then moved on. Two months ago: paid. Last month: sent, some paid
    # from trust. This month's are left in draft, with time still unbilled.
    first_of_month = today.replace(day=1)
    last_month_end = first_of_month - timedelta(days=1)
    prior_month_end = last_month_end.replace(day=1) - timedelta(days=1)
    for n, matter in enumerate(hourly):
        for cutoff, status in ((prior_month_end, "PAID"), (last_month_end, "SENT")):
            invoice = Invoice.objects.create(
                matter=matter,
                date_limit=cutoff,
                date_issued=cutoff + timedelta(days=3),
                status="DRAFT",
            )
            if not invoice.timeentry_set.exists():
                invoice.delete()
                continue
            invoice.status = status
            invoice.date_sent = timezone.now() - timedelta(
                days=(today - cutoff).days - 3
            )
            invoice.save()
            total = Decimal(invoice.value["final_total"]).quantize(Decimal("0.01"))
            if status == "PAID" and total:
                from_trust = n % 4 == 0
                if from_trust:
                    Transaction.objects.create(
                        contact=matter.client,
                        date=cutoff - timedelta(days=20),
                        type="Deposit",
                        method="Check",
                        description="Retainer",
                        amount=total + Decimal("1500.00"),
                        confirmed=True,
                    )
                    Transaction.objects.create(
                        contact=matter.client,
                        date=cutoff + timedelta(days=6),
                        type="Withdrawal",
                        method="Transfer",
                        description=f"Invoice {invoice.pk}",
                        amount=total,
                        confirmed=True,
                    )
                payment = Payment.objects.create(
                    matter=matter,
                    date=cutoff + timedelta(days=rng.randint(6, 20)),
                    amount=total,
                    payment_method="TRUST"
                    if from_trust
                    else rng.choice(["CHECK", "CARD", "ACH"]),
                    detail="",
                )
                PaymentApplication.objects.create(
                    payment=payment, invoice=invoice, amount_applied=total
                )
        if n % 3 == 0:
            Invoice.objects.create(
                matter=matter, date_limit=today, date_issued=today, status="DRAFT"
            )
    for matter in hourly[1:6]:
        Transaction.objects.create(
            contact=matter.client,
            date=today - timedelta(days=rng.randint(8, 70)),
            type="Deposit",
            method=rng.choice(["Check", "ACH", "Wire"]),
            description="Retainer",
            amount=Decimal(rng.choice(["2500.00", "5000.00", "7500.00"])),
            confirmed=True,
        )

    # Intakes, newest first, each with the note of the first call.
    for n, (name, status, channel, area, value, summary) in enumerate(INTAKES):
        day = _workday(today - timedelta(days=n * 3 + 1), -1)
        intake = Intake.objects.create(
            name=name,
            date=day,
            status=status,
            channel=channel,
            practice_area=areas[area],
            value=value or None,
            phone=f"(555) 01{n}-{2200 + n * 91:04d}",
            email=f"{''.join(c for c in name.lower() if c.isalnum())[:16]}@example.com",
            importance=4 + (n % 3 == 0),
        )
        Note.objects.create(
            user=priya,
            intake=intake,
            date=day,
            time=time(10 + n % 6, 15),
            type="Call In",
            details=summary,
        )
        if status in ("Accepted", "Pending"):
            Note.objects.create(
                user=dana,
                intake=intake,
                date=day + timedelta(days=1),
                time=time(9, 40),
                type="Comment",
                details="Conflict check clear. Sending the fee agreement.",
            )

    set_current_user(None)
