"""Which matter a forwarded invitation belongs on.

An invitation says nothing of matters, so the matter is worked out from
what it does say, by rules that either point to one matter or abstain.
Nothing here guesses: when no rule settles it the event is posted with
no matter, and the matters the rules came near are named to the person
who forwarded it. The rules, in the order they are tried:

1. Stated: the first line the forwarder typed above the invitation is a
   matter's name, and nothing else.
2. Title: the invitation's title holds a matter's name.
3. People: its organizer and attendees are contacts, and one matter has
   more of them than any other.

Only the matters the forwarder may put an event on are looked at
(apps.calendar.access.matters_for_events): the ones still being worked
that they may see. So no rule files an event where its sender cannot
follow it, and no matter is named to someone who may not know of it.
"""

import re
from dataclasses import dataclass, field

from django.db.models import Q

from apps.calendar.access import matters_for_events
from apps.contacts.models import Contact

STATED = "stated"
TITLE = "title"
PEOPLE = "people"

# A matter's name shorter than this is too likely to stand in a title by
# chance ("A", "Re")
SHORTEST_NAME = 3
MOST_CANDIDATES = 5
# An invitation to a great many people says little about any of them
MOST_ADDRESSES = 50
PREFIX = re.compile(r"^(matter|re)\s*[:\-]\s*", re.IGNORECASE)


@dataclass
class Filing:
    """The matter found and the rule that found it, or no matter and the
    ones it may be."""

    matter: object = None
    rule: str = ""
    candidates: list = field(default_factory=list)


def _plain(text):
    """Text for comparing: one case, its runs of spaces single."""
    return " ".join((text or "").split()).casefold()


def first_line(text):
    """The first line with anything on it."""
    for line in (text or "").splitlines():
        if line.strip():
            return line.strip()
    return ""


def stated(line, matters):
    """The matters whose name is the whole line: "Smith v. Jones", or
    "Matter: Smith v. Jones". The whole line, because an untouched
    forward's first line is the mail program's, or the sender's name."""
    wanted = _plain(PREFIX.sub("", line.strip()).rstrip(".:"))
    if not wanted:
        return []
    return [m for m in matters if _plain(m.name).rstrip(".:") == wanted]


def named_in(text, matters):
    """The matters whose name stands in the text as whole words. A name
    that is part of a longer one also found is left out: "Smith v. Jones"
    in the title is that matter, not "Smith" as well."""
    text = _plain(text)
    found = []
    for matter in matters:
        name = _plain(matter.name)
        if len(name) < SHORTEST_NAME:
            continue
        if re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text):
            found.append(matter)
    names = {m.pk: _plain(m.name) for m in found}
    return [
        m
        for m in found
        if not any(
            names[m.pk] != other and names[m.pk] in other for other in names.values()
        )
    ]


def by_people(emails, matters):
    """The matters the addresses' contacts are on, as (matter, how many of
    the addresses), the most first. An address counts once for a matter,
    however many contacts carry it."""
    emails = sorted({e.strip().lower() for e in emails if e and e.strip()})
    if not emails or len(emails) > MOST_ADDRESSES:
        return []
    wanted = Q()
    for email in emails:
        wanted |= Q(email__iexact=email) | Q(email2__iexact=email)
    on = {}
    for contact in Contact.objects.filter(wanted):
        theirs = {
            (address or "").lower() for address in (contact.email, contact.email2)
        } & set(emails)
        for matter in matters.filter(Q(contacts=contact) | Q(client=contact)):
            on.setdefault(matter.pk, (matter, set()))[1].update(theirs)
    ranked = [(matter, len(addresses)) for matter, addresses in on.values()]
    return sorted(ranked, key=lambda pair: (-pair[1], pair[0].name or ""))


def file(user, title, emails, line=""):
    """The matter for an invitation with this title, from and to these
    outside addresses, forwarded by the user with this first line typed
    above it."""
    matters = matters_for_events(user)
    everything = list(matters)

    said = stated(line, everything)
    if len(said) == 1:
        return Filing(said[0], STATED)

    titled = named_in(title, everything)
    if len(titled) == 1:
        return Filing(titled[0], TITLE)

    people = by_people(emails, matters)
    if people and (len(people) == 1 or people[0][1] > people[1][1]):
        return Filing(people[0][0], PEOPLE)

    candidates = []
    for matter in said + titled + [matter for matter, _ in people]:
        if matter not in candidates:
            candidates.append(matter)
    return Filing(candidates=candidates[:MOST_CANDIDATES])
