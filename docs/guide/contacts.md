# Contacts

This page is for anyone at the firm who keeps the address book: attorneys,
paralegals and office staff. It covers how to find, add, edit and delete
contacts, file them in folders, and connect them to matters, to each other
and to your own Google Contacts. If you are new to Kosmos, read
[Getting started](getting-started.md) first.

## What a contact is

A contact is one person or organization the firm deals with: a client, an
opposing party, another lawyer, a court, a witness. You enter a contact
once and can then place it on any number of matters.

You do not mark a contact as a client. A contact is a client because a
matter names it in its **Client** field (see [Matters](matters.md)). The
badge beside the contact's name, and the lists under **Clients**, follow
from those matters and change on their own when a matter's client or
status changes.

| Badge | List under **Clients** | When |
|---|---|---|
| **Current Client** | **Current** | The contact is the client on at least one matter that is **Open** or **Complete**. |
| **Pending Client** | **Pending** | The contact has no **Open** or **Complete** matter but is the client on a **Pending** one. Or it is the client on no matter and was created from an intake that is still **Open**, **Pending** or **Accepted**. |
| **Former Client** | **Former** | The contact is the client on one or more matters, and all of them are **Closed**. |
| **Nonclient** | None | The contact is the client on no matter, and was not created from an intake or its intake ended as **Referred Out**, **Client Declined**, **Unresponsive** or **Not the Client**. |

A contact is the client on a matter when the matter's **Client** field
names it, or when it holds the **Client** role in the **Client** group on
the matter's **Contacts** tab (a co-client, for example). Any other role
does not make it a client.

A **Pending Client** with no matter stays pending until its intake ends.
If the engagement fell through, change the intake's status and the
contact becomes a **Nonclient**.

## The Contacts page

Click **Contacts** in the sidebar. The page has three parts.

- On the left, three tabs: **Folders** (the firm's folders by name, then
  **Unsorted**; the folder button beside the tabs manages them), **Clients** (**Pending**,
  **Current** and **Former**) and, if you can see intakes, **Sources**
  (**All**, then each kind of referral source). Every entry shows how
many contacts it holds. The page
  opens on the tab holding the list you are looking at, **Folders** at
  first. Click an entry to choose what the middle list shows; click the
  highlighted one again to go back to **Unsorted**.
- In the middle, **Contacts** lists the names in your choice, in name
  order. Click a name to open the contact.
- On the right is the contact you opened.

The page starts on **Unsorted** (the contacts in no folder), then keeps
your choice until you change it or sign out. The list has no search box,
sort options or pages. An empty list reads "No contacts selected." On a
phone, the round folder button at the bottom right opens the tabs.

### Work on several contacts at once

Point at a name in the middle list and a faint box appears at the right
end of its row. Tick it. Every name then shows its box, and the list's
header gains one that ticks the whole list. Hold `Shift` and click a box
to tick every name from the last one you ticked to that one.

While names are ticked, a toolbar appears above the list with the bulk
tools:

- **The number ticked**: click it to clear the ticks.
- **Folder**: choose a folder, or **Unsorted**, and the contacts move at
  once.
- **Intake**: shown if you can see intakes and at least one of the
  contacts came from an intake. Choose a status and confirm. Contacts
  with no intake are left alone. Ending the intakes of false starts this
  way takes them off **Pending**.
- **Delete** (the bin): asks first. A contact with matters, trust
  activity or referrals is kept, and Kosmos names the ones it kept.

After an action the page reloads with nothing ticked and says what it
did. Ticks apply to the list you are looking at; choose another list and
they are set aside.

