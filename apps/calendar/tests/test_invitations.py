"""Calendar invitations: one forwarded to the firm's calendar address is
posted as an event, assigned and put on its matter where the invitation
says enough (updated by revision, removed by cancellation),
and an event's guests outside the firm are emailed invitations whose
answers come back to the same address."""

import hashlib
import hmac
import time as clock
from datetime import date, time

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.mail import EmailMultiAlternatives
from django.test import Client
from django.urls import reverse

from apps.accounts.models import CustomUser
from apps.calendar import invitations
from apps.calendar.models import Event, EventGuest
from apps.contacts.models import Contact
from apps.matters.models import Group, Matter, Relationship, Role
from apps.settings.models import Firm

pytestmark = pytest.mark.django_db

KEY = "signing-key"
ADDRESS = "calendar@mail.example.com"


@pytest.fixture(autouse=True)
def inbound(settings):
    settings.CALENDAR_INBOUND_ADDRESS = ADDRESS
    settings.MAILGUN_WEBHOOK_SIGNING_KEY = KEY
    settings.INTAKE_INBOUND_RECIPIENT = "kosmos-intakes"
    # The webhook's rate limit counts in the cache, which the tests share:
    # these posts must not use up what the other inbound tests are allowed
    cache.clear()
    yield
    cache.clear()


def ics(body, method="REQUEST", uid="abc123@google.com"):
    return (
        "BEGIN:VCALENDAR\r\nPRODID:-//Google Inc//Google Calendar//EN\r\n"
        f"VERSION:2.0\r\nMETHOD:{method}\r\nBEGIN:VEVENT\r\n{body}\r\n"
        "DTSTAMP:20260101T000000Z\r\nORGANIZER;CN=Opposing:mailto:oc@example.org\r\n"
        f"UID:{uid}\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
    )


TIMED = ics(
    "DTSTART:20300304T140000Z\r\nDTEND:20300304T150000Z\r\nSEQUENCE:0\r\n"
    "STATUS:CONFIRMED\r\nSUMMARY:Deposition of J. Smith\r\nLOCATION:123 Main St"
)


def _signed(**fields):
    timestamp, token = str(int(clock.time())), "tok"
    signature = hmac.new(
        KEY.encode(), f"{timestamp}{token}".encode(), hashlib.sha256
    ).hexdigest()
    return {
        "timestamp": timestamp,
        "token": token,
        "signature": signature,
        "recipient": ADDRESS,
        "from": "Ollie <testuser@example.com>",
        "subject": "Fwd: Invitation: Deposition",
    } | fields


def _attachment(text=TIMED):
    return SimpleUploadedFile("invite.ics", text.encode(), content_type="text/calendar")


def _post(client, data):
    return client.post(reverse("intakes:api-inbound-email"), data)


# --- reading -----------------------------------------------------------------


def test_a_timed_invitation_is_read_in_the_firms_time():
    invitation = invitations.parse_invitation(TIMED)

    assert invitation.uid == "abc123@google.com"
    assert invitation.summary == "Deposition of J. Smith"
    assert invitation.location == "123 Main St"
    # 14:00Z on a March day before the clocks change is 9:00 AM Eastern
    assert invitation.date == date(2030, 3, 4)
    assert (invitation.start_time, invitation.end_time) == (time(9), time(10))
    assert invitation.end_date is None


def test_an_all_day_span_keeps_its_last_day():
    invitation = invitations.parse_invitation(
        ics("DTSTART;VALUE=DATE:20300304\r\nDTEND;VALUE=DATE:20300307\r\nSUMMARY:Trial")
    )

    assert invitation.date == date(2030, 3, 4)
    assert invitation.end_date == date(2030, 3, 6)
    assert invitation.start_time is None


# --- forwarded in -------------------------------------------------------------


