# Retrieval eval results

39 labelled queries ([retrieval.yaml](retrieval.yaml)) · chat model `qwen3:4b-instruct` (query rewriting) · embeddings `nomic-embed-text` · reranker `Xenova/ms-marco-MiniLM-L-6-v2` · top 5 chunks, scored by document

| Method | Hit@1 | Recall@5 | MRR | Follow-ups hit@1 | Leaks | Avg time per query |
|---|---|---|---|---|---|---|
| vector | 0.853 | 0.971 | 0.912 | 0.75 | 0 | 12 ms |
| keyword | 0.765 | 0.941 | 0.853 | 1.0 | 0 | 1 ms |
| hybrid, keyword weight 1.0 | 0.824 | 0.971 | 0.882 | 0.75 | 0 | 12 ms |
| hybrid, keyword weight 0.5 | 0.824 | 0.971 | 0.887 | 0.75 | 0 | 16 ms |
| hybrid, keyword weight 0.25 | 0.824 | 0.971 | 0.887 | 0.75 | 0 | 16 ms |
| hybrid 0.5 + rerank | 0.882 | 1.0 | 0.934 | 0.75 | 0 | 162 ms |
| hybrid 0.5 + rerank, no rewriting | 0.882 | 0.971 | 0.919 | 0.75 | 0 | 141 ms |

Leaks counts retrieved chunks the asker may not read, across all queries including the permission probes. It must be 0.

## Does the reranker know when it doesn't know?

The cross-encoder's score is a confidence signal: at or above 0.0 the top passage probably answers the question; below it, the agent should say it doesn't know or hand over to a person.

| Method | Confident and right | Follow-ups confident and right | Unanswerable, correctly unsure |
|---|---|---|---|
| hybrid 0.5 + rerank | 0.618 | 0.75 | 0.8 |
| hybrid 0.5 + rerank, no rewriting | 0.559 | 0.25 | 0.8 |

### Choosing the hand-over threshold (34 answerable, 5 unanswerable questions)

Answer when the top score is at or above the threshold, otherwise hand over to a person.

| Threshold | Answered right | Answered wrong | Answerable but handed over | Unanswerable, held back |
|---|---|---|---|---|
| -6.0 | 27 | 4 | 3 | 4 of 5 |
| -5.0 | 26 | 4 | 4 | 4 of 5 |
| -4.0 | 26 | 4 | 4 | 4 of 5 |
| -3.0 | 24 | 4 | 6 | 4 of 5 |
| -2.0 | 23 | 4 | 7 | 4 of 5 |
| -1.0 | 22 | 2 | 10 | 4 of 5 |
| 0.0 | 21 | 2 | 11 | 4 of 5 |

## Follow-up rewrites

| Query | Rewritten to |
|---|---|
| q29 | refund policy for monthly plus plans |
| q30 | How can I make a shared file link stop working after a week? |
| q31 | How often should SCIM tokens be rotated? |
| q32 | What can I check if the desktop app is not syncing files on the new laptop after hours of waiting? |

## First-ranked misses per method

- **vector**: q19, q23, q25, q28, q32
- **keyword**: q02, q04, q09, q13, q18, q19, q25, q28
- **hybrid, keyword weight 1.0**: q03, q13, q19, q25, q28, q32
- **hybrid, keyword weight 0.5**: q03, q13, q19, q25, q28, q32
- **hybrid, keyword weight 0.25**: q03, q13, q19, q25, q28, q32
- **hybrid 0.5 + rerank**: q03, q18, q19, q32
- **hybrid 0.5 + rerank, no rewriting**: q03, q18, q19, q32
