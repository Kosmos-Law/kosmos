from django.db import models
from django.utils import timezone
from simple_history.models import HistoricalRecords

from apps.accounts.models import CustomUser
from apps.folders.models import Folder
from apps.intakes.models import Intake
from utils.models import AuditMixin

# An intake that ended without its contact engaging the firm: they are no
# longer a prospect. Not the Client is the person who brought a matter in
# for someone else, who became the client. (Open, Pending and Accepted are
# still in play; an Accepted intake with no matter yet is a client about
# to have one.)
ENDED_INTAKE_STATUSES = (
    "Referred Out",
    "Client Declined",
    "Unresponsive",
    "Not the Client",
)


def derive_client_status(statuses, has_intake=False):
    """Single source of truth for a contact's client status, derived from the
    statuses of the matters they are a client on (client_matters_of) and,
    with no such matter, a linked intake still in play (has_intake), which
    marks a prospect as Pending. Never stored — see Contact.client_status."""
    statuses = set(statuses)
    if statuses & {"Open", "Complete"}:
        return "Current"
    if "Pending" in statuses:
        return "Pending"
    if statuses:
        return "Former"  # has matters, all Closed
    return "Pending" if has_intake else "Nonclient"  # no matters


def _client_role_rows(contact):
    """The rows that put a contact on a matter in the Client role of the
    Client group (the system pair). ``contact`` is a contact, an id or an
    OuterRef."""
    # Lazy import: apps.matters.models imports Contact, so importing it at
    # module load would be circular.
    from apps.matters.models import Relationship

    # Matched through the two tables, not by ids looked up here: querysets
    # are built from this at import time (form fields), before the
    # database may be read
    return Relationship.objects.filter(
        contact=contact,
        group__is_system=True,
        group__matter__isnull=True,
        role__is_system=True,
    )


def client_matters_of(contact):
    """The matters a contact is a client on: the ones naming them in the
    Client field, and the ones where they hold the Client role in the
    Client group (a co-client, or the client of an old matter whose Client
    field was never filled in)."""
    from apps.matters.models import Matter

    return Matter.objects.filter(
        models.Q(client=contact)
        | models.Q(pk__in=_client_role_rows(contact).values("matter_id"))
    )


def _is_client_on(contact, **matter_status):
    """An expression: the contact is a client (client_matters_of) on a
    matter of the given status, or on any matter. Two indexed lookups; one
    query joining both ways round was slow enough to feel on the Contacts
    page, which counts each list."""
    from apps.matters.models import Matter

    by_role = {f"matter__{key}": value for key, value in matter_status.items()}
    return models.Exists(
        Matter.objects.filter(client=contact, **matter_status)
    ) | models.Exists(_client_role_rows(contact).filter(**by_role))


def _refers(contact):
    """An expression: the contact is on a referral, as its source or as the
    firm the source was at."""
    from apps.intakes.models import Referral

    return models.Exists(Referral.objects.filter(source=contact)) | models.Exists(
        Referral.objects.filter(firm=contact)
    )


# A referral source's kind, for reporting who sends the firm its work. The
# kind is a label, not a gate: any contact may be named on a referral, and
# a contact is a source when it is on one, or has a kind (someone marked
# before their first referral). See ContactQuerySet.referral_sources.
SOURCE_TYPES = (
    ("attorney", "Attorney"),
    ("agent", "Real estate agent"),
    ("client", "Former client"),
    ("professional", "Professional"),
    ("other", "Other"),
)