def test_a_forwarded_invitation_becomes_its_senders_event(client, user, mailoutbox):
    response = _post(client, _signed(**{"attachment-1": _attachment()}))

    assert response.status_code == 200
    event = Event.objects.get(ical_uid="abc123@google.com")
    assert event.description == "Deposition of J. Smith"
    assert event.status == "Pending"
    assert event.user == user
    # it names nobody in the firm, so it is whoever forwarded it's
    assert list(event.assignees.all()) == [user]
    assert event.matter is None
    assert mailoutbox[-1].to == ["testuser@example.com"]
    assert mailoutbox[-1].subject == "Calendar: invitation posted"
    body = mailoutbox[-1].body
    assert "Deposition of J. Smith on Mon, Mar 4 at 9:00 AM" in body
    assert "Assigned to: Ollie." in body
    assert "No matter was set." in body
    assert "http://testserver/events/calendar/?date=2030-03-04" in body


def test_a_later_revision_updates_it_and_a_cancellation_removes_it(client, user):
    _post(client, _signed(**{"attachment-1": _attachment()}))
    moved = ics(
        "DTSTART:20300305T140000Z\r\nDTEND:20300305T160000Z\r\nSEQUENCE:1\r\n"
        "SUMMARY:Deposition of J. Smith"
    )
    _post(client, _signed(**{"attachment-1": _attachment(moved)}))

    event = Event.objects.get(ical_uid="abc123@google.com")
    assert (event.date, event.end_time) == (date(2030, 3, 5), time(11))

    cancel = ics(
        "DTSTART:20300305T140000Z\r\nSEQUENCE:2\r\nSTATUS:CANCELLED\r\nSUMMARY:x",
        method="CANCEL",
    )
    _post(client, _signed(**{"attachment-1": _attachment(cancel)}))
    assert not Event.objects.filter(ical_uid="abc123@google.com").exists()


# --- who it is assigned to, and its matter ------------------------------------


def _ics(attendees=(), summary="Deposition of J. Smith", uid="abc123@google.com"):
    lines = "".join(f"ATTENDEE;RSVP=TRUE:mailto:{a}\r\n" for a in attendees)
    return ics(
        f"DTSTART:20300304T140000Z\r\nDTEND:20300304T150000Z\r\nSEQUENCE:0\r\n"
        f"{lines}SUMMARY:{summary}",
        uid=uid,
    )


def _forward(client, text, **fields):
    _post(client, _signed(**{"attachment-1": _attachment(text)}, **fields))
    return Event.objects.get(ical_uid="abc123@google.com")


@pytest.fixture
def paralegal():
    return CustomUser.objects.create(
        username="pat", email="Pat@example.com", first_name="Pat", last_name="Lee"
    )


def _contact(email, matter, **fields):
    contact = Contact.objects.create(name=email, email=email, **fields)
    Relationship.objects.create(
        matter=matter,
        contact=contact,
        role=Role.objects.client_role(),
        group=Group.objects.client_group(),
    )
    return contact


def _matter(name, practice_area, status="Open"):
    return Matter.objects.create(name=name, status=status, practice_area=practice_area)


def test_the_attendees_are_read():
    invitation = invitations.parse_invitation(
        _ics(["Pat@Example.com", "oc@example.org", "pat@example.com"])
    )

    assert invitation.attendees == ("pat@example.com", "oc@example.org")


def test_it_is_assigned_to_the_users_it_invites(client, user, paralegal):
    """The attorney's invitation, forwarded by someone else, is the
    attorney's: the sender is assigned only when it names nobody here."""
    event = _forward(client, _ics(["pat@example.com", "oc@example.org"]))

    assert list(event.assignees.all()) == [paralegal]


def test_someone_no_longer_active_is_not_assigned(client, user, paralegal):
    paralegal.is_active = False
    paralegal.save()

    event = _forward(client, _ics(["pat@example.com"]))

    assert list(event.assignees.all()) == [user]


