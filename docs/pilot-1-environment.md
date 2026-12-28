# Pilot 1 environment

Read from Amit's Mac after the pilot on 28 December 2026. That thread reports that no packages were installed or updated after the first setup.

- Runs: 120, finished 20:54 to 21:13 UTC, 28 December 2026
- Raw results: `pilot.jsonl`, SHA-256 `5e53a61c1fe39e7dcd4f57484759c3351882b25d91fa21e0b4e32a80c9ed5a3f`
- Code: commit `1125e2216136e3136425990617a43765ac404015`, fingerprint `b7cad0cefa030218`
- Models: `claude-sonnet-5-6` and `gpt-6.2-sol`, medium effort
- Random seed for run order: 20261228 (the program's default; the documented pilot command does not change it)
- Python 3.14.5, macOS 27.3.1 (26C91), arm64

```
annotated-types==0.9.0
anthropic==2.25.0
anyio==4.16.0
docstring_parser==0.18.0
h11==0.16.0
httpcore2==2.18.4
httpx2==2.18.4
idna==3.22
iniconfig==2.3.1
jiter==0.21.0
openai==3.76.1
opentelemetry-api==1.46.2
packaging==26.4
pluggy==1.7.0
pydantic==2.14.4
pydantic_core==2.50.5
Pygments==2.21.1
pytest==9.1.1
sniffio==1.3.1
truststore==0.10.5
typing-inspection==0.4.5
typing_extensions==4.16.0
```
