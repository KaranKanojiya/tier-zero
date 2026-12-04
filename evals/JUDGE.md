# Judge calibration

Judge model `qwen3:4b-instruct` on 32 labelled answers ([judge_set.yaml](judge_set.yaml)): for each question, one correct answer and one or more deliberately wrong ones (wrong number, contradicting policy, invented detail, missing main fact).

| Accuracy | Cohen's kappa | False passes (wrong answer judged correct) | False fails (correct answer judged wrong) | Time per item |
|---|---|---|---|---|
| 0.969 | 0.937 | 1 of 18 (0.056) | 0 of 14 (0.0) | 1.16 s |

## Disagreements

| Item | Label | Judge said | Flaw | Judge's reason |
|---|---|---|---|---|
| refund-timing-3 | wrong | correct | invented detail | The answer accurately states the reference's key facts—refunds arrive within 5 to 10 business days—and adds only consistent, non-contradictory information about the refund being an account credit for future use. |