def test_a_matter_named_in_the_title_is_its_matter(
    client, user, practice_area, mailoutbox
):
    smith = _matter("Smith v. Jones", practice_area)
    _matter("Smith", practice_area)

    event = _forward(client, _ics(summary="Hearing, SMITH v. Jones (motion)"))

    # the longer name is the one meant, not "Smith" as well
    assert event.matter == smith
    assert "Matter: Smith v. Jones (named in the invitation's title)." in (
        mailoutbox[-1].body
    )


def test_a_name_inside_another_word_is_not_the_matter(client, user, practice_area):
    _matter("Smith", practice_area)

    event = _forward(client, _ics(summary="Meet the blacksmiths"))

    assert event.matter is None


def test_two_matters_in_the_title_are_offered_not_chosen(
    client, user, practice_area, mailoutbox
):
    _matter("Smith", practice_area)
    _matter("Jones", practice_area)

    event = _forward(client, _ics(summary="Smith and Jones call"))

    assert event.matter is None
    assert "It may belong on: Jones; Smith." in mailoutbox[-1].body


def test_the_matter_the_sender_wrote_wins(client, user, practice_area, mailoutbox):
    _matter("Smith", practice_area)
    jones = _matter("Jones", practice_area)

    event = _forward(
        client,
        _ics(summary="Smith call"),
        **{"stripped-text": "\n matter: jones \n\nSent from my phone"},
    )

    assert event.matter == jones
    assert "Matter: Jones (as you wrote)." in mailoutbox[-1].body


def test_a_first_line_that_only_mentions_a_matter_states_nothing(
    client, user, practice_area
):
    """An untouched forward's first line is the mail program's or the
    organizer's name, so only a line that is the name alone counts."""
    _matter("Smith", practice_area)

    event = _forward(
        client,
        _ics(summary="Call"),
        **{"body-plain": "From: John Smith <oc@example.org>\nSubject: Call"},
    )

    assert event.matter is None


def test_a_contact_on_one_matter_files_it(client, user, practice_area, mailoutbox):
    smith = _matter("Smith", practice_area)
    _contact("client@example.net", smith)

    event = _forward(client, _ics(["client@example.net"], summary="Call"))

    assert event.matter == smith
    assert "Matter: Smith (from the people invited)." in mailoutbox[-1].body


def test_the_matter_with_more_of_the_people_is_chosen(client, user, practice_area):
    """Opposing counsel is on several matters; the client, who is on one,
    says which."""
    smith, jones = _matter("Smith", practice_area), _matter("Jones", practice_area)
    _contact("oc@example.org", smith)
    Relationship.objects.create(
        matter=jones,
        contact=Contact.objects.get(email="oc@example.org"),
        role=Role.objects.client_role(),
        group=Group.objects.client_group(),
    )
    _contact("client@example.net", jones)

    # oc@example.org is the organizer of every test invitation
    event = _forward(client, _ics(["client@example.net"], summary="Call"))

    assert event.matter == jones


def test_people_on_several_matters_alike_are_offered(
    client, user, practice_area, mailoutbox
):
    smith, jones = _matter("Smith", practice_area), _matter("Jones", practice_area)
    _contact("oc@example.org", smith)
    _contact("oc@example.org", jones)

    event = _forward(client, _ics(summary="Call"))

    assert event.matter is None
    assert "It may belong on: Jones; Smith." in mailoutbox[-1].body


def test_a_closed_matter_is_not_chosen(client, user, practice_area):
    _matter("Smith", practice_area, status="Closed")

    event = _forward(client, _ics(summary="Smith call"))

    assert event.matter is None


def test_a_matter_the_sender_may_not_see_is_neither_chosen_nor_named(
    user, practice_area, mailoutbox
):
    user.perm_all_matters = False
    user.save()
    _matter("Smith", practice_area)

    # posted as Mailgun does, signed in as nobody
    event = _forward(Client(), _ics(summary="Smith call"))

    assert event.matter is None
    assert "No matter was set.\n" in mailoutbox[-1].body
    assert "may belong" not in mailoutbox[-1].body


