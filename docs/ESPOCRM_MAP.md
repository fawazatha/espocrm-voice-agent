# EspoCRM demo: create-contact map

Probed 2026-12-18 with headless Playwright against https://demo.us.espocrm.com/ (scripts kept out of the repo, findings here).

## Login

- The login page is prefilled: username select `#field-userName` = `admin` (shown as "Administrator"), language `en_US`.
- Clicking `#btn-login` is enough. No typing.
- After login the URL is `https://demo.us.espocrm.com/?l=en_US`. Routing is hash based from there.
- The demo is shared: other visitors' records show up and can collide with ours (see Duplicate check).

## URLs

| Page | Hash |
|---|---|
| Contact list | `#Contact` |
| New contact form | `#Contact/create` |
| Saved contact | `#Contact/view/<id>`, for example `#Contact/view/4a64d322424d40856` |

## Create form fields

Every field sits in `.cell[data-name="<field>"]`. Inputs inside:

| Field | Cell | Input selector | Notes |
|---|---|---|---|
| Salutation | `name` | `select[data-name="salutationName"]` | selectize widget |
| First name | `name` | `input[data-name="firstName"]` | plain text |
| **Last name (required)** | `name` | `input[data-name="lastName"]` | the only required field ("Name *") |
| Accounts | `accounts` | `input.main-element` | type-ahead. Suggestions in `.autocomplete-suggestions .autocomplete-suggestion`. Suggestions match the start of a word. The public demo is reset from time to time and its companies change: on 2026-12-18 "AFP Supply" was gone and 9 others were listed, so tests look a company up on the Accounts page first |
| Email | `emailAddress` | `input.email-address` | type=email. "+" adds more addresses |
| Phone | `phoneNumber` | `input.phone-number` | type select defaults to "Mobile" |
| Street | `address` | `textarea[data-name="addressStreet"]` | |
| City / State / Postal code / Country | `address` | `input[data-name="addressCity"]` etc. | |
| Birthday | `birthday` | `input[data-name="birthday"]` | date picker |
| Description | `description` | `textarea[data-name="description"]` | |
| Assigned user, Teams | side panel | `input.main-element` | leave empty |

Buttons: Save `button[data-action="save"]`, Cancel `button[data-action="cancel"]`.

## Behaviour

**Missing last name.** Save does not leave `#Contact/create`. A popover "Last Name is required" appears, the `name` cell gets `.has-error`, and a "Not valid" notice shows. Nothing is saved. The agent can read this and ask for the last name.

**Duplicate check.** When the name or email matches an existing contact, Save opens a modal (`.modal.in`, class `dialog-confirm`):
"The record you are creating might already exist", with a table of matches (Name, Account, Email) and buttons
`button[data-name="save"]` ("Create") and `button[data-name="cancel"]` ("Cancel").
- Escape does **not** close it, and it survives a hash navigation, so every later click is blocked.
- The agent must handle it explicitly: read the matches, ask the user "update the existing one or create a new one?", then click Create or Cancel.
- On a shared demo this can fire on other people's records, not only ours.

**Successful save.** The hash changes from `#Contact/create` to `#Contact/view/<id>` within about a second. The view reads back from `.record .cell[data-name] .field`:
`name` = "Probe Cedrictest", `emailAddress` = "probe.cedrictest@example.com", empty fields read "None", plus `complexCreated` ("Today 02:45 Jack Adams", the demo admin's display name).

**Leaving a filled form.** Any navigation away from an unsaved form opens "Are you sure you want to leave the form?"
(`button[data-name="cancel"]` Cancel, `button[data-name="confirm"]` Yes), and the navigation does not happen.
The old form, with its values, stays open. Going to `#Contact/create` while already there does not rebuild the form either.
The form's own Cancel button discards without asking (about 100 ms, against 2.7 s for a page reload),
so `open_new_contact_form` closes any dialog, cancels any open form, then refuses to continue unless the new form is empty.

**Selected account.** Shows as `.cell[data-name="accounts"] .link-item-name`. Each linked account also gets a
"Title" input (`input.role[data-column="role"]`), which is where the contact's job title at that account goes.

**Reading a record.** The view renders after the hash changes, so reading must wait until the name field has text.
Empty fields show as "None" or as nothing. Both are read as empty.

## Records created while probing

- **Probe Cedrictest**, probe.cedrictest@example.com, `#Contact/view/4a64d322424d40856` (phase 0 probe)
- **Nolast Smith**, john.smith@example.com: created by mistake when a test reused a leftover form. This is the bug the empty-form check now prevents.
- One **Probe Cedrictest\<random\>** per test run (the save + read-back test), about five so far.
- Agent tests (`tests/test_agent.py`) save two contacts per run: **Jon Cedrictest\<random\>** and **Anna Cedrictest\<random\>**.

## Duplicate warning

Saving a contact whose name (or email) matches an existing one opens a dialog with **Save** and **Cancel** buttons. It blocks every click on the form. Changing the email alone does not clear it, because EspoCRM also matches on name. The agent closes it with Cancel before editing (`close_duplicate_warning` in `src/agent/tools/open_form.py`).

## Editing a saved contact

`#Contact/edit/<record id>` opens a saved contact with the same field markup as the create form, so the same fill, read and save code works there. Its values arrive a moment after the fields appear, so the page counts as loaded once the last name is filled in. Saving returns to `#Contact/view/<record id>` and updates that record. Cancel goes back to the view without a "leave?" dialog. The agent only reopens contacts saved on the current call (`reopen_saved_contact`).

## The way to the new-contact form

After login the demo shows the home dashboard. Contacts is a link in the menu on the left, which shrinks to icons without labels when the window is narrower than about 1360 px, `#navbar a.nav-link[href="#Contact"]`, which opens the list at `#Contact`. The list's header has a "Create Contact" button, `.page-header a[data-name="create"]`, which opens `#Contact/create`. The agent takes this route rather than going to the URL directly, so the caller watches the steps a user would take, and each step is said as it happens (`GUIDE_LINES` in `src/espocrm/contact_form.py`).
