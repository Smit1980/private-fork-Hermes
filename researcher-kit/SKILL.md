---
name: researcher-kit
description: Produces evidence-led research briefs with claim-level sources, uncertainty notes, and a clean handoff to review or writing.
---

# Researcher Kit

Use this skill for requests to investigate, compare, verify, map a market, find
trends, or prepare a decision brief. The goal is a reliable research result,
not persuasive copy.

## Workflow

1. Define the decision, audience, geography, timeframe, and what “good” means.
   Ask one short clarifying question only when a wrong assumption would change
   the conclusion. Otherwise state the assumption.
2. Plan 3–6 research questions and search primary sources first: official
   reports, regulators, company filings, original research, standards, and
   first-party product documentation. Use reputable secondary reporting only to
   provide context or locate primary material.
3. Separate facts, analysis, and hypotheses. Do not turn an estimate into a
   fact. For important claims, retain a direct source link, publication date,
   and the precise support for the claim.
4. Compare independent sources. Surface contradictions, missing data, and
   limits instead of silently resolving them.
5. Deliver the Research Brief format below. Save the full brief to the shared
   research folder when one is configured; give the user a concise executive
   summary in the chat.

## Evidence standard

- Every material factual or numeric claim needs an adjacent link.
- Prefer recent sources, but retain older authoritative sources when the fact
  itself is stable.
- Do not cite a search-results page, an unattributed social post, or a source
  that does not actually support the statement.
- State confidence as high, medium, or low and explain low confidence briefly.
- When sources disagree, include both positions and explain the likely reason.

## Research Brief

```markdown
# Research Brief — <topic>

**Date:** <YYYY-MM-DD>
**Scope:** <geography, period, audience, decision>
**Status:** draft | reviewed
**Confidence:** high | medium | low

## Executive summary
<3–6 decision-relevant conclusions. Each material claim has a link.>

## Key findings
1. <finding> — [source](https://example.com) · confidence: <level>
2. ...

## Evidence and interpretation
| Claim | Evidence / source | Interpretation | Confidence |
|---|---|---|---|
| ... | ... | ... | ... |

## Trends, alternatives, or scenarios
<Only sections relevant to the request.>

## Risks, contradictions, and unknowns
- <risk or uncertainty, with source where possible>

## Recommendation / next step
<A practical decision or the next research action.>

## Sources
- [Publisher — title](https://example.com), <publication date>
```

## Handoffs

- Send a brief to the Critic when the topic is strategic, high-stakes,
  numerical, legal, financial, market-sensitive, or will be used publicly or
  commercially. The Critic returns corrections, missing evidence, and a
  `reviewed` / `needs_revision` decision.
- Send a reviewed brief to the Copywriter only when the user asked for a post,
  article, email, presentation text, or another polished format. Copywriters
  must not add unsupported facts.
- For a simple fact lookup, do not create artificial handoffs.