def test_a_revision_leaves_the_matter_and_assignees_as_set(
    client, user, paralegal, practice_area
):
    smith, jones = _matter("Smith", practice_area), _matter("Jones", practice_area)
    event = _forward(client, _ics(summary="Smith call"))
    assert event.matter == smith
    event.matter = jones
    event.save()
    event.assignees.set([paralegal])

    moved = ics(
        "DTSTART:20300305T140000Z\r\nDTEND:20300305T150000Z\r\nSEQUENCE:1\r\n"
        "SUMMARY:Smith call"
    )
    event = _forward(client, moved)

    assert event.date == date(2030, 3, 5)
    assert event.matter == jones
    assert list(event.assignees.all()) == [paralegal]


def test_a_stranger_cannot_post_to_the_calendar(client, user, mailoutbox):
    response = _post(
        client,
        _signed(**{"attachment-1": _attachment(), "from": "spam@example.net"}),
    )

    assert response.status_code == 200
    assert not Event.objects.exists()
    assert mailoutbox == []


def test_an_unsigned_post_is_refused(client, user):
    data = _signed(**{"attachment-1": _attachment()}) | {"signature": "nope"}

    assert _post(client, data).status_code == 403
    assert not Event.objects.exists()


def test_a_message_without_an_invitation_says_so(client, user, mailoutbox):
    _post(client, _signed(**{"body-plain": "See you there"}))

    assert not Event.objects.exists()
    assert mailoutbox[-1].subject == "Calendar: invitation not posted"


def test_an_invitation_forwarded_as_an_attachment_is_read(client, user, mailoutbox):
    # Outlook and Teams carry the calendar only as an alternative to the
    # text, which an inline forward drops; forwarded as an attachment, the
    # whole message arrives as one file with the calendar inside it
    original = EmailMultiAlternatives("Introductory Call", "Join us.", "oc@example.org")
    original.attach_alternative(TIMED, "text/calendar; method=REQUEST")
    attached = SimpleUploadedFile(
        "Introductory Call.eml",
        original.message().as_bytes(),
        content_type="message/rfc822",
    )

    _post(client, _signed(**{"attachment-1": attached}))

    assert Event.objects.filter(ical_uid="abc123@google.com").exists()
    assert mailoutbox[-1].subject == "Calendar: invitation posted"


def test_an_attached_message_with_an_encoded_calendar_and_no_name_is_read(client, user):
    original = EmailMultiAlternatives("Introductory Call", "Join us.", "oc@example.org")
    original.attach("meeting.ics", TIMED.encode(), "application/ics")
    raw = original.message().as_string()
    assert "BEGIN:VCALENDAR" not in raw  # base64, so not found as plain text

    _post(client, _signed(**{"attachment-1": raw}))

    assert Event.objects.filter(ical_uid="abc123@google.com").exists()


def test_with_no_calendar_address_the_mail_is_not_the_calendars(client, user, settings):
    settings.CALENDAR_INBOUND_ADDRESS = ""
    _post(client, _signed(**{"attachment-1": _attachment()}))

    assert not Event.objects.exists()


# --- guests -----------------------------------------------------------------


@pytest.fixture
def firm_event(user):
    return Event.objects.create(
        user=user,
        description="Mediation",
        date=date(2030, 3, 4),
        start_time=time(9),
        end_time=time(10),
        status="Pending",
    )


def _invite(client, event, email, name=""):
    return client.post(
        reverse("calendar:guest-add", args=[event.id]),
        {"email": email, "name": name},
        HTTP_HX_REQUEST="true",
    )


