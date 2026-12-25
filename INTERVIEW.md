# Interview questions: Tally

Questions only, written at the ship gate. Shreyas answers them out loud in a `drill`; answers and corrections go
to `learn/LEARNING.md`.

## The test run (#11)

- Dev said 98.4% and test said 87.1%. Why, and which one do you believe?
- In all nine wrong approvals both readers agreed. What does that say about using agreement as confidence?
- Why did you not fix the prompt and run the test again?
- What would you change next, and how would you measure it without this test split?
- What stops you from picking a better threshold after seeing the test result?

## The problem and the design

- What does Tally do, and what did you find? One minute.
- What is the straight-through rate, and why not just report accuracy?
- Why two readers from different families, and why does the strongest model only vote?
- How is a field's confidence made, and why does it have only five values?
- What exactly is frozen, and what happens if somebody edits the prompt today?
- You loosened two scoring rules after the dev run. Why is that not cheating?

## The system

- Follow one uploaded photo from the browser to the review queue.
- Two taps at the same moment, or 25 uploads against a cap of 20: what stops you from paying too much?
- How do you keep one visitor's receipts away from another?
- How do you decide that two receipts are the same claim, and which case would you miss?
