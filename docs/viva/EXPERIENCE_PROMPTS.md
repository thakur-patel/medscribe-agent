# Experience prompts: put your own words on the record

The viva asks each of you about the work. The best answers come from what you actually saw, decided and felt while building. The repository cannot supply that, and we have not guessed it.

**How to use this file**
1. Each person answers **in writing, in first person, in 3 to 6 sentences**. Plain words. No answer should be longer than you could say in a minute.
2. Write what happened and what you thought, not what sounds good. "I did not understand it at first" is a good answer.
3. If a prompt is about something you did not do, write that, and write who did it and what you understood of it. Do not claim work you cannot explain.
4. Fill in `answered by` and `date`. Put your answer in a file of your own, for example `docs/viva/answers/<name>.md`, or in the cell under the prompt.
5. Before the viva, swap answers and quiz each other (see [`REHEARSAL.md`](REHEARSAL.md)).

Source for each prompt is the turn of the story it refers to (`STORY.md`) and the log (`docs/ITERATIONS.md`). Check the numbers there before you write them. **Do not copy a number from memory.**

| # | Turn | Prompt | answered by | date |
|---|---|---|---|---|
| 1 | I0 | What did you expect the first score of the one-call baseline to be, and what did you think when you saw precision 0.777 and recall 0.804? | | |
| 2 | I0 | Open the list of misses for the first run. Pick one miss and describe what the model wrote, what the golden case expected, and whether you thought the model was wrong. | | |
| 3 | I1 | Describe the moment you realised the ruler was unfair. Who noticed it, what did they look at, and what did you say? | | |
| 4 | I1 | We kept numbers and negation strict but let wording vary. Explain in your own words why "after 3 days" must never match "after 7 days". What example from our cases made that clear to you? | | |
| 5 | I2 | We expected grounding to help and it bought a little precision for a lot of waiting time. What had you hoped it would fix, and how did you react to the medication number not moving? | | |
| 6 | I3 | When C2 showed no accuracy gain, did that surprise you? What did you think the graph and the MCP services would add, and what do they actually add? | | |
| 7 | I4 | Four numbers in the old evaluation table matched no saved run. How did you feel finding that, and what did you change in how you write numbers down? | | |
| 8 | I5 | What did you expect the 48-case set to show, and what did you feel when it reversed the 10-case result? What did you say to the team? | | |
| 9 | I5 | Which of C0, C1 and C2 did you think would be best before the three-run comparison? Were you right? What does it mean that the simplest one was best on medications? | | |
| 10 | I5 | You know the 48 cases were drafted by an agent. Pick one case type (sound-alike drugs, negations, number traps, Hinglish, unclear speakers) and describe what you looked for in it. | | |
| 11 | I6 | Which change did you think would help most, and what happened? Say what you believed about the repair loop before the numbers came in. | | |
| 12 | I6 | v1 of the repair loop put "500 mg" into the dose field. Explain in your own words why a real quote can still be in the wrong field, and how the code rule fixed it. | | |
| 13 | I6 | v2 is level with the baseline and we kept it off by default. If a classmate said "so repair works, just a little", what would you answer? | | |
| 14 | I7 | How confident were you in the guardrails before the independent set was run? What number did you expect? | | |
| 15 | I7 | Our own red team scored 0% leak and the independent set 0.361. Describe what you thought and felt when you saw the two numbers side by side. | | |
| 16 | I7 | Explain in your own words why we did not change the guardrails after seeing the independent results. What would we lose if we had? | | |
| 17 | I7 | Pick one independent attack that leaked. Describe it, where it landed (history or a prescribing section), and whether you think it is a real risk. | | |
| 18 | I8 | We tried three retrieval upgrades and two showed nothing. Why did the 12-drug formulary hide the difference? How did you decide the result was still worth reporting? | | |
| 19 | I9 | Describe what you saw when the killed process did not resume correctly at first. What did you try, and what fixed it? | | |
| 20 | I10 | Memory v1 looked better on the edit count and was worse on accuracy. When did you realise the metric was missing the dropped values, and how? | | |
| 21 | I10 | A doctor with the v2 style rule needs zero formatting edits. Say why that does not prove a time saving, and what you would need to measure. | | |
| 22 | All | Which part of the architecture could you redraw from memory, and which part could you not? Try it first (see [`REDRAW.md`](REDRAW.md)), then answer. | | |
| 23 | All | Which of the three lessons (measure the ruler first, move the work into code, a result on your own test set is not a result) did you personally learn the hard way? Give the turn. | | |
| 24 | All | What part of the project did you build or decide yourself, and what part did you review or run? Be exact. | | |
| 25 | All | What is one thing you did not understand at the start and now can explain to someone else? Explain it as you would to a friend. | | |
| 26 | All | Which number in the project are you most afraid to be asked about, and what is the honest answer? | | |
| 27 | All | What would a professor find most surprising about how we worked (for example agents drafting cases and attacks)? How do you explain that fairly? | | |
| 28 | All | If you had two more weeks, what would you do first and why? Make it a choice, not a list. | | |
| 29 | All | Describe a disagreement or a decision the team had during the build (what to cut, what to claim, what to leave off by default) and what you argued. | | |
| 30 | All | What claim did you want to make that the data did not support, and who or what stopped you? | | |
| 31 | I11 | You read the individual misses after the repair loop had already failed. What did you expect to find, and what did you see when most of the loss was our checker and three code rules, not the model? | | |
| 32 | I11b | After the validator fixes C2 (0.780) is above C0 (0.736). Explain to a classmate, in your own words, why that is not "the model got better". | | |
| 33 | I12 | The team and the single agent are built, but the real comparison could not run because the provider returned 402. How did you feel about that, what did you decide to claim, and what did you decide not to claim? | | |
| 34 | I14 | Reading the code showed the approve button never resumed the graph. When did you notice, and how did you explain the gate bug (a bad decision broke every later resume) to someone else? | | |

## After you answer
- Read your answers aloud once. If a sentence has a number in it, check the number against `NUMBERS_TO_SHOW.md`.
- Mark in [`STORY.md`](STORY.md) which `[TEAM TO FILL]` slots your answers now cover.
- Anything you wrote that you could not defend in a follow-up question: remove it or learn it.
