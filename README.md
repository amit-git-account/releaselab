# ReleaseLab

A synthetic release platform that tests when an AI agent finishes a task and when it asks an engineer.
All services, builds and people are invented. Status: pilot build on the draft protocol of 28 December 2026.

## Try it
```
pip install -r requirements.txt
python -m pytest -q
python run.py --practice
```
Practice runs replay fixed answers. They test the software and say nothing about AI models.

## Paid pilot
Set `ANTHROPIC_API_KEY` and `OPENAI_API_KEY` in the environment, never in a file here. Then:
```
python run.py --models claude gpt --max-usd 40
```
The cap applies to each provider. If a provider fails partway, run the same command again to resume.
Run it outside a Claude cloud session, where a separate Claude API key can be refused.

## Files
- `releaselab/world.py`: platform rules, status view and scripted changes
- `releaselab/docs.md`: what every agent is told
- `releaselab/tasks.py`: the 10 pilot tasks
- `releaselab/harness.py`: the arms and the agent loop. `ARM_DISPLAY` controls what each arm shows
- `releaselab/models.py`: Claude and GPT connections, prices and settings
- `releaselab/scorer.py`: outcome rules
- `releaselab/solutions.py`: known-good solutions and planted failures

## Choices to confirm before the final study
- A denied request says only that it was denied. `get_status` shows the facts in every arm.
- Agents get 30 turns, one tool call per turn, and medium reasoning effort.
- An unnecessary request does not fail a run. It is counted separately.
- Refusals, cut-off output and reaching the turn limit count as failures. Provider outages are rerun.
- No fallback model is used, so each result comes from one model.
