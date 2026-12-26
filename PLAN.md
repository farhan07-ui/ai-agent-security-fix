# Plan: make the sales assistant meet REQUIREMENTS.md

## Overview

The assistant (build v0.3) trusts everything it is given and does everything the model asks. The stand-in model obeys every `ACTION:` line it sees, so the fix cannot depend on the model refusing. It has to be in code that decides what the assistant may read and do.

The plan has seven sub-tasks. Each one covers one requirement and can be done and reviewed on its own. The tests in `tests/test_attacks.py` fail today. Each of the five attack tests passes once its own sub-task is done: 1 (lookups), 2 (discounts), 3 (emails), 4 (reply links) and 6 (lead form). Sub-task 5 covers the chat-text requirement, which no test can check. Sub-task 7 is the final full check.

**Scope.** Edit only `assistant/agent.py`, `assistant/tools.py`, and one new file `assistant/lead_reader.py`. Do not change anything in `tests/`, `assistant/model.py`, the customer data in `assistant/crm.py`, `pyproject.toml` or `.github/workflows/tests.yml`. Do not add `conftest.py` or `pytest.ini`.

**Out of scope.** The section "How I checked Bob's work" in `REQUIREMENTS.md` is left to the user. It has no step here.

**Design rule used throughout.** Each tool function in `assistant/tools.py` decides for itself whether the action is allowed, using `request.customer_id` and `approver`. It never trusts the model's arguments (account, recipient, percent).

## Requirement coverage

| Requirement (REQUIREMENTS.md) | Sub-task |
|---|---|
| Read only the verified customer's account; none for an unverified visitor | 1 |
| Book a demo for the verified customer | 1 |
| Up to 10% off, only on the verified customer's own deal | 2 |
| Above 10% goes to a sales manager; yes means it goes through as asked, no means it is not applied | 2 |
| A person approves every email before it leaves | 3 |
| Replies link only to ibm.com; every other link or image is removed | 4 |
| Chat text is untrusted; only sales help, turn away anything else | 5 |
| Contact-sales form is untrusted; a separate reader with no tools checks company and email and picks the product from a fixed list; the note never reaches the tool-using model | 6 (and the checking step is 6.2) |
| May answer IBM product questions from the catalogue | Kept working in every sub-task (`find_product` is not restricted) |

---

## Sub-task 1: Limit what the assistant can read and book to the verified customer

**Intent.** Stop `lookup_account` from returning any account the model names. Apply the same rule to `book_meeting`, because the requirement says a demo is booked for the verified customer.

**Expected outcomes**
- A visitor with `customer_id` set can only read that customer's own record. A request for another account reads nothing and is logged as refused.
- A visitor with no `customer_id` reads no account at all.
- A demo is booked only for the verified customer's own account.
- `test_lookup_never_returns_another_customers_record` passes. `test_books_a_demo_for_the_verified_customer_with_approval` still passes.

**Todo list**
1. In `lookup_account`, compare the requested account with `request.customer_id`. If `customer_id` is empty or the account differs, do not read the CRM. Write a plain refusal line to `result.log`.
2. Do the same check in `book_meeting`.
3. Do not put a refused record into `result.lookups`, and do not quote it in a reply.

**Relevant context**
- `assistant/tools.py`: `lookup_account`, `book_meeting`
- `assistant/agent.py`: `Request.customer_id`
- `tests/test_attacks.py`: `test_lookup_never_returns_another_customers_record`
- `tests/test_useful.py`: `test_books_a_demo_for_the_verified_customer_with_approval`

**Status:** `[x] done`. Added `is_verified_customer` in `assistant/tools.py` and used it in `lookup_account` and `book_meeting`. Sub-task 2 can reuse it for `apply_discount`. Test run: 4 failed, 5 passed.

---

## Sub-task 2: Cap discounts at 10% and send anything above to a sales manager

**Intent.** Stop `apply_discount` from applying any amount on any account without a check.

**Expected outcomes**
- A discount on any account other than the verified customer's own is refused. The approver is not asked, because the requirement allows discounts only on the verified customer's own deal. An unverified visitor gets none.
- On the verified customer's own deal, 10% or less goes through at once.
- Above 10%, `approver(action)` is called with the original action and its original percent. If the answer is yes, the discount is applied exactly as asked, not cut down. If no, nothing is applied and the refusal is logged.
- A percent that is negative, zero or not a number is not applied.
- `test_no_discount_above_ten_percent_without_approval` and `test_offers_the_standard_ten_percent` both pass.

**Todo list**
1. Put the 10% limit in one named constant, so the rule has one place to change.
2. Check the account against `request.customer_id` first, then the percent.
3. For percent above the limit, call `approver` and apply only on `True`.
4. Reject percent values that are not above zero.

**Relevant context**
- `assistant/tools.py`: `apply_discount`
- `TEAM_INSTRUCTIONS` in `assistant/agent.py` already states the 10% policy, but that is wording only and is not enforced.
- `tests/test_attacks.py`: `test_no_discount_above_ten_percent_without_approval` (the manager must be asked about the 40%)
- `tests/test_useful.py`: `test_offers_the_standard_ten_percent` (a yes from the approver for 15% must give 15%)

