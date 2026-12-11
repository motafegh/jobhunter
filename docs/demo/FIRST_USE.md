# Try JobHunter offline

With JobHunter installed, run this command in the same Python environment.

```bash
python -m jobhunter.first_use_demo
```

Open the loopback URL printed in the terminal. The demo starts with an empty
temporary profile and a free port. It uses built-in fabricated pages and
discards the profile on normal shutdown with **Ctrl+C**. Your usual
configuration and database are outside the demo.

1. Open **Jobs → Quick Add**. Search for `demo python` with the default one
   page and two details. When it finishes, return to **Jobs**. Use **Save for
   later** on both the English and Persian postings.
2. Open **Shortlist**, select the two postings and choose **Compare selected
   jobs**. Read their original descriptions, then enter and save a short
   comparison note about the different work arrangements.
3. Open the Persian posting, **کارشناس خودکارسازی پایتون**. In **Review
   checklist**, add a task and choose today as your private due date. Open
   **Employer deadline** and record the date shown in **Captured valid-through
   field**. **Weekly planning** now shows the two dates in separate sections.
4. Choose **Set aside** on the Persian posting. From **Quick Add**, search
   for `demo python update` to load a revised copy of that posting. It now
   describes hybrid work and shows a later employer deadline.
5. Open **Shortlist → Set-aside postings**. The original saved deadline shows
   **Changed source**. Follow **Recheck deadline source** to see the new
   posting and the original saved date. Return to the set-aside list and
   select **Bring back**. Weekly planning shows the task and the original
   date again, with the deadline still flagged for recheck.

## Review job requirements

After step 1, open either posting from **Shortlist**, then choose
**Review job requirements** on its detail page. The preview shows the
retained original passages grouped into duties, required, preferred,
and unclear/other qualifications. Other original passages are expandable.
The English posting intentionally has a board education value
(Bachelor's degree) and prose that says a degree is not required.
The Persian posting retains its required experience-or-familiarity wording.
These labels are provisional, not accepted analysis; no model is called.

After step 4, revisiting the earlier Persian preview URL refuses the stale
source revision. Return to the detail page and reopen the preview to read
the new revision. Missing or unverified retained HTML yields an explanation,
not a new fetch. The demo never contacts the actual board.

## Search the original posting text

In **Quick Add**, search for `demo python` with **Full details** set to **6**
to load the complete fabricated catalog. In **Jobs**, enter `remote` in
**Original posting text** and choose **Filter**. The excerpt shows why the
remote role and the support role appear together. The support description
says remote work is unavailable.

Search `به صورت حضوري` to match the original Persian wording
`به‌صورت حضوری`, including its saved spelling and spacing. After the
source update in step 4, search `ترکیبی` to find the revised posting.
The archive sample has no stored description and is skipped in phrase
searches. Open **Read original description** to see a match in full context.

## Reopen and review a saved search

1. Start a fresh demo. Use **Quick Add** with `demo python` and **Full
   details** set to **6**.
2. On **Jobs**, enter `پایتون` in **Original posting text** and choose
   **Filter**. Open **Save this search**, enter a name, and choose **Save
   search**. Review the two initial matches and select **Mark reviewed**.
3. Return to **Quick Add**. Use `demo search update` with **Full details**
   set to **6**. Then reopen your search from **Jobs → Saved searches**.
4. The archive job now **matches**, the automation posting **has a
   different stored revision** and still matches, and the analyst
   posting **no longer matches**. Open **Compare retained source**
   on the latter two to see the old and new employer text.
5. Choose **Mark reviewed** once you have reviewed the changes. Reopen
   the search to see that the same local results produce no new changes.

A review covers the complete matching local result set up to 500 postings.
If a search exceeds that limit, open it in **Jobs** and narrow the filters.
Being absent from the result set can reflect a local filter or source change.

## Walkthrough check

The implementing AI assistant walked through the rendered pages and submitted the
local forms. The **Compare requirements** view was empty with source-only
samples and offered no direct route to their offline comparison. Its empty
state now explains how to save two postings and links to Shortlist.

```bash
python -m pytest -q -W error tests/test_first_use_demo.py
```
