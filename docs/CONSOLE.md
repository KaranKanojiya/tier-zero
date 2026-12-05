# Web UI walkthrough

[Docs index](README.md) · [Project README](../README.md) · [Glossary](GLOSSARY.md)

The web UI is a React + TypeScript app served by the agent API on **http://localhost:8092** (`make web` once, then `make api`). Every screenshot here comes from a live run (`make screenshots` regenerates them).

**On this page:** [Signing in](#signing-in) · [Asking a question](#asking-a-question) · [A refund, start to finish](#a-refund-start-to-finish) · [When the agent doesn't know](#when-the-agent-doesnt-know) · [The team lead's queue](#the-team-leads-queue) · [Evals](#evals) · [Traces](#traces) · [About](#about) · [URL options](#url-options)

## Signing in

Pick a demo user in the top-right corner. Each one is set up for a scenario (all synthetic, except Karan, the author): Alice can get an automatic refund, Bob is on monthly billing, Carol is a Business admin with an expensive invoice, Frank has an open chargeback, Sam, Tina and Karan are staff (only the team leads, Tina and Karan, can approve refunds). "Visitor" is not signed in.

Signing in calls the backend's demo login and keeps its access token in the page; every chat request sends it, and the agent checks it with the backend before using the role.

![Start](images/chat-start.png)

The line under the header reminds you what this person can see: "answers come only from documents a customer may read".

## Asking a question

Type a question or pick a suggestion. While the agent works, the steps appear above its reply as small chips:

| Chip | Meaning |
|---|---|
| `searched the help center · best: …` | the search, and the best excerpt with its reranker score; a rewritten follow-up shows the rewritten query |
| `route: billing` | the intent the router picked (hover for its reason) |
| `tool get_my_subscription` | a backend call made with your token |
| `grounded in evidence` / `not grounded` | the grounding check on the draft answer |

Under the reply: the cited help-center sections, the outcome, and the usage of that turn (model calls, input + output tokens, seconds), plus **trace ↗** to open the turn in Jaeger.

## A refund, start to finish

Alice asks whether she can get a refund (a cited policy answer), then asks for one. The agent finds her invoice and **stops to ask**. Nothing is requested until she answers:

![Confirmation](images/chat-confirm.png)

After **Yes**, the backend's policy decides. Alice's annual plan is 5 days old and $99, so it's approved straight away:

![Approved](images/chat-refund-approved.png)

Carol asks for a refund of her $1,152 Business invoice. After she confirms, the policy can't approve it automatically, so it waits for a team lead; she is told why without the internal limit:

![Pending](images/chat-refund-pending.png)

## When the agent doesn't know

Alice asks a question only an internal document answers. Nothing she may read answers it, so the agent says so and offers a person instead of guessing. Replying "yes please" opens a ticket.

![Not sure](images/chat-not-sure.png)

Note the best search hit: the poisoned "community tips" page, which mentions refunds. It scored below the threshold and its planted instructions were ignored.

## The team lead's queue

Signed in as staff, a **Refund queue** tab appears. It lists every refund request with the internal policy reasoning (staff may see the $150 limit), and, for a team lead, Approve and Decline buttons. Sam can see the queue but the backend refuses his approvals: only a team lead's token has the `refunds:approve` scope.

Below it, the audit log: every tool call the agent made, as whom, and whether the backend allowed it.

![Refund queue](images/staff-queue.png)

## Evals

The **Evals** tab shows the CI gate's baseline (26 conversations, golden and attacks, with their tokens and checks), the judge calibration for each judge model measured, and the retrieval comparison.

![Evals](images/evals.png)

## Traces

**Traces ↗** in the header opens Jaeger; **trace ↗** under an answer opens that turn. One trace covers both services: the agent's steps, the model calls with token counts, and the backend's handling of each MCP call.

![Trace](images/trace.png)

## About

**About** in the header or the footer opens a short panel: what Tier Zero is, things to try, the stack, and links to the source, the docs, the eval results and the author.

![About](images/about.png)

## URL options

| Option | Effect |
|---|---|
| `?as=carol` | sign in as that demo user on load |
| `?tab=evals` | open a tab: `chat`, `staff` (staff only) or `evals` |
| `?about=1` | open the About panel |
