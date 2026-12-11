# Opt-in web review of job requirements

Base: `f004dd0`. User-authorized December 9 product increment.

## Workflow and authority

Shortlist → open saved posting → **Review job requirements**. The detail
page carries the current retained revision ID in the link. A focused,
loopback-only GET uses the existing `source_brief` service with
`all_evidence=True` and `expected_source_version`. No default source
brief classifier, production analysis, database schema, or provider route
changed. The preview itself opens SQLite read-only and reads the retained
HTML; it does not initialize stores, touch the operation queue, export,
translate, acquire, match, or accept facts.

The renderer separates board fields from employer wording, displays the
education conflict notice directly, and preserves original passages,
section headings, anchor IDs, alternative wording and explicit waivers.
Other extracted categories are available under a disclosure. An empty
group is not evidence that the employer has no such requirements.
Missing, stale, unparseable, or hash-mismatched source is explicitly
unavailable; no previous revision is silently substituted. Local source
currentness at read time is not a claim about live posting freshness.

## Verification

Focused run: **41 passed** with warnings treated as errors (source brief,
web requirements, first-use demo, web app/common/presentation/quick add/launcher).
Ruff passed on changed Python files.
Browser-route tests assert that the default detail does not invoke the
brief, the preview does not initialize stores or invoke analysis,
translation or acquisition helpers, database/evidence bytes and logical
state remain unchanged, untrusted text is escaped, the route is GET-only,
and access is refused in network mode and for non-loopback clients.
They cover missing HTML, changed HTML hash and stale revision.

Actual loopback Uvicorn walkthrough using the built-in temporary fabricated
demo profile. Quick Add used the existing mock transport only, then both
postings were saved and the actual detail-page preview links followed via
HTTP (not a visual browser inspection):

| Posting | Duties | Required | Preferred | Unclear/other |
| --- | ---: | ---: | ---: | ---: |
| demo-en, revision 1 | 1 | 1 | 1 | 2 |
| demo-fa, revision 2 | 1 | 1 | 1 | 1 |

English shows the reporting pipeline duty, SQL requirement, Docker
preference, Git with unclear strength and degree waiver. The board lists
Bachelor's degree; the original says A degree is not required.
Persian shows weekly Python reporting, experience-or-familiarity
wording in the original Persian (تجربه یا آشنایی با pytest), Docker
preference and Git of unclear strength. After the fabricated Persian
source update the old link refused the stale revision without displaying
older passages. Server terminated and temporary profile was disposable.

## Limits

The existing candidate classifier remains deliberately unchanged, with
no independent semantic generalization or B5/B6 promotion. During
fixture development an earlier arrangement-before-qualification layout
misclassified an English experience passage and a Persian unlabelled
working condition; this is a source-brief interpretation limitation, not
a web rendering disagreement. The demo uses explicit labeled conditions
and separate skill sections; the UI exposes original wording and
candidate status rather than claiming that all ads classify correctly.
No real source, CV, local production runtime, model or evaluator was used.
