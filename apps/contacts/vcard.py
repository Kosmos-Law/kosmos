"""A contact as a vCard (RFC 6350, version 3.0 for the widest import: macOS
and iOS Contacts, Google Contacts and Outlook all read it).

The card carries what Copy all carries: the name, company, address, phones,
emails and website. Notes stay in Kosmos; they are the firm's, not the
contact's.
"""

import re

from apps.management.templatetags.phone_numbers import phone_number

# A phone's label in Kosmos (free text, "Mobile", "Work") to the vCard TYPE
PHONE_TYPES = {
    "mobile": "CELL",
    "cell": "CELL",
    "work": "WORK",
    "office": "WORK",
    "home": "HOME",
    "fax": "FAX",
}


def _escape(value):
    """Text for a vCard value: backslash, comma, semicolon and newline
    escaped."""
    value = str(value).replace("\r\n", "\n").replace("\r", "\n")
    value = value.replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;")
    return value.replace("\n", "\\n")


def _fold(line):
    """A line folded at 75 octets, continuations led by a space."""
    data = line.encode("utf-8")
    if len(data) <= 75:
        return line
    parts, start = [], 0
    while start < len(data):
        end = min(start + (75 if not parts else 74), len(data))
        # Never split a UTF-8 character
        while end < len(data) and (data[end] & 0xC0) == 0x80:
            end -= 1
        parts.append(data[start:end].decode("utf-8"))
        start = end
    return "\r\n ".join(parts)


# A name that is a business's, not a person's: "Campbell & Brannon",
# "Acme, LLC", "Cobb Superior Court"
BUSINESS = re.compile(
    r"&|\b(llc|l\.l\.c|inc|corp|corporation|co|company|llp|pllc|pc|p\.c|ltd|"
    r"group|firm|partners|holdings|associates|association|bank|insurance|"
    r"court|clerk|clerks|department|county|city|state|university|hospital|"
    r"services|properties|realty|title)\b",
    re.IGNORECASE,
)


def is_business(contact):
    """The contact is a company: its name is its company's, or reads as a
    business's."""
    name = contact.name or ""
    return (bool(contact.company) and contact.company == name) or bool(
        BUSINESS.search(name)
    )


def _phone_type(label):
    return PHONE_TYPES.get((label or "").strip().lower(), "VOICE")


def build(contact):
    """The contact's vCard, as text with CRLF line ends."""
    lines = ["BEGIN:VCARD", "VERSION:3.0"]
    name = contact.name or contact.company or ""
    lines.append(f"FN:{_escape(name)}")
    # N is required in 3.0. A person's last word is taken as the family
    # name; a company has an empty N, its name as the ORG, and Apple's
    # flag to show the card as a company
    business = is_business(contact)
    if business or not name:
        lines.append("N:;;;;")
    else:
        words = name.split()
        family = words[-1] if len(words) > 1 else ""
        given = " ".join(words[:-1]) if len(words) > 1 else words[0]
        lines.append(f"N:{_escape(family)};{_escape(given)};;;")
    organization = contact.company or (name if business else "")
    if organization:
        lines.append(f"ORG:{_escape(organization)}")
    if business:
        lines.append("X-ABShowAs:COMPANY")
    if contact.address:
        # Stored as typed, in lines: the whole of it as the street, and
        # as the label an address book prints
        address = _escape(contact.address.strip())
        lines.append(f"ADR;TYPE=WORK:;;{address};;;;")
        lines.append(f"LABEL;TYPE=WORK:{address}")
    for number, label in (
        (contact.phone1, contact.phone1_label),
        (contact.phone2, contact.phone2_label),
        (contact.phone3, contact.phone3_label),
    ):
        if number:
            lines.append(f"TEL;TYPE={_phone_type(label)}:{phone_number(number)}")
    for email in (contact.email, contact.email2):
        if email:
            lines.append(f"EMAIL;TYPE=INTERNET:{_escape(email)}")
    if contact.website:
        website = contact.website
        if not re.match(r"(?i)https?://", website):
            website = f"https://{website}"
        lines.append(f"URL:{_escape(website)}")
    lines.append("END:VCARD")
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"


def filename(contact):
    """A file name from the contact's name: letters, digits, spaces and
    dashes."""
    stem = re.sub(r"[^\w\s-]", "", contact.name or "").strip()
    stem = re.sub(r"\s+", " ", stem)
    return f"{stem or 'contact'}.vcf"
