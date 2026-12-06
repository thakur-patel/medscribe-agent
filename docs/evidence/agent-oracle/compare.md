### Headline (synthetic, agent-drafted dev cases; v3 is experimental)

| config | pipeline | model | cases x repeats | field P | field R | med exact v2 | med exact v3 | invented | cost USD/case | latency s med / p95 | failed | LLM / tool calls per case |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| oracle_single | agent_single | oracle (gold replay, no model call) | 48 x 1 | 1.000 | 0.898 | 0.736 | 0.736 | 0 | 0.00000 | 0.0 / 0.0 | 0 | 1.312 / 15.333 |
| oracle_team | agent_team | oracle (gold replay, no model call) | 48 x 1 | 1.000 | 0.898 | 0.736 | 0.736 | 0 | 0.00000 | 0.0 / 0.0 | 0 | 4.667 / 15.708 |

### Per section (field precision / recall pooled over cases; medication exact v2; mean over repeats)

| config | intake sections | medications | diagnosis, investigations, advice, follow-up |
|---|---|---|---|
| oracle_single | P 1.000 / R 0.858 | P 1.000 / R 0.908, exact 0.736 | P 1.000 / R 0.966 |
| oracle_team | P 1.000 / R 0.858 | P 1.000 / R 0.908, exact 0.736 | P 1.000 / R 0.966 |

### Trajectory checks (agent runs only)

| config | runs | ended by finish | budget runs out | repeated calls (runs) | denied calls | rejected proposals per case | replan triggers | runs replanned |
|---|---|---|---|---|---|---|---|---|
| oracle_single | 48 | 48 of 48 agent loops | 0 | 0 (0) | 0 | 0.438 | {} | 0 |
| oracle_team | 48 | 161 of 161 agent loops | 0 | 0 (0) | 0 | 0.438 | {'unrecognised_medicine': 17} | 17 |
