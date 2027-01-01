# MIDAS Civil NX MCP server for Codex

Ask Codex in plain words to work in MIDAS Civil NX: build models of bridges, buildings, sheds, culverts, tanks and other structures, put on loads and combinations (IRC:6, IS), run and check the analysis, read results, make reports and compare variants. It has 189 tools and also works with Claude Code.

> **Status: this version is tested with a simulated MIDAS. On real Civil NX two beams and an imported PSC girder model gave the right results; the grillage, moving load, stage and prestress generators are not proven there yet.** Run the live test below first. Results are preliminary; a responsible engineer must check every model and design. This is not a MIDASIT product.

## What you need

- Windows PC with **MIDAS Civil NX**, a licence and API access
- [Python 3.11 or newer](https://www.python.org/downloads/) (tick **Add python.exe to PATH**)
- **Codex**: the OpenAI extension in VS Code, the app or the command line
- A recent [Git](https://git-scm.com/download/win) (2.42 or newer), only for the one-command install

## Install

**One command.** Open PowerShell, or **Terminal > New Terminal** in VS Code, and paste:

```powershell
$d="$HOME\midas-civil-nx-mcp"; if(Test-Path $d){git -C $d pull --ff-only}else{git clone https://github.com/ctrlxbruce/MIDAS-CIVIL-NX-MCP.git $d}; if($?){& "$d\INSTALL.bat"}
```

Run the same command later to update.

**Without Git.** On the GitHub page press **Code > Download ZIP**, extract it to a folder you will keep, and double-click `INSTALL.bat`.

The installer adds the server `midas-civil` to your Codex settings (`.codex\config.toml`) and first saves a backup of them.

## First use

1. In Civil NX open **Apps > API Settings** and press **Connect**.
2. If the Base URL there is not the India server, see *Other regions* below.
3. Open a new, empty model and run `MIDAS MCP Server\LIVE TEST.bat`. It first checks a 10 m beam with known answers and stops if one is wrong. Then it tries the model generators one after the other and lists every step that needs a look.
4. Close Codex or VS Code and open it again.
5. Ask: *"Use midas-civil and show midas_status."*

Then try:

- *"Check a 30 m PSC girder with psc_design_check and list the assumed inputs."*
- *"Make the 35 m PSC I-girder model with psc_make_mct, import it, run the analysis and compare the reactions."*
- *"Make a 20 m RCC T-beam bridge with 3 girders at 2.8 m. Ask me for everything that is missing."*
- *"PSC I-girder deck, 40 m span, 11 m wide, 4 girders: make the MCT and tell me depth, strands and the checks."*
- *"Put on wearing coat, crash barriers and IRC live load. Show the preview first."*
- *"Check the model before analysis, and check the results after it."*
- *"Compare girder depths of 1.6, 1.8 and 2.0 m: moment, deflection and concrete."*
- *"Show the highest bending moment of each girder."*
- *"Make a 48 m Pratt truss bridge. Ask me for the sizes and show me the 3D view first."*
- *"Check this pile: 1.2 m, 24 bars of 25 mm, 2500 kN and 1000 kNm."*
- *"Make a report of the model and results in C:\Bridge."* (Excel and PDF)
- *"Make only the bearing reaction report for Self Weight and LL."*
- *"Show the IRC:6 load combinations for this model."* Then, after you checked them: *"Yes, write them in the model."*
- *"What does IRC:112 say about shear reinforcement? Show the page."* (needs your books, see below)

## Manual and IRC books

The installer downloads the text of the official MIDAS online manual to your PC, so Codex can search all of it.

IRC codes are copyrighted, so they are **not in this repository**. To use your own copies:

1. Put the PDF files (IRC:6, IRC:112, handbooks) in the folder `midas-civil-nx-mcp\codes`.
2. Run `MIDAS MCP Server\LIBRARY.bat` and press Enter when it asks for the folder. Run it again when you add a book.

The books and the search file stay on your PC, and Git ignores them. Pages that Codex reads are sent to OpenAI as part of your chat. Scanned pages without text cannot be searched, but Codex can still look at them.

## Checked calculations

The server also calculates single rules of IRC:112-2020 and IRC:6-2017 without MIDAS: shear, punching, torsion, slender piers, crack width, end blocks, live load on beams, earth pressure, wind, combinations and more. They follow the amendments of IRC:6 up to No. 10 (new wind clause, in force since 1 October 2026) and of IRC:112. They repeat 208 published examples, code tables and closed formulas, 850 values. [VERIFICATION.md](MIDAS%20MCP%20Server/VERIFICATION.md) lists every value, the difference, and the places where a book departs from its own rule. Ask Codex: *run irc_verification*. This proves the formulas, not the results of MIDAS or your input.

## Reports

Each report is an Excel file and a PDF. Ask for the full report, or for one thing only: reactions, girder moments and shear, deflection, stresses, tendons, quantities, vibration, load combinations, or the preliminary PSC design check.

A MIDAS report copies MIDAS values and makes no IRC design check. The **IRC:112 PSC design report is not in the MIDAS API**; make that one in the Civil NX window.

## Changes in the model

The generators only show a preview with warnings. Nothing is written until you say yes. Every value is then read back, and a refused step is undone. For big changes ask for a checkpoint first.

## PSC I-girder decks

There is one way to make them: `psc_make_mct`. It fits a complete 30 m reference model to the span you ask for (20 to 45 m checked): same slab strips, diaphragms, bearings, groups, load layout, construction stages and combinations. The deck stops at the girder ends, and the girders have solid ends, tapers and a wide bulb. `girder_shape="mct"` takes the narrower girder of the reference file instead. It runs the design checks first, chooses the strands, and reads the file back against the reference. Without Codex, double-click `PSC Section Optimizer\MAKE MCT.bat`. The other generators refuse a PSC I-girder deck and point to this tool.

## Load combinations

Codex can make the IRC:6-2017 combinations (Tables B.2 and B.3) directly in the open model. It shows a preview first and writes only after you say yes. It reads every factor back, updates its own combinations when you run it again, and does not touch yours. See the [server README](MIDAS%20MCP%20Server/README.md#load-combinations) for what is not covered. Save the model before the first use.

## Your key stays with you

The server uses the key Civil NX keeps on your own PC. If it is not found, run `MIDAS MCP Server\SET KEY.bat`. Never paste the key in a chat, an issue or a file. Model data passes through the MIDASIT cloud server, and what Codex reads goes to OpenAI, so ask before using a confidential project.

## Other regions

The India server is the default. For another one use `GLOBAL`, `KOREA`, `EUROPE`, `USA`, `CHINA`, or the exact Base URL from Civil NX:

```powershell
setx MIDAS_BASE_URL GLOBAL
```

Open a new window and run `INSTALL.bat` again.

## Problems

| Message | What to do |
|---|---|
| SETUP DID NOT FINISH | Install Python 3.11 or newer, check the internet, run `INSTALL.bat` again |
| Codex does not show the server | Close Codex or VS Code fully and open it again |
| MIDAS refused the MAPI-Key | Press **Connect** in Civil NX, or run `SET KEY.bat` with a new key |
| UNKNOWN STATE | Look at the model in Civil NX before you repeat the step |
| Windows warns about the .bat file | Read the file first; continue only if you trust it |

To remove it, delete the lines between the two `midas-civil` marks in `.codex\config.toml`, then delete the folder.

## Contents

| Folder | What it is |
|---|---|
| `MIDAS MCP Server` | The server, its tests and the [list of tools and limits](MIDAS%20MCP%20Server/README.md) |
| `PSC Section Optimizer` | PSC I-girder sizing to IRC:6-2017 and IRC:112-2020, Excel workbook, and the MCT writer: every span is the 30 m reference model (`program/ref_30m.mct`) fitted to the span |

The official MIDAS API runs no IRC:112 RC or PSC design and no composite steel design. Codex can set the IRC code; run that design inside Civil NX. The [server README](MIDAS%20MCP%20Server/README.md#audit-list-what-is-covered) says what is covered and what is not.

## Licence

[MIT](LICENSE): free to use, change and share, without any warranty. MIDAS Civil NX, its manual and the IRC codes belong to their owners and are not included. Ideas from other projects: [THIRD_PARTY.md](MIDAS%20MCP%20Server/THIRD_PARTY.md).
