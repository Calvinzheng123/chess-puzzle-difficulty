# Tactical evidence

The detector examines legal continuations, primarily the first three plies. It checks actions such as a second target being captured by the forking piece, or an immobilized defender being unable to capture. The historical worker distinguishes executed, missed, allowed, defensive and unknown outcomes. Multiple motifs can co-occur. Stability compares shallow and deeper first moves. Confidence weights of 0.85 or 0.5 are heuristic. Ambiguity can remain even in a stable line.

Run `.venv/bin/python -m src.motif_audit` on the 256-position fixture. The [initial comparison](study/motifs.json) exposed a pin rule with zero label overlap. After requiring an immobilized defender, [the same fixture](study/motifs-refined.json) gave 9 overlapping pins from 9 detections and 18 labels. Forks overlapped in 13 of 18 detections against 29 labels. These numbers measure agreement on development data. Full-line tags are incomplete, and the same sample guided revision. They cannot establish generalization.

Personalization uses a conservative allowlist of mate, back-rank mate, fork, pin, skewer, discovered attack, hanging piece, promotion and attraction. Other evidence stays visible for review. Sacrifice showed no overlap and deflection overlapped on only two of five detections. Validate these, defensive resources, intermediate moves and other sparse themes with independently adjudicated examples before giving them ranking weight.