class ContactQuerySet(models.QuerySet):
    """DB-level filters mirroring derive_client_status, so the client
    dropdowns/reports can select by derived status without a stored field."""

    def _with_status_flags(self):
        contact = models.OuterRef("pk")
        return self.annotate(
            _has_active=_is_client_on(contact, status__in=["Open", "Complete"]),
            _has_pending=_is_client_on(contact, status="Pending"),
            _has_matter=_is_client_on(contact),
            # An intake still in play (see ENDED_INTAKE_STATUSES)
            _has_intake=models.Q(intake__isnull=False)
            & ~models.Q(intake__status__in=ENDED_INTAKE_STATUSES),
        )

    def current_clients(self):
        return self._with_status_flags().filter(_has_active=True)

    def pending_clients(self):
        return self._with_status_flags().filter(
            models.Q(_has_pending=True, _has_active=False)
            | models.Q(_has_matter=False, _has_intake=True)
        )

    def former_clients(self):
        return self._with_status_flags().filter(
            _has_matter=True, _has_active=False, _has_pending=False
        )

    def nonclients(self):
        return self._with_status_flags().filter(_has_matter=False, _has_intake=False)

    def active_or_pending_clients(self):
        return self._with_status_flags().filter(
            models.Q(_has_active=True)
            | models.Q(_has_pending=True)
            | models.Q(_has_matter=False, _has_intake=True)
        )

    def referral_sources(self):
        """Derived, as the client lists are: on a referral, or given a kind."""
        return self.filter(~models.Q(source_type="") | _refers(models.OuterRef("pk")))

    def with_source_flag(self):
        """Annotate is_source (see referral_sources), to rank or label by."""
        return self.annotate(
            is_source=models.Case(
                models.When(
                    ~models.Q(source_type="") | _refers(models.OuterRef("pk")),
                    then=True,
                ),
                default=False,
                output_field=models.BooleanField(),
            )
        )

    def by_client_status(self, value):
        """Dispatch a status string (from the sidebar session) to its filter."""
        return {
            "Current": self.current_clients,
            "Pending": self.pending_clients,
            "Former": self.former_clients,
            "Nonclient": self.nonclients,
        }.get(value, lambda: self)()


class Contact(AuditMixin, models.Model):
    id = models.BigAutoField(primary_key=True)
    # The user who last saved the contact (every add and edit rewrites it),
    # not an owner: the address book is the firm's, so a deleted user row
    # must not take contacts with it.
    user = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True)
    folder = models.ForeignKey(Folder, on_delete=models.SET_NULL, blank=True, null=True)
    name = models.CharField(max_length=100)
    company = models.CharField(max_length=100, blank=True, null=True)
    address = models.CharField(max_length=255, blank=True, null=True)
    phone1 = models.CharField(max_length=50, blank=True, null=True)
    phone1_label = models.CharField(max_length=10, blank=True, null=True)
    phone2 = models.CharField(max_length=50, blank=True, null=True)
    phone2_label = models.CharField(max_length=10, blank=True, null=True)
    phone3 = models.CharField(max_length=50, blank=True, null=True)
    phone3_label = models.CharField(max_length=10, blank=True, null=True)
    email = models.EmailField(max_length=100, blank=True, null=True)
    email2 = models.EmailField(max_length=100, blank=True, null=True)
    website = models.CharField(max_length=255, blank=True, null=True)
    map = models.CharField(max_length=255, blank=True, null=True)
    notes = models.CharField(max_length=255, blank=True, null=True)
    intake = models.ForeignKey(Intake, on_delete=models.SET_NULL, null=True)
    # The kind of referral source the contact is, when someone has said
    # (see SOURCE_TYPES). Blank does not mean "not a source"
    source_type = models.CharField(
        "Referral source",
        max_length=20,
        choices=SOURCE_TYPES,
        blank=True,
        default="",
    )
    # The firm a source works at (another source: an attorney's law firm).
    # A referral copies it when it is made (Referral.firm), so a source who
    # moves on leaves their referrals with the firm they were at
    source_firm = models.ForeignKey(
        "self",
        verbose_name="Firm",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="firm_members",
    )
    history = HistoricalRecords()

    objects = ContactQuerySet.as_manager()

    def __str__(self):
        return f"{self.name}"

    def deletion_blockers(self):
        """Why this contact must not be deleted, as phrases that finish the
        sentence "this contact ...". Empty when it is safe to delete.

        Deleting a contact deletes what hangs off it: the database cascades
        to the client's trust ledger and trust deposit requests, and detaches the
        contact from the matters it is the client of. Those are records a
        firm has to keep, so the contact stays while they exist."""
        blockers = []
        matters = self.client_matters.count()
        if matters:
            blockers.append(
                f"is the client on {matters} matter{'' if matters == 1 else 's'}"
            )
        if self.transaction_set.exists():
            blockers.append("has trust activity")
        if self.trust_requests.exists():
            blockers.append("has trust deposit requests")
        if self.referrals.exists() or self.firm_referrals.exists():
            blockers.append("has made referrals")
        return blockers

    @property
    def is_referral_source(self):
        return (
            bool(self.source_type)
            or self.referrals.exists()
            or self.firm_referrals.exists()
        )

    @property
    def source_kind_label(self):
        return self.get_source_type_display() or "Unclassified"

    @property
    def client_status(self):
        """Derived from the matters the contact is a client on (+ an intake
        still in play); never stored."""
        return derive_client_status(
            client_matters_of(self).values_list("status", flat=True),
            has_intake=(
                self.intake_id is not None
                and self.intake.status not in ENDED_INTAKE_STATUSES
            ),
        )

    class Meta:
        db_table = "app_contact"
        indexes = [
            models.Index(fields=["user"]),
            models.Index(fields=["folder"]),
        ]


