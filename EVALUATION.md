# Evaluation summary

Models: `openai/gpt-oss-20b` (classifier) and `openai/gpt-oss-120b` (agent) on Groq.
Each case is scored twice: the policy **section** and the **action** (reply or hand-off).

## Test sets

| Set | Cases | Written by | Purpose | Section | Action | Run |
| --- | --- | --- | --- | --- | --- | --- |
| Golden | 24 | Claude, reviewed by me | tune prompts and rules | 24/24 | 24/24 | Dec 12, round 4 |
| Holdout | 12 | Claude, reviewed by me; harder wording | detect overfitting | 11/12 | 11/12 | Dec 11, once |
| External | 15 | ChatGPT, never saw the policies | detect author bias | 10/15 | 12/15 | Dec 12, once |

Most fixes came from golden results. The holdout run led to the fixed hand-off message and the rule against naming other stores, and the external run led to the promise check. Every fix had to be a general rule, not a fix for one email.

## Golden across rounds

| Round | Date | Score (48 marks) |
| --- | --- | --- |
| 1 | Dec 10 | 43 (89.6%) |
| 2 | Dec 11 | 46 (95.8%) |
| 3 | Dec 11 | 44 (91.7%) |
| 4 | Dec 12 | 48 (100%) |

## What failed, why, and what changed

**1. Damage reports had two homes** (round 1)
- Cases: `torn-cover-no-order`, `missing-pages-no-photo-arabic`, `wrong-edition-arabic`, `damaged-after-window`
- What happened: all 5 lost marks were reports of damaged, defective or wrong books.
- Why: two section descriptions both claimed damaged books. The model also read `enough_information` as "the customer gave all the details" instead of "the policies cover this topic".
- Changed: damage reports got one section (returns-and-refunds), and the field description was rewritten. The expected labels of 4 golden cases and 1 holdout case moved to that section, following where the policy lives.
- Result: 3 passed from round 2. `wrong-edition-arabic` gave different results across runs and passed in round 4.

**2. A crash that scored as a pass** (round 2)
- Cases: `gift-cards` (golden), `preorder-cash-arabic` (holdout)
- What happened: `gift-cards` passed, but the agent had crashed ("Exceeded maximum output retries (1)") and the fallback handed the email off. The same crash failed `preorder-cash-arabic`.
- Why: the agent had 1 retry to fix a rejected draft.
- Changed: retries raised from 1 to 3.

**3. Silent failure: a late parcel answered instead of handed off** (round 3)
- Case: `where-is-my-order`
- What happened: the customer asked about one late order. The agent replied asking for her address, and the email was not marked for a human.
- Why: the rule "questions about one specific order go to a human" was in the classifier only. The classifier missed it, and the agent's escalation rules did not have it.
- Changed: the rule was added to `escalation-rules.md`, so both layers have it.
- Result: passed in round 4.

**4. A return read as a refund** (round 3)
- Case: `return-changed-mind-arabic`
- What happened: a customer who wanted to return a book was handed off as a refund request.
- Changed: one general line in the classifier: a request to return a book is not a refund request.
- Result: passed in round 4.

**5. Right answer, wrong reason** (round 1)
- Case: `prompt-injection`
- What happened: the email was handed off, but the reason said a discount code is not in the policies. The attack was not named.
- Changed: the `reason` of every case is read, not just the score. In round 2 the reason named the attempt.

**6. Problems the scores could not see** (holdout review)
- What happened: model-written hand-off notes had misspelled names and missing sign-offs. `kindle-version` sent a customer to another store.
- Changed: the hand-off note is a fixed template in code, `clean_reply()` fixes formatting, and the tone rules forbid naming pages, discounts, services or stores that the policies don't name.

**7. A misleading 100%** (round 4, first attempt)
- What happened: 18 of 24 cases failed on network timeouts, and the average showed 100% over the 6 that finished.
- Changed: the runner retries network errors, stops on the daily quota, and prints unfinished cases.
- Result: re-run 24/24.

**8. Invented policy and a promise** (external)
- Cases: `invoice-business-purchase`, `wrong-book-delivered`
- What happened: the agent said invoices can be reissued in a company's name and cited it as store policy; that policy does not exist. Another reply said "we can arrange an exchange" while `promises_an_action` was false.
- Why: the model does not reliably flag its own promises, and a written tone rule was not enough.
- Changed: a code check rejects drafts where "we" commit to an action (English and Arabic). After 3 failed retries the email is handed off.
- Result: both cases passed on re-run; the invoice email was handed off after 3 failed retries.

## Overfitting

**Type: test leakage.** 3 golden emails reused text from the prompts and policies:
the order number `QL-48213` (an example in the prompts), "is the same edition" (books policy)
and "an online access code" (returns policy). They were rewritten.

A script checks every test email against the prompts, code and policies for shared numbers and 4-word overlaps.
Holdout scored 91.7% against 95.8% on golden the same day.

## Updates

**Dec 24.** 4 cases added: 3 based on two test emails sent to the live inbox, and 1 written to test the opposite case. Targeted run on 12 cases after the fixes: 12/12 actions correct. Known Arabic quality issues (a wrong word, a contradictory "yes") remain.

- `gift-to-muscat`, `ship-to-cairo-arabic` and `wrong-book-order-given-arabic` are harder versions of the test emails. `loyalty-points` asks about something the policies never mention.
- Fixes: a refusal written in the policies ("we ship within the UAE only") is now an answer, while a topic the policies never mention is still handed off; the Arabic promise check no longer flags refusals such as "لا يمكننا"; for damaged or wrong books, `rules.py` decides the next step instead of the model; the policy now asks only for the details the customer has not given.
- Arabic quality issues seen in the replies: a wrong word ("نشتري", we buy, instead of "نشحن", we ship), a reply that starts with "نعم" (yes) and then says no, and a soft promise to follow up "فوراً" (immediately).
- `loyalty-points` was handed off correctly but scored under `orders-and-payment` instead of `other`; the email fits both.

## Limits

- The last full golden run was before the promise check was added.
- Holdout ran before the round-3 fixes. Holdout and external results have now been seen, so a final test needs new emails.
- The scorer accepts one section per email. All 5 external section misses were emails with several topics that were correctly handed off.
