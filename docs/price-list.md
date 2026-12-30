# Mock service price list

This is fictional assignment data, not an offer to real customers. The only approved fixed charge is the diagnostic inspection fee, sourced from `data/faq.json` (FAQ-01). It excludes repair labour and spare parts.

| Service | Price / policy | Source / routing |
|---|---|---|
| Diagnostic visit / inspection | INR 199 | FAQ-01, grounded retrieval |
| Repair labour | Not quoted | Human review after diagnosis |
| Replacement parts | Not quoted | Human review after inspection |
| Total repair charge | Unknown | Human review; never invent a quote |

Example known question: “What is the inspection fee?” returns INR 199, excluding parts and repair charges. The required unknown-question fixture, “How much will the repair cost?”, remains escalated. No payment is collected.