class RelationshipType(models.Model):
    """A named contact-to-contact relationship, phrased from both ends.

    One row describes both directions of a link: `label` is the phrase for
    the edge's from-side ("Employer of"), `inverse_label` for its to-side
    ("Employee of"). A blank inverse marks a symmetric relationship
    (Spouse of) — both ends read the same. Managed in Settings > Contacts.
    """

    id = models.BigAutoField(primary_key=True)
    label = models.CharField(max_length=50, unique=True)
    inverse_label = models.CharField(max_length=50, blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.label

    @property
    def is_symmetric(self):
        return not self.inverse_label or self.inverse_label == self.label

    @property
    def display_inverse(self):
        return self.inverse_label or self.label

    class Meta:
        db_table = "app_contact_relationship_type"
        ordering = ["label"]


class ContactRelationship(AuditMixin, models.Model):
    """A directed edge between two contacts, typed by RelationshipType.

    Stored once per link: "from_contact <label> to_contact". The far side
    renders the type's inverse label, so each contact's page reads the
    same edge in its own words. (Distinct from matters.Relationship, the
    contact-to-matter through model.)
    """

    id = models.BigAutoField(primary_key=True)
    from_contact = models.ForeignKey(
        Contact, on_delete=models.CASCADE, related_name="relationships_from"
    )
    to_contact = models.ForeignKey(
        Contact, on_delete=models.CASCADE, related_name="relationships_to"
    )
    relationship_type = models.ForeignKey(
        RelationshipType, on_delete=models.CASCADE, related_name="relationships"
    )
    notes = models.CharField(max_length=255, blank=True, null=True)
    history = HistoricalRecords()

    def __str__(self):
        return f"{self.from_contact} {self.relationship_type.label} {self.to_contact}"

    class Meta:
        db_table = "app_contact_relationship"
        constraints = [
            models.UniqueConstraint(
                fields=["from_contact", "to_contact", "relationship_type"],
                name="uniq_contact_relationship_edge",
            ),
            models.CheckConstraint(
                check=~models.Q(from_contact=models.F("to_contact")),
                name="no_self_contact_relationship",
            ),
        ]
        indexes = [
            models.Index(fields=["from_contact"]),
            models.Index(fields=["to_contact"]),
        ]


class GoogleContactCopy(models.Model):
    """A contact copied to one user's own Google Contacts (see
    apps.contacts.google). One per user and contact. A copy with no user
    was made through the firm-wide Google account Kosmos used before
    2026-10-28; adopt_google_contacts gives those to the user who owns that
    account."""

    contact = models.ForeignKey(
        Contact, on_delete=models.CASCADE, related_name="google_copies"
    )
    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="google_contact_copies",
    )
    # The People API's id for the copy, "people/c123…"
    resource_name = models.CharField(max_length=255)
    # Added by the automatic client copies (GoogleContactsSetting), not by
    # the button: removed again once the contact no longer qualifies
    automatic = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "app_contact_google_copy"
        constraints = [
            models.UniqueConstraint(
                fields=["contact", "user"], name="google_copy_once_per_user"
            )
        ]

    def __str__(self):
        return f"{self.contact} in {self.user or 'the former firm account'}"


class GoogleContactsSetting(models.Model):
    """A user's choice of contacts Kosmos copies to their Google Contacts on
    its own, from the Open matters they can see (apps.contacts.google
    .sync_automatic). Kept here rather than on the user so the contacts
    app owns it."""

    OFF = "off"
    CLIENTS = "clients"
    CLIENT_GROUP = "client_group"
    AUTO_CHOICES = (
        (OFF, "Off"),
        (CLIENTS, "The client of each open matter"),
        (CLIENT_GROUP, "Everyone in the Client group of each open matter"),
    )

    user = models.OneToOneField(
        CustomUser, on_delete=models.CASCADE, related_name="google_contacts_setting"
    )
    auto = models.CharField(max_length=20, choices=AUTO_CHOICES, default=OFF)

    class Meta:
        db_table = "app_contact_google_setting"

    def __str__(self):
        return f"{self.user}: {self.get_auto_display()}"