To find a contact wherever it is filed, use **Search** in the sidebar. See
[Search](getting-started.md#search).

Good to know:

- There is no list of every contact. A contact in a folder is not under
  **Unsorted**, and a contact that is not a client is under no **Clients**
  list. Use **Search** when you do not know where a contact is filed.
- When you open a contact from **Search** or from a matter, the middle
  list changes to that contact's folder, or to **Unsorted** if it has
  none. If you were on a **Clients** list and the contact is a client, it
  changes to the contact's **Clients** list instead.

## Add a contact

1. Click **Contacts** in the sidebar, then the **+** button at the top of
   the **Contacts** list. **Add Contact** opens. (From anywhere else,
   press Space, then `n`, and choose **Contact**.)
2. Enter the **Name**.
3. Fill in the other fields that apply and click **Submit**.

The new contact's page opens on its **Details** tab, and the middle list
shows the folder you put it in, or **Unsorted**.

| Field | Required | Notes |
|---|---|---|
| **Folder** | No | One of the firm's folders. Leave it blank for **Unsorted**. It starts on the folder you were viewing. |
| **Name** | Yes | 2 to 50 characters. A person or an organization. The list sorts by this field exactly as typed. |
| **Company** | No | Fewer than 50 characters. |
| **Email** | No | A valid email address. Saved in lower case. |
| **Email 2** | No | A second email address. |
| **Address** | No | Up to 250 characters, on as many lines as you need. |
| **Phone 1**, **Phone 2**, **Phone 3** | No | A 10-digit US number, typed any way you like. Add an extension after "x" or "ext". |
| **For** | No | The kind of number, set under each phone: **Mobile** (the default), **Home**, **Work**, **Fax** or **Other**. |
| **Website** | No | A web address such as https://example.com. |
| **Notes** | No | Fewer than 250 characters. |

Good to know:

- Kosmos does not check for duplicates, and two contacts cannot be merged.
  Use **Search** before you add someone.
- Only US numbers are accepted. Any other number is refused with "Enter a
  valid 10-digit US phone number." Put it in **Notes** instead.

## The contact's page

Click a contact's name. Its page opens with the name and client badge at
the top. At the top right, the copy button copies all of the contact's
details (on the **Details** tab only), the cloud button copies the contact
to your Google Contacts (described below; it is there only once you have
connected yours), and the pencil button opens **Edit Contact**.

| Tab | What it shows |
|---|---|
| **Details** | The name, company and address, with a button to copy them and, when there is an address, buttons to open it in Google Maps or look it up on Zillow. Then each email address, each phone number with its kind and buttons to copy or call it, the website, the notes, and **Open Matters**. |
| **Trust** | **Confirmed Balance** (confirmed trust transactions only) and **Pending Balance** (every trust transaction, confirmed or not). **View Full Trust Ledger** opens the client's trust ledger. |
| **Intake** | Whether the contact was created from an intake. If it was, and you have the Intakes permission, **View Intake Details** opens the intake. |
| **All Matters** | Every matter the contact is on, with **Status**, **Matter** and **ID**: **Open** matters first, then **Pending**, then **Complete** and **Closed**. Click a name to open the matter. |
| **Related** | The contact's relationships with other contacts. |

**Trust** and **Intake** appear only for a contact with a client badge,
not for a **Nonclient**. You need the Financial permission to see
**Trust**. Ask your administrator. **Assign to Matter** and **Remove from
Matter** are at the foot of every tab except **Related**.

Good to know:

- **Open Matters** and **All Matters** include every matter that has the
  contact on its **Contacts** tab in any role. If you can see only
  assigned matters, they list only those. **ID** is the matter's client
  reference number, or the number Kosmos gave it if it has none.

### Record how two contacts are related

1. Open the contact, click **Related**, then **Add Relationship**.
2. Under "Elena Rivera is …", choose the **Relationship**, for example
   **Employee of**, and the other **Contact**. **Notes** is optional.
3. Click **Submit**.

The relationship appears on both contacts' **Related** tabs, each in its
own words: Elena Rivera's says **Employee of**, and her employer's says
**Employer of**. Click the relationship in a row for **Edit** and
**Delete**. An administrator maintains the list of relationships under
**Settings → Contacts**.

## Edit a contact

1. Open the contact and click the pencil button at the top right. **Edit
   Contact** opens with the same fields as **Add Contact**.
2. Make your changes and click **Submit**.

The page reloads and shows the new details.

## Delete a contact

1. Open **Edit Contact** and click **Delete**.
2. A **Confirm** dialog asks "Delete this contact? It is removed from
   every matter it is on, and this cannot be undone." Click **Delete**.

The **Contacts** page opens again. The contact is gone from the list, and
no contact is open on the right.

Kosmos refuses to delete a contact that is the client on a matter
(whatever the matter's status), has trust activity, has been sent a
trust deposit request, or has referred an intake. It keeps the contact and gives the reason, for
example "Elena Rivera was not deleted: this contact is the client on 1
matter and has trust activity."

Deleting is permanent. Deleted with the contact:

- its place on every matter's **Contacts** tab;
- its relationships on other contacts' **Related** tabs;
- every copy of it in Google Contacts, whoever made it. If a copy cannot
  be removed (its owner has disconnected Google Contacts, for example),
  Kosmos says how many are left, for you to delete there.

The intake a contact was created from is kept.

## Mark a referral source

A referral source is a contact who sends the firm work: an attorney, a
real estate agent, a former client, another professional. Any contact
can be named as who referred an intake or a matter, and being named on a
referral is what makes a contact a source, as being the client on a
matter is what makes one a client. Nothing has to be marked first.

If you can see intakes, the contact form has a **Referral source** field
for the kind of source the contact is (**Attorney**, **Real estate
agent**, **Former client**, **Professional** or **Other**). The kind is
what the Referrals report groups by. Setting one also lists a contact as
a source before their first referral. For a contact with no referrals
the blank choice is **No**; for one already on a referral it is **Yes,
unclassified**, since the referrals make it a source either way.

A source is listed on the **Sources** tab, under **All** and under its
kind (**Unclassified** for a source with no kind; the entry shows only
when there is one), whatever folder it is in, and its page shows a handshake badge beside the client badge (point
at it for the source's kind). It stays
an ordinary contact otherwise: it can be on matters, in a folder, or a
client.

A source who works at a firm, such as an attorney at a law firm, can have a
**Firm**. The firm is a source too (give it a kind, or it becomes one the
first time a referral names it); choose it in the
person's **Firm** field (the field shows once the contact is a source). A
firm can't have a firm of its own. Each referral remembers the firm the
person was at when it was made, so if they move to another firm, change
their **Firm**: their past referrals stay with the old one.

A source's page has a **Referrals** tab (if you can see intakes): every
referral it has made, newest first, with the date, the intake and the
matter it became (each a link), and its status (the matter's, or the
intake's while there is no matter). A referral's notes show under the
intake. A line above the table counts the referrals, how many became
matters, and the date of the last one. Matters you can't see are left
out.

A firm's Referrals tab lists its own referrals and its people's, with a
**Referred by** column (**The firm** when no one person referred).

## Organize contacts in folders

A folder is a named set of contacts, shared by the whole firm. A contact
is in one folder or in none (**Unsorted**).

Folders are managed in one place. On the **Folders** tab, click the
folder button at the top right of the card. **Manage Folders** opens,
listing every folder with how many contacts it holds. Close it with
**Done** and the page refreshes with your changes.

- **Create a folder.** Type its name (50 characters at most) in **New
  folder** at the top and click **Add**, or press Enter. The box stays
  ready for the next one.
- **Rename a folder.** Click its name, or the pencil beside it. Change the
  name and click **Save** (or press Enter); **Cancel** or Escape leaves it
  as it was.
- **Move a contact.** Open **Edit Contact**, choose another **Folder** (or
  the blank choice for **Unsorted**) and click **Submit**. Contacts move
  one at a time.
- **Delete a folder.** Click the bin beside it. For an empty folder,
  click **Delete Folder**. If the folder holds contacts, Kosmos says how
  many and asks where they go: choose another folder, or leave
  **Unsorted**, and click **Delete Folder**. To delete the contacts with
  the folder instead, click **Delete the contacts instead…**, read what
  will happen, and click **Delete Folder and Contacts**. That deletes the
  contacts with everything listed under
  [Delete a contact](#delete-a-contact).

**Delete Folder and Contacts** never deletes a contact that Kosmos would
refuse to delete on its own: a client on a matter, or a contact with
trust activity, a trust deposit request or referrals. Those contacts move
to **Unsorted**, and Kosmos says how many, for example "Kept 2 contacts
that are clients or have trust activity, trust deposit requests or
referrals. Find them under Unsorted."

## Put a contact on a matter

On a matter, each contact has a **Group** (the side or cluster it belongs
to) and a **Role** (what it is on that matter). This is usually done on
the matter's **Contacts** tab, where you can also change and remove
assignments: see [Contacts](matters.md#contacts) in Matters. You can also
do it from the contact's page:

1. Click **Assign to Matter**. **Assign Contact to Matter** opens.
2. Choose the **Matter** (only **Open** matters that you can open are
   offered), the **Group** and the **Role**, then click **Submit**.

The **All Matters** tab opens with the matter in it. To take the contact
off a matter, click **Remove from Matter**. **Remove Contact from Matter**
opens. Choose under **Matter** (each choice names a matter and the
contact's role on it) and click **Submit**. The contact itself is kept.

A contact can hold more than one role on a matter, but Kosmos does not
put it on a matter twice in the same group and role. It says, for
example, "Marcus Bell is already on Rivera v. Northside Logistics as
Witness in Third Parties."

A matter's client is set in **Edit Matter**, not here. **Role** does not
offer **Client**, and **Remove Contact from Matter** does not offer the
row that stands for the matter's own client. When that leaves nothing to
choose, it says "There is no matter to remove this contact from. A
matter's client is changed in Edit Matter."

Good to know:

- **Group** offers the firm-wide groups only. To use a group made for one
  matter, assign the contact on that matter's **Contacts** tab.

## Contacts created from an intake

On an intake, the menu button has **Add to contacts**. It opens **Add
Contact** with the intake's name, address, phone and email filled in.
Click **Submit** and the contact is created as a **Pending Client**,
listed under **Pending**. The intake's menu then offers **Open contact**.
You can do the same while opening a matter, with **Convert an intake…**
(see [Matters](matters.md#add-the-client-while-you-open-the-matter)).
Both need the Intakes permission. Intakes are described in
[Intakes](intakes.md).

## Copy a contact to your Google Contacts

You can copy contacts, one at a time, to your own Google account, which
puts them on your phone. First connect it once: **Settings →
Integrations → Google Contacts**, then **Connect** (see
[Settings](settings.md#integrations)). The cloud button is shown only
once you have.

1. Open the contact.
2. Click the cloud button at the top right, beside the pencil button.

Kosmos adds the contact to your Google Contacts and reloads the page. The
button is now highlighted and shows a crossed-out cloud. Click it again
to remove the contact from your Google Contacts.

Good to know:

- Each person's copies are their own. Your button shows whether *you*
  have copied the contact; a colleague's copy is in their account, not
  yours.
- Nothing is copied until you click the button, and nothing comes back
  from Google. Google receives the **Name**, the first **Email** and the
  three phone numbers only.
- Each time anyone edits a copied contact, Kosmos replaces every copy in
  Google Contacts, so anything added to a copy in Google is lost.
- If you disconnect Google Contacts, the contacts Kosmos added
  automatically are removed. The ones you copied with the button stay in
  your Google account, but Kosmos stops updating or removing them.

### Add clients automatically

Instead of clicking each one, you can have Kosmos add your clients to
your Google Contacts on its own. Under **Settings → Integrations →
Google Contacts**, choose **Add automatically**:

| Choice | What Kosmos adds |
|---|---|
| **Off** | Nothing. You copy contacts with the button. |
| **Clients** | The client of every **Open** matter you can see. |
| **Client groups** | The client and everyone else in the **Client** group of every **Open** matter you can see, such as a spouse or a company's officers. |

Kosmos adds them right after you choose, then checks every fifteen
minutes. When a matter is no longer **Open** (closed, or set back to
**Pending**), or someone is taken out of its **Client** group, the
contacts Kosmos added for it are removed from your Google Contacts. A
contact who is on another open matter stays. Choosing **Off** removes
everything Kosmos added. Matters that are already closed are never
added.

On a contact Kosmos added, the cloud button is lit but does not remove
it; Kosmos would only add it back. Contacts you copied with the button
yourself are never removed automatically.

## Who can see contacts

Every user can see, add, edit and delete every contact and folder. No
permission limits this. What a contact's page shows about matters, money
and intakes does depend on what you can see elsewhere:

- If you can see only assigned matters, **Open Matters** and **All
  Matters** list only those, and **Assign to Matter** and **Remove from
  Matter** offer only those.
- The **Trust** tab is shown only to users with the Financial permission.
- **View Intake Details** on the **Intake** tab is shown only to users
  with the Intakes permission.

See
[What you can and cannot see](getting-started.md#what-you-can-and-cannot-see).
