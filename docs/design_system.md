# Interface conventions

Inter Variable is bundled locally. The shell uses a 228 px rail, optional 72 px icon rail, persistent collapse preference, hash routes and a modal navigation layer below 1101 px. The active button exposes aria-current. Escape closes navigation. Use a visible keyboard outline, text in addition to color and accessible names on icon buttons.

frontend/src/style.css contains base styles. design.css supplies the current tokens and layout overrides. Background #0D1015, navigation #11151B, panels #171C24, main text #F1F5F9 and secondary text #AAB6C6. Green marks actions and positive outcomes. Blue identifies analysis and accepted alternatives. Base text is 14 px, headings use 16, 18 and 25 px. Values use tabular numerals. Notation uses monospace.

Use .controls for wrapping forms, .line for paired values, .study for board and analysis, .moves for SAN and .green for a primary action. Desktop practice budgets 176 pixels outside the board and limits width independently. Below 861 px the board leads a stacked layout. Dialogs and drawers should fit without horizontal scroll. Selectable moves keep a textual representation.

Run BUILT_DEMO=1 make browser with local Chrome. The visual tests average rendered RGB into 32×24 grids, compare both average error and outlier area, and check DOM containment. This catches large shifts but cannot verify small text differences. Inspect PNG files in frontend/test-results. Only after reviewing intended changes, regenerate the grids with UPDATE_VISUAL=1 BUILT_DEMO=1 make browser and rerun without the flag.
