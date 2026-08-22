# Performance Agent

Sibling project to ADO Test Agent, reusing the same tech stack (Pydantic AI
+ Gemini + Rich CLI) but no ADO/MCP layer - all inputs are files dropped
into `input/`.

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env   # add your GEMINI_API_KEY
```

Drop your artifacts into `input/` using these fixed names (any of
`.csv`/`.xlsx`/`.xls` for tables, `.md`/`.txt`/`.docx` for text, or
`.png`/`.jpg`/`.jpeg`/`.webp`/`.pdf` for the diagram):

- `nfr_sla.<ext>` - NFR/SLA document (volume assumptions + SLA targets)
- `baseline_results.<ext>` - NeoLoad baseline transaction results
- `peak_results.<ext>` - NeoLoad peak-run-under-test results
- `infra_monitors.<ext>` - infrastructure/APM monitor data
- `architecture_diagram.<png|jpg|pdf>` - system topology diagram

```bash
python main.py
```

## Menu

1. **AI Workload / Load Profile Modelling** - needs `nfr_sla` +
   `baseline_results`. Produces a NeoLoad load-profile recommendation.
   After running, offers to move straight to Anomaly Detection - but that
   needs `peak_results`, which only exists after you've actually run
   NeoLoad with the recommended profile. If it's not there yet, the tool
   tells you and drops back to the menu rather than blocking.
2. **Anomaly Detection on Performance Metrics** - needs `nfr_sla` +
   `baseline_results` + `peak_results`. Produces pass/fail verdicts and a
   flagged-anomaly list, saved to `output/agent2_anomalies.json`. Offers
   to move straight to Root Cause Analysis (this handoff is fully
   automatic - no external step in between).
3. **AI Root Cause Analysis for Bottlenecks** - needs
   `output/agent2_anomalies.json` (from option 2) plus `infra_monitors` +
   `architecture_diagram`. Produces probable-cause statements per anomaly,
   explicitly framed for human confirmation, not as conclusions.

## Architecture notes

- Same core principle as ADO Test Agent: every "known, fixed" data fetch
  is a plain Python function (`input_files.py`), never something an LLM
  decides to do. Generation agents (`agents/*.py`) have no tool access and
  are handed pre-fetched plain text (and, for Agent 3, the diagram as
  native image/PDF bytes).
- `flows/*.py` each check required input files are present before doing
  anything else, and fail with a clear message naming exactly what's
  missing.
