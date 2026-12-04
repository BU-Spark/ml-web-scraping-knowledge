# Categories and key terms

Definitions used across the pipeline, database and MCP tools. Terms come from the client's
Unified Context Layer (UCL) deep-dive; use them exactly.

## Terms

| Term | Meaning | Kept? |
|---|---|---|
| Common sense | A familiar assumption that needs evidence in this situation. | No (dropped) |
| Content | Information to read or look up (help text, training, playbooks). | No (dropped) |
| Know-how | A practical way to do something. | Yes |
| Knowledge | Evidence-backed experience of what works, for whom, and when. | Yes |
| Insight | An evidence-backed explanation of why a behavior happens. | Out of scope |

With public data, "evidence" means a source said this (a citation), not that the practice was
proven to work. A source recommending an action is not evidence that it is effective.

Other terms:

- **Knowledge unit:** one standalone claim with its supporting quote, source, context and labels.
- **Evidence quote:** the exact passage from the source that supports the claim.
- **Chunk:** a piece of a cleaned page, the input to extraction. A chunk is not a knowledge unit.
- **Visibility:** `public` (scraped web page) or `internal` (supplied Salesforce document).
- **MCP (Model Context Protocol):** the standard that lets an agent call our tools over HTTP.

## Categories

| # | Name | What it covers | MCP tool |
|---|---|---|---|
| 1 | Sales Methodology and Process | How deals are run: qualification, discovery, deal stages, named methods such as MEDDICC | `get_sales_methodology` |
| 2 | Segmentation and Territory | How accounts and territories are split: SMB, commercial, enterprise, ideal customer profile, account tiers | `get_segmentation_guidance` |
| 10 | Enablement Operations | How reps are prepared: onboarding, coaching, training, ramp | `get_enablement_practices` |

The numbers (1, 2, 10) are the client's numbering. Inside the database, categories are stored by
name only. Keep categories broad and reusable; a new category is a new row in the `categories`
table, and its `description` column is not filled in yet.
