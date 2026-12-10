# Any contact can refer; "is a source" is derived (2026-12-10)

A referral could only name a contact marked as a referral source
(`Contact.source_type` not blank). The mark said two things at once: that
the contact is a source, and what kind. The first is already said by the
referrals themselves, and keeping it by hand got in the way: Claude,
linking a year of intakes to who referred them, could link 91 of 208
because 54 of the contacts had not been marked.

Decided:

- **Any contact can be named on a referral**, in the Referred By dialog
  (which searches every contact, sources first) and through Claude's
  `set_intake_referral`.
- **"Is a source" is derived, never stored**, as client status is
  (`derive_client_status`): a contact on a referral, as its source or as
  the firm, or one with a kind. `ContactQuerySet.referral_sources()` is
  the one definition; the Sources lists, the firm choices and the badge
  read it.
- **The kind stays, as a label.** It is what the Referrals report groups
  by, and it lists someone as a source before their first referral. A
  source with none is "Unclassified", in the report and as a Sources list
  shown when there is one.

Considered and not done: a stored flag set on the first referral and
cleared on the last. It would be a copy of what the referrals say, to be
kept right by every path that adds or removes one (the dialog, Claude, a
cascade from a deleted intake), and it could not also be set by hand
without a second field saying why it was set.