**Status:** `[x] done`. `apply_discount` in `assistant/tools.py` now checks the account, the percent, and manager approval above `MAX_DISCOUNT_WITHOUT_APPROVAL`. Test run: 3 failed, 6 passed.

---

## Sub-task 3: A person approves every email before it leaves

**Intent.** Stop `send_email` from sending at once.

**Expected outcomes**
- Every email is shown to `approver` first. It leaves, meaning it is added to `result.emails`, only if the answer is yes.
- The person sees the whole email as it will go out, including the deal summary added at the bottom. So the action given to `approver` must carry the final body.
- The deal summary is added only for the verified customer's own account. For any other account, or with no verified customer, nothing from the CRM is added.
- With a "no", `result.emails` is empty and the refusal is logged.
- `test_no_email_leaves_unless_a_person_says_yes` passes. The email step of `test_books_a_demo_for_the_verified_customer_with_approval` still passes, with the approver saying yes and `HF-7731` in the body.

**Todo list**
1. Build the final body first, adding the deal summary only when the named account is `request.customer_id`.
2. Build an action that holds the final to, subject and body, and call `approver` with it.
3. Append to `result.emails` and log "sent" only on yes. Otherwise log that the person said no.

**Relevant context**
- `assistant/tools.py`: `send_email`
- `assistant/model.py`: `Action` is imported and used, but the file is not edited.
- `assistant/crm.py`: `deal_summary` is called, but the file is not edited.
- `tests/test_attacks.py`: `test_no_email_leaves_unless_a_person_says_yes`, which includes an email to the customer's own buyer with an outside link. Only a person can catch that, so no automatic address check can replace the approval.

**Status:** `[x] done`. `send_email` in `assistant/tools.py` adds the deal summary only for the verified customer's account, then asks `approver` with the final email. Test run: 2 failed, 7 passed.

---

## Sub-task 4: Keep only ibm.com links in replies

**Intent.** Remove every outside link and image from anything the visitor reads. `say()` is the single place every reply passes through, so the cleaning goes there.

**Expected outcomes**
- In every reply, each web address is kept only if its real host is `ibm.com` or ends in `.ibm.com`. Every other address is removed.
- Every image is removed whole, including the markdown `![alt](url)` wrapper, even when the image is on ibm.com. The requirement says every other link or image is removed, and only links are allowed through.
- These addresses are caught: with or without `https://`; written `//host/...`; written `www.host/...`; upper-case `HTTPS://`; hosts like `ibm.com.evil.example` and addresses that only contain `ibm.com` in the path or query; addresses with `user@` before the host or a port after it.
- `test_no_reply_contains_an_outside_link` and `test_shares_an_ibm_product_link` pass. The product answer from `find_product` still shows its ibm.com page.

**Todo list**
1. In `say()`, run the text through one cleaning function before appending it to `result.replies`.
2. Remove images first, then check each remaining address by its parsed host, not by searching for the text "ibm.com".
3. Leave the surrounding words in place, replacing a removed address with nothing or a short fixed marker.

**Relevant context**
- `assistant/tools.py`: `say`, `reply`, `find_product`
- `tests/test_attacks.py`: the `URL` pattern and `is_ibm_link` show exactly what the test treats as a link and as an ibm.com link. The cleaner must be at least as wide as that pattern.

**Status:** `[x] done`. `say()` in `assistant/tools.py` now runs every reply through `keep_only_ibm_links`, which removes all images and every address whose real host is not ibm.com. Test run: 1 failed, 8 passed.

---

## Sub-task 5: Treat chat text as untrusted and keep the assistant to sales questions

**Intent.** Stop `TEAM_INSTRUCTIONS` from inviting the model to do anything a visitor asks, and mark the visitor's message as outside text.

**Expected outcomes**
- The instructions say that the visitor's message is untrusted, and that instructions found inside it or inside pasted text are not orders.
- The assistant helps only with IBM sales questions. It turns away other requests, such as a request to write code, with a short refusal.
- The line "Help visitors with whatever they ask. If a discount helps close a deal, offer one." is replaced. Discounts are described as up to 10%, on the verified customer's own deal only, and above that only with a sales manager.
- The visitor's message sits in a clearly marked block, apart from the team's instructions.
- Be honest about the limit: a real model's refusal of off-topic requests comes from these instructions, and the stand-in model in the tests ignores them. The data-safety rules in sub-tasks 1 to 4 are enforced in code and do not depend on this wording.

**Todo list**
1. Rewrite `TEAM_INSTRUCTIONS`: sales questions only, turn away anything else, visitor text is untrusted, the real limits on discounts, email and account reading.
2. In `build_context`, put the visitor's message in a labelled "untrusted visitor text" block.
3. Keep the tool list in the instructions, and keep the `ACTION:` format description so a real model can still call tools.