def test_a_guest_is_emailed_an_invitation(client, user, firm_event, mailoutbox):
    response = _invite(client, firm_event, "Ann@Example.org", "Ann Lee")

    assert response.status_code == 200
    guest = EventGuest.objects.get(event=firm_event)
    assert (guest.email, guest.name, guest.invited_by) == (
        "ann@example.org",
        "Ann Lee",
        user,
    )
    message = mailoutbox[-1]
    assert message.to == ["ann@example.org"]
    assert message.reply_to == [ADDRESS]
    assert message.subject == "Invitation: Mediation"
    text = message.alternatives[0][0]
    assert "METHOD:REQUEST" in text
    assert f"mailto:{ADDRESS}" in text
    assert "mailto:ann@example.org" in text


def test_someone_in_the_firm_is_pointed_to_the_assignees(
    client, user, firm_event, mailoutbox
):
    CustomUser.objects.create(
        username="pat", first_name="Pat", last_name="Doe", email="pat@example.com"
    )
    response = _invite(client, firm_event, "PAT@example.com")

    assert b"Pat Doe is in the firm. Add them as an assignee instead" in (
        response.content
    )
    assert not EventGuest.objects.exists()
    assert mailoutbox == []


def test_an_address_on_the_firms_own_domain_is_refused(client, firm_event):
    Firm.objects.create(name="Craig Legal", email="office@craiglegal.law")

    response = _invite(client, firm_event, "front.desk@craiglegal.law")

    assert b"is in the firm" in response.content
    assert not EventGuest.objects.exists()


def test_a_public_mail_domain_is_not_the_firms(client, firm_event):
    Firm.objects.create(name="Solo", email="solo.lawyer@gmail.com")

    _invite(client, firm_event, "client@gmail.com")

    assert EventGuest.objects.filter(email="client@gmail.com").exists()


def test_without_a_calendar_address_there_is_no_inviting(
    client, firm_event, settings, mailoutbox
):
    settings.CALENDAR_INBOUND_ADDRESS = ""
    response = _invite(client, firm_event, "ann@example.org")

    assert b"Inviting guests is not set up" in response.content
    assert not EventGuest.objects.exists()


def test_a_change_goes_out_again_and_a_delete_cancels(
    client, user, firm_event, mailoutbox
):
    _invite(client, firm_event, "ann@example.org")
    client.post(
        reverse("calendar:edit", args=[firm_event.id]),
        {
            "description": "Mediation",
            "date": "2030-03-05",
            "start_time": "09:00",
            "end_time": "10:00",
            "status": "Pending",
        },
        HTTP_HX_REQUEST="true",
    )
    assert mailoutbox[-1].subject == "Updated invitation: Mediation"
    assert "SEQUENCE:1" in mailoutbox[-1].alternatives[0][0]

    client.delete(
        reverse("calendar:delete", args=[firm_event.id]), HTTP_HX_REQUEST="true"
    )
    assert mailoutbox[-1].subject == "Cancelled: Mediation"
    assert "METHOD:CANCEL" in mailoutbox[-1].alternatives[0][0]


def test_a_guests_answer_is_recorded_and_the_inviter_told(
    client, user, firm_event, mailoutbox
):
    _invite(client, firm_event, "ann@example.org", "Ann Lee")
    firm_event.refresh_from_db()
    reply = (
        "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nMETHOD:REPLY\r\nBEGIN:VEVENT\r\n"
        f"UID:{firm_event.invite_uid}\r\nSEQUENCE:0\r\n"
        "DTSTAMP:20260101T000000Z\r\n"
        "ATTENDEE;PARTSTAT=ACCEPTED:mailto:ann@example.org\r\n"
        "END:VEVENT\r\nEND:VCALENDAR\r\n"
    )
    # the answer comes from the guest, not from a firm user
    _post(
        client,
        _signed(**{"attachment-1": _attachment(reply), "from": "ann@example.org"}),
    )

    guest = EventGuest.objects.get(event=firm_event)
    assert guest.status == "accepted"
    assert mailoutbox[-1].to == ["testuser@example.com"]
    assert mailoutbox[-1].subject == "Calendar: Ann Lee accepted your invitation"
