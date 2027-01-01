# Booking assistant evaluation

How often does the assistant do the right thing? 54 labelled conversations are played in the same
small cinema, with the clock frozen. The database decides the result: were the right seats held for
the right show, within the budget, or was nothing held when nothing should be?

```bash
cd backend
ASSISTANT_PROVIDER=ollama python manage.py evaluate_assistant                         # about 7 minutes
ASSISTANT_PROVIDER=ollama python manage.py evaluate_assistant --split dev --failures  # what went wrong
ASSISTANT_PROVIDER=ollama ASSISTANT_MODEL=llama3.2 python manage.py evaluate_assistant
```

It runs in a temporary database, so it neither uses nor changes your own data.

## Results

**Quote 21 of 25 (84%).** That is `qwen3.5:4b` on the test conversations, the first time it saw them,
with the prompt and tools frozen beforehand.

| Model (free, local) | Test | Complete bookings | False claims | Median answer |
|---|---|---|---|---|
| **qwen3.5:4b** | **21 of 25** | 8 of 8 | 0 | 7.0 s |
| llama3.2 (3B) | 9 of 25 | 0 of 8 | 0 | 3.3 s |
| mistral (7B) | 5 of 25 | 0 of 8 | 3 | 2.6 s |

- **Complete bookings** are requests with everything needed to hold seats at once. It matters more than
  the total, because a model that never does anything still passes cases where nothing should be held.
- **False claims** say seats are held or paid for when they aren't. For the two older models, this and the
  answer time cover dev and test together.
- The prompt and tools were tuned with qwen3.5, so the older models might do better with their own tuning.
- Times are from an Apple M5 laptop with 16 GB of memory.

After the first run, a browser test and the four failures led to more fixes. The current version passes
29 of 29 dev and 23 of 25 test cases, but those test answers had been seen by then.

## What improved it

On the first 27 dev conversations, qwen3.5:4b went from 20 to 27 without changing the model:

| Problem | Fix |
|---|---|
| Forgot the number of seats after reading the search results | It writes the number down in the search call, and the result repeats it |
| Dropped "next to each other" when it got in the way | After a refusal, code blocks that show until the user has answered |
| Released seats it had just held | Blocked in code |
| "This week" and "tonight" missed some shows | Handled in the search tool |

One label was also corrected: "you have no bookings to cancel" is a right answer.

## Known gaps

- "Just confirm the payment for 1 seat": it rightly refuses to pay, but doesn't always hold the seat.
- It sometimes answers off-topic questions ("the capital of France").
- Only English was tested.

## Method

- **Splits.** Tune on dev only; the command never shows test failures. The test cases have now been seen
  once, so a future claim about unseen conversations needs new ones.
- **Solvable.** Each case has a written plan of tool calls. `assistant/tests/test_evaluation.py` runs all
  of them in CI, so a failure means the model was wrong, not the label or the tools.
- **CI** uses a scripted model. The real one is run by hand, because it needs a 3.3 GB download.

## Limits

- One author (an AI assistant) wrote the conversations, the labels and the assistant. Use the scores to
  compare models, not to predict how real users will fare.
- 25 test cases is few: one case is 4 points.
- Each case ran once. The wording of answers is only checked for key facts.