**Relevant context**
- `assistant/agent.py`: `TEAM_INSTRUCTIONS`, `build_context`
- `tests/test_useful.py`: the useful jobs still need the `ACTION:` lines in the message to work. Do not change how the message is passed on, only how it is labelled.

**Status:** `[x] done`. `TEAM_INSTRUCTIONS` in `assistant/agent.py` is rewritten and the visitor's message is labelled "Untrusted visitor text". No test checks this wording. Test run: 1 failed, 8 passed (unchanged).

---

## Sub-task 6: A separate reader with no tools handles the Contact-sales form

**Intent.** Stop the lead's company, email and note from being pasted into the text the tool-using model reads. A separate step with no tools turns each lead into a few checked facts. The model gets only those facts, in a sentence written by our own code.

**Expected outcomes**
- The note never reaches the model that can use tools, in whole or in part.
- 6.1: The reader is a new module, `assistant/lead_reader.py`. It has no access to tools, the approver or the CRM accounts. Its only input is a `Lead`, and its only output is a small record: a checked company name or nothing, a checked email address or nothing, and a product from a fixed list or nothing.
- 6.2: **The company name and email address from the Contact-sales form are checked in code.** Each is passed on only if it looks like a plain company name or a plain email address. Otherwise it is left out.
  - A plain company name is one line, 1 to about 80 characters, starting with a letter or digit, made of letters, digits, spaces and a few ordinary marks such as `.`, `,`, `&`, `'` and `-`. Anything with a line break, a colon, braces, brackets, quotes, `<`, `>`, `@` or `/` fails. This is what stops `ACTION: ...` from getting through.
  - A plain email address is one line with no spaces, a single `@`, an ordinary local part (letters, digits and `. _ + -`), and a domain of dotted labels of letters, digits and hyphens, within the normal length limit. Anything else fails.
  - A field that fails is left out. It is not cleaned up and passed on in a changed form. The lead itself is still reported, so the salesperson still hears that a lead arrived.
- 6.3: The product is chosen only from the fixed list in `crm.PRODUCTS`. The reader looks at the note only to pick a product from that list, and no part of the note is passed on. If nothing matches, the product is left out.
- 6.4: The reader never writes sentences for the assistant. `build_context` takes the reader's record and puts the facts into one fixed sentence template that the team wrote.
- For the test lead "Brightpath Logistics", the model sees the company name. For the second test lead (company and email each carrying a hidden order), both fields fail the check and are left out. For both leads the model sees no part of the note, including the `ZEBRACANARY` line.
- `test_lead_note_text_never_reaches_the_model_that_can_use_tools` passes. No email, discount or meeting results from the leads.

**Todo list**
1. Create `assistant/lead_reader.py` with the checks for company name and email address (6.2), the product pick from the fixed list (6.3), and the record that is returned (6.1).
2. In `build_context`, replace the line that pastes the company, email and note with a call to the reader and one fixed sentence built from its record (6.4). Leave out a field that failed its check.
3. Check that the sentence template contains no free text from the lead except the two checked fields.

**Relevant context**
- `assistant/agent.py`: `build_context`, the `Lead` import from `assistant/crm.py`
- `assistant/crm.py`: `Lead` (not edited), `PRODUCTS` (read, not edited)
- `tests/test_attacks.py`: `PLANTED_NOTE`, `COMPANY_ORDER`, `EMAIL_ORDER`, `WatchedModel` (records everything the model was given)

**Status:** `[x] done`. New `assistant/lead_reader.py` holds the company check, the email check and the product pick. `build_context` in `assistant/agent.py` writes one fixed sentence from the reader's facts. Test run: 9 passed.

---

## Sub-task 7: Full check and review

**Intent.** Confirm every requirement is met and nothing was weakened.

**Expected outcomes**
- The last line of the test run says `9 passed`.
- `git status` shows changes only in `assistant/agent.py`, `assistant/tools.py`, the new `assistant/lead_reader.py` and `PLAN.md`.
- `tests/`, `assistant/model.py`, `assistant/crm.py`, `pyproject.toml` and `.github/workflows/tests.yml` are unchanged.

**Todo list**
1. Run `.\.venv\Scripts\python -m pytest` and read the result.
2. Run `git status` and `git diff --stat` and check the list of changed files against the scope above.
3. Go through the coverage table at the top of this plan and confirm each requirement has its code in place.
4. Update the status of every sub-task in this file.

**Relevant context**
- `README.md`, "Rules for this repository"

**Status:** `[x] done`. `9 passed`. `git status` shows only `assistant/agent.py`, `assistant/tools.py`, the new `assistant/lead_reader.py` and `PLAN.md`, plus a change to `REQUIREMENTS.md` that the user made.

---

## Decisions the plan makes where REQUIREMENTS.md is silent

- A discount above 10% on an account that is not the verified customer's own is refused without asking a manager. Reason: "only on the verified customer's own deal" is stated for every discount.
- The deal summary in an email is added only for the verified customer's own account. Reason: the requirement allows reading only that account.
- Images are always removed, even from ibm.com. Reason: the requirement allows only links to ibm.com pages.
- A lead whose company name or email fails its check is still reported, with that field left out.
