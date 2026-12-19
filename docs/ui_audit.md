# Local visual audit

Baseline 7748832. The isolated Chrome run covered all ten initial pages at 1920×1080, 1440×900, 1366×768, 1280×800, 1024×768, 768×1024, 430×932, 390×844 and 375×812. A separate test profile used a 42-character name, 55 completed fixture games with long events and local Stockfish. Original captures stay under ignored artifacts/before. Selected comparisons are linked below.

| Page | Severity | Observed cause | Correction |
|---|---|---|---|
| Train | Medium | 933 px document on a 900 px screen and 801 on 768, fixed padding around the board | Budget header, caption and padding together |
| Navigation | Medium | Connected Accounts wrapped on desktop. A long account identifier was clipped at both ends | Reduce button padding, ellipsize the name, group routes |
| My Games | High | Search placeholder cut off. Archive occupied the top of review. On a phone only part of the board fit below it. SAN buttons stacked vertically | Focused detail view, wrapping move strip, paged rows |
| Dashboard | Medium | 1,790 px desktop document, very large heatmap squares and dim ticks | Compact grid, improved ticks and bounded detail lists |
| Connected Accounts | Medium | Consent checkbox at opposite end of wide form from its label | Keep consent and label together |
| Review | Low | Singular count read “1 attempts” | Inflect count |
| Calculation | Medium | Static board capped at 460 px on wide displays | Shared responsive analysis grid |


## Verified comparisons

| View | Before | After |
|---|---|---|
| Desktop | [Training](quality/before.png) | [Training](quality/training.png) |
| Mobile | [Training](quality/before-mobile.png) | [Training](quality/mobile.png) |
| Historical replay | [Archive above board](quality/before-analysis.png) | [Focused game view](quality/history.png) |

The exploratory run captured 140 screens per pass, including the ten starting routes at nine sizes. None of the second pass body widths exceeded the viewport. At 1366×768 desktop practice changed from 801 to 762 px in document height. At 390×844 it changed from 939 to 814 px. These figures describe the audit passes before final polish, not every possible profile state. Small screens still scroll for long histories.

During final inspection the desktop visual check correctly flagged a changed board size. Keeping space for the previous and next controls let both fit on screen. Reviewed the changed frame before updating baselines. The final visual suite compares 11 named states at each of 1440 and 390 px, including completed practice, a new plan and a replay. Additional interaction checks cover a 375 px plan, long tournament name, rest day, completion, keyboard focus, drawer dismissal, browser back and reload, sidebar persistence and Stockfish evaluation navigation. Six Chrome flows passed on a built demo without updating baselines. See [test conventions](design_system.md).

Final inspection also found repeated date labels on the rating plot, a blank evaluation panel before analysis and raw mate sentinels. Dashboard now uses the last rating per practice day, and the game view uses SAN and signed mate distances. Evaluation buttons span the plot height even when the drawn bar is small. Chart choice and small-text legibility still deserve review on physical phones. The full cross-product of every browser, error state and viewport has not been tested.

The final nine-size pass added Training Plan to the original route matrix and the real-profile screens. It produced 158 captures, with no measured body width exceeding the viewport and no logged browser or HTTP errors. At 375 px the alias placeholder was shortened after inspection. The final Playwright run also covers that control on a 390 px viewport. Full-height graph hit areas allow selecting decisions even near an equal evaluation.
