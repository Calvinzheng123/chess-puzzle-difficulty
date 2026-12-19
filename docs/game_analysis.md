# My Games

Install Stockfish on PATH or export STOCKFISH as its executable path before make demo. Import a finished game, open My Games, search for either player, and select Analyze with Stockfish. Replay by ply, inspect the player's evaluation bars, and save positions for calculation practice.

One local engine worker traverses legal player turns. Quick uses depth 6. Standard screens at 5 and escalates critical candidates to 11. Deep uses 16. Up to three lines are stored. If the played move is absent the worker searches that root explicitly. Scores are from the mover's perspective. Mate scores have a signed 10,000 cp sentinel adjusted by distance. Loss uses a nonnegative difference. Severity uses drops of 0.07, 0.15 and 0.30 after a base-ten logistic transform with scale 400. This heuristic is uncalibrated. Large mate losses distort mean cp loss.

Clock use is estimated from successive recorded clocks and simple increments. Missing values remain unknown. Each turn commits separately. Cache keys include prior moves, start position, mode, engine version and configuration. Restart analysis to resume an interrupted job. Cancellation is cooperative between searches. Reanalysis replaces that game's earlier engine results, keeping saved flags. Freeze a database copy before comparative experiments. See [classification](tactical_classification.md).

