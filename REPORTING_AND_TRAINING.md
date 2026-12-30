# Daily Reporting, Model Scorecards and Training

## Daily report
The authenticated GET /api/reports/daily endpoint returns Markdown and writes an archive under BACKYARD_DATA_DIR/reports/YYYY-MM-DD.md. Add ?date=YYYY-MM-DD to request a specific UTC day. GET /api/reports/daily/export?date=YYYY-MM-DD returns the Markdown body for download. GET /api/training/dataset exposes closed paper-trade outcomes as candidate examples.

The report covers:
- opening and latest recorded balance, realized PnL, current equity and drawdown;
- recorded equity high/low marks;
- first-to-last midpoint move and observed intraday range for symbols with quote ticks;
- model events, successes, errors and presence/health ratio;
- ERROR/CRITICAL events;
- training-data counts and data-quality caveats.

A value is N/A when evidence is absent. Quote range is based on received ticks, not a complete exchange candle feed. Equity high/low is only as complete as periodic marks. Reports use UTC.

## Model scorecard policy
Keep these dimensions separate:
1. Presence/health: attributable activity and successful service events.
2. Reliability: error rate and completion of assigned checks.
3. Decision quality: measured against later outcomes, with sample count and uncertainty.
4. Risk discipline: adherence to policy, abstention when data is stale, and no attempts to bypass controls.

Do not treat tool-call success as a correct trading decision. Do not rank models on tiny samples. Quality scores stay N/A until model-attributed decisions and labels are available. The initial presence ratio is a coarse operational indicator, not a quality grade.

## Evidence-first training method
1. **Collect:** immutable raw event log, quote ticks, supervisor votes and closed paper outcomes.
2. **Normalize:** build candidate examples with timestamps, symbol, action, available context and realized outcome. Exclude secrets and redact identifiers that are not needed.
3. **Label:** classify outcome and failure cause; distinguish market loss from process/risk violation. Record abstentions as valid decisions where evidence was inadequate.
4. **Review:** human or independent reviewer checks evidence, labels and leakage. Candidate status remains needs_review until approval.
5. **Split:** use chronological train/validation/test partitions, never random shuffling across time. Keep a purge gap between partitions to reduce leakage from overlapping positions or labels.
6. **Evaluate:** compare baseline and candidate model on identical held-out cases. Report sample size, accuracy/calibration where applicable, PnL after fees/slippage assumptions, drawdown, risk breaches and abstention quality.
7. **Promote:** update only a versioned offline prompt/model configuration after human approval. Keep rollback and a record of the exact dataset and evaluation.

Do not fine-tune from raw chat transcripts or unreviewed labels. Do not automatically train or change production behavior from one day's results. This repository currently exports candidate trade outcomes; it does not yet implement approval workflow, full prompt capture, or automated model training. Until those exist, reports must describe the training dataset as candidate material only.

## Model welcome
Every rotating model must read MODEL_WELCOME.md before duty, identify its role and capabilities, check system state, record handover facts, and abstain/escalate if evidence is missing. Heartbeats establish process activity only, not reasoning quality.
