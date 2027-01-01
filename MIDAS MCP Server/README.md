# MIDAS Civil NX MCP server

Lets Claude Code or OpenAI Codex work in Civil NX: make the PSC I-girder model of any span as a copy of the reference model, import it, analyse it and read results.

**State on 01-01-2027: this version is tested with a simulated MIDAS (3949 checks). Its hand calculation tools repeat 208 published examples and formulas, 850 values: [VERIFICATION.md](VERIFICATION.md). On real Civil NX the 10 m and 20 m beams and an imported PSC girder model gave the right results; so did the RCC T-beam, box girder, steel truss and moving load generators; the construction stage and temperature gradient generators were corrected after the test of 01-01-2027 and are not proven there yet.** Run `LIVE TEST.bat` before you trust it.

## How it is built

| Part | File | Work |
|---|---|---|
| Connector | `midas_client.py` | Sends each request once. Checks the certificate, the key and every answer. |
| Tools | `server.py`, `tools_*.py` | The 189 tools that the AI can call |
| Safety | `safety.py`, `store.py`, `schema.py`, `schemas.json` | Plans, snapshots, jobs, and the key list of the official manual |
| Behaviour of the real program | `facts.py`, `live_schemas.json`, `result_tables.json`, `tools_facts.py` | Known traps, the key lists that the program itself gives, result tables |
| Model and loads | `bridge.py`, `steel.py`, `hydration.py`, `parts.py`, `loads.py`, `analysis.py` | Generators |
| Search, change, view | `detail.py` | Find by place, bend to a curve, beams to plates, 3D view |
| Checks | `checks.py`, `results.py`, `envelope.py`, `plates.py`, `rcc.py`, `fiber.py`, `design.py`, `solverlog.py`, `gui.py` | Checks and results |
| Code formulas | `irc112.py`, `irc6.py`, `tools_irc.py`, `verify.py`, `verify_cases.py` | IRC:112 and IRC:6 by hand, and their published examples |
| Studies | `study.py` | Recipes, search, regression |
| PSC link | `mct_tools.py`, `psc_check.py` | Uses your `PSC Section Optimizer` (IRC engine and MCT writer) |
| Combinations | `loadcomb.py` | IRC:6-2017 load combinations, written into the open model and read back |
| Report | `report.py` | Excel and PDF files from MIDAS values |
| Books | `library.py`, `LIBRARY.bat` | Text search in the manual and in your own code books, kept in `library` on your PC |
| Manual | `catalog.json` | Titles and page numbers of 582 API entries and the Civil NX manual. Pages are read live. |
| Known answer | `benchmark.py` | 10 m beam, compared with the hand calculation |
| Tests | `tests/` | Simulated MIDAS and the test run |

## Set up on the PC with Civil NX

1. Copy the folders `MIDAS MCP Server` and `PSC Section Optimizer` side by side. Do not copy a `.venv` folder.
2. Install Python 3.11 or newer, then run `SETUP.bat`.
3. In Civil NX open **Apps > API Settings** and press **Connect**. The status must say Connected. Compare the Base URL with the India server; if it differs, put your URL in `MIDAS_BASE_URL`.
4. The server first looks for a stored key, then for the key Civil NX keeps in the Windows registry. If neither is found, run `SET KEY.bat`. Never paste the key in chat.
5. Open a new, empty model and run `LIVE TEST.bat`. It checks a 10 m beam (reactions 50 kN, moment 250 kNm, deflection 12.86 mm), then a 20 m beam made by the new generator (625 kNm), then the other generators, each on a new model (RCC T-beam 24 m, box girder 40 m, steel truss 30 m, loads, moving load, combinations, stages, prestress, sections, PSC I-girder 25 m and 40 m), then the 30 m PSC reference model. An error in a generator is written down and the test goes on; the summary at the end names every step that needs a look. A copy of the model that is open is kept in `work\studies`.
6. Claude Code: open this folder and approve the server `midas-civil`, or run the `claude mcp add` line that SETUP prints to have it in every folder.
   Codex: `INSTALL.bat` of the GitHub package adds the server by itself. By hand: copy the lines of `codex_config.toml` into `.codex\config.toml` in your user folder.

## Tools

The server has 189 tools. **Generators never write by themselves**: they return a preview with every warning and a plan number, and `midas_apply_plan` writes the plan after your yes, reads every value back, and undoes it if MIDAS refuses a part.

**Start, safety and records**

| Tool | Use |
|---|---|
| `midas_status`, `midas_capabilities` | Connection, version, open document, what answers on this PC |
| `midas_benchmark` | 10 m beam with a known answer; run it first on a new PC |
| `midas_db_read`, `midas_db_write`, `midas_db_delete`, `midas_batch_write` | Any model table, many tables as one step |
| `midas_apply_plan` | Writes a preview after your yes |
| `midas_snapshot`, `midas_model_diff` | Fingerprint of the model; what changed between two states |
| `midas_checkpoint`, `midas_restore` | Copy before work, and the way back |
| `midas_project`, `midas_import_mct`, `midas_mct_inventory`, `midas_mct_command` | New, open, save, export, stage save; import with count check; look into an .mct without MIDAS |
| `midas_job_status`, `midas_job_recovery` | Follow long work; look at jobs that ended unclear |
| `midas_schema_sync`, `midas_live_schema` | Compares our key list with the official manual of today; exact keys as the program itself lists them |
| `midas_known_risks` | Traps of the API, and what this server does about each |
| `midas_mct_compare` | Two .mct files compared by meaning |
| `midas_mct_shear_check`, `midas_mct_shear_correct` | Finds input faults that make a composite PSC I-girder deck fail in shear, and writes a corrected copy of the .mct |
| `midas_security`, `midas_gui_bridge` | Read-only mode, folders, journal; dialogs of the Civil NX window |
| `midas_manual_search`, `midas_manual_page`, `irc_search`, `irc_page` | Official manual and your own IRC books |
| `midas_api_call` | Any other official path |

**Model**

| Tool | Use |
|---|---|
| `midas_bridge_generator` | Beam, grillage, box girder, slab and steel composite bridges from one strict input |
| `midas_psc_deck_generator` | Only on the user's own word (`psc_other_layout`): decks that `psc_make_mct` cannot make, such as several spans or more than 4 lanes. Precast PSC I-girder deck in full detail: solid end blocks with tapers, bearing lines inside the girder ends, diaphragms below the slab, slab strips side by side to the deck edge, a row of nodes for each crash barrier, rigid links and bearings, input for the stages |
| `midas_truss_generator`, `midas_arch_generator` | Pratt, Howe and Warren trusses; bowstring and deck arches, with floor, bracing and bearings. With or without stringers; the answer names the groups for the load tools |
| `midas_hydration_heat` | Heat of hydration of a pile cap or raft poured in lifts, with an own temperature calculation beside it |
| `midas_alignment`, `midas_material_library`, `midas_section_generator` | Curves and grades, materials, sections (also steel box, angle, channel, tee, double, Indian database, Super-T, tapered, and tapered composite) |
| `midas_solid_loft`, `midas_plate_loft`, `midas_import_mesh` | Solids through two or more faces, plates between lines of nodes, mesh files of Gmsh |
| `midas_join_crossings`, `midas_soft_selection` | Joins members that cross; nodes round a centre with a weight that fades out |
| `midas_node_local_axis`, `midas_nodal_mass`, `midas_notional_size` | Axes for skew supports, lumped masses, 2 Ac/u of single elements |
| `midas_force_deformation_function` | Curve for nonlinear links; `midas_boundary` puts it on a link |
| `midas_pipe_cooling`, `midas_heat_graph` | Cooling pipes and graphs for the heat of hydration model |
| `midas_stage_age_and_creep`, `midas_stage_camber` | Age, creep coefficient and camber of single parts in construction stages |
| `midas_tapered_group` | One tapered section over many elements |
| `midas_find`, `midas_change_properties` | Find nodes and elements by place, section or group; give them another section, angle or stiffness factor |
| `midas_bend_to_alignment`, `midas_line_to_plate` | Straight model onto a curve; one steel member as plates |
| `midas_model_viewer` | 3D view in any browser and a picture, with the real shape of the sections, also of a plan that is not written yet |
| `midas_auto_mesh`, `midas_mesh_in_midas`, `midas_mesh_quality`, `midas_mesh_sensitivity` | Plate meshes, mesh by MIDAS, shape and axes check, is the mesh fine enough |
| `midas_bearing_generator`, `midas_diaphragm_generator`, `midas_substructure` | Bearings, cross beams, pier, abutment, raft, piles with soil springs |
| `midas_tendon_generator`, `midas_time_dependent`, `midas_construction_stage` | Cables, creep and shrinkage, stages |

**Loads (IRC:6-2017 with Amendments 2 to 6 and 8 to 10: new wind clause 209, temperature Table 15, unit weights, footway and fatigue loads)**

| Tool | Use |
|---|---|
| `midas_dead_load`, `midas_superimposed_load`, `midas_footway_load`, `midas_settlement_load` | Permanent, footway and settlement loads |
| `midas_vehicle_library`, `midas_lane_generator`, `midas_moving_load`, `midas_surface_lanes` | Class A, 70R, SV 385 t, own vehicles; arrangements of Table 6A |
| `midas_braking_load`, `midas_wind_load`, `midas_temperature_load`, `midas_seismic_load` | With the working shown |
| `midas_part_temperature` | Temperature of single elements or nodes |
| `midas_support_excitation` | Earthquake with another motion or delay at each support |
| `midas_remove_loads` | Takes the loads of one case out, others stay |
| `midas_load_validation` | Totals, empty cases, double loads, signs |
| `midas_irc_combinations`, `midas_combination`, `midas_combination_coverage` | Live combinations, and which load case is in none |

**Analysis, results and design**

| Tool | Use |
|---|---|
| `midas_preflight`, `midas_analysis_check`, `midas_run_analysis` | Checks before the run, then the run |
| `midas_eigenvalue`, `midas_response_spectrum`, `midas_buckling`, `midas_nonlinear`, `midas_time_history` | Settings for these analyses |
| `midas_analysis_progress` | How far the running analysis is |
| `midas_solver_log`, `midas_result_qa` | Solver messages, balance of loads and reactions, old results |
| `midas_results`, `midas_analysis_results`, `midas_plate_results`, `midas_envelopes` | Tables, special analyses, plates with Wood-Armer moments, envelopes worked out again |
| `midas_result_tables`, `midas_combination_parts` | Finds a result table by words; share of every load case in one combination |
| `midas_design_code` | Sets IRC:112-2020, IRC:24-2010 and others for the Civil NX design window |
| `midas_rc_design`, `midas_psc_design`, `midas_steel_design`, `midas_bridge_rating` | Designs that the official API can run (see Limits) |
| `psc_make_mct` | **PSC I-girder deck of any span (20 to 45 m checked): the 30 m reference model fitted to the span.** Same groups, load layout, stages and combinations; deck flush with the girder ends; girder with a wide bulb, or the girder of the reference file with `girder_shape="mct"`; the file is read back against the reference |
| `irc_rc_section_check`, `psc_design_check`, `psc_design_report` | Own preliminary IRC:112 checks |
| `irc_section_capacity` | Column, pile or any concrete section: axial force with bending about both axes, interaction, moment-curvature, slenderness limit |

**Calculations to IRC:112-2020 and IRC:6-2017 with their amendments (no MIDAS needed)**

| Tool | Use |
|---|---|
| `irc_verification` | Runs published worked examples through the tools again and shows book value, own value and difference; see [VERIFICATION.md](VERIFICATION.md) |
| `irc_concrete_properties`, `irc_creep_shrinkage` | Concrete by age, creep and shrinkage |
| `irc_fatigue_check`, `irc_girder_stability` | Fatigue of steel, tendons and concrete by Annexure A-8 (Amendments 1, 4 and 6); sideways stability of a long precast girder |
| `irc_flexure_steel`, `irc_biaxial_bending`, `irc_column_slenderness`, `irc_thin_beam_stability` | Steel for bending, both axes, second order moment of a pier, sideways buckling of a girder |
| `irc_shear_design`, `irc_interface_shear`, `irc_flange_shear`, `irc_punching_shear`, `irc_torsion_design` | Shear, girder-slab joint, flange, punching, torsion |
| `irc_membrane_design`, `irc_shell_design` | Wall or web in its plane; plate element with eight forces |
| `irc_crack_width`, `irc_least_crack_steel`, `irc_partial_prestress` | Service stresses, crack width, partly prestressed beam |
| `irc_end_block`, `irc_ductile_confinement`, `irc_anchorage_lap` | Steel behind anchorages, ties of a plastic hinge, anchorage and laps |
| `irc_live_load_effects`, `irc_load_factors` | IRC live load on simple and continuous beams by influence lines; impact, congestion, lanes |
| `irc_bearing_force`, `irc_centrifugal_force`, `irc_railing_load`, `irc_vehicle_collision`, `irc_barge_impact` | Braking and bearing forces, curve, railing, collision |
| `irc_water_current`, `irc_buoyancy`, `irc_snow_load`, `irc_wind_force` | Water, uplift, snow, wind |
| `irc_earth_pressure` | Active, passive, surcharge, earthquake, submerged fill |
| `irc_bridge_temperature`, `irc_temperature_stress` | Temperature range; stresses of the gradient |
| `irc_combine_effects`, `irc_equilibrium_check` | All combinations of Annex B; overturning and uplift |

**Buildings, sheds, culverts, tanks and any other structure**

| Tool | Use |
|---|---|
| `midas_building_generator` | Bays, storeys, columns, beams, slabs, shear walls, bracing, rigid floors, floor and wall loads |
| `midas_building_seismic`, `midas_building_wind`, `midas_storey_drift` | IS 1893 static earthquake, IS 875-3 wind, drift and twisting after the analysis |
| `midas_is_combinations` | IS 456 Table 18 or IS 800 Table 4, straight into the model |
| `midas_shed_generator`, `midas_culvert_generator`, `midas_tank_generator` | Portal frame shed; box culvert on soil springs; rectangular or circular tank |
| `midas_cable_stayed_generator`, `midas_railway_load` | Start model of a cable-stayed bridge; trains of the IRS Bridge Rules on tracks |
| `midas_draw_structure` | Any frame, truss or plate structure from named points |
| `midas_copy_elements`, `midas_extrude`, `midas_divide_beams` | Copy, turn, mirror; nodes to beams, lines to plates, plates to solids; divide with loads |
| `midas_boundary`, `midas_general_load` | Supports, springs, soil, links, releases; loads of every usual kind with their total |
| `midas_dynamic_load` | Machines, blast, impact, people: forces that change with time |

**Reports and studies**

| Tool | Use |
|---|---|
| `midas_report`, `midas_excel_report`, `midas_pdf_report` | Full report, or only one of the two files |
| `midas_report_reactions`, `_girder_forces`, `_deflection`, `_stresses`, `_tendons`, `_quantities`, `_vibration`, `_combinations` | Report for one thing |
| `midas_view_capture`, `midas_result_contours` | Pictures of the model and coloured results |
| `midas_quantity_takeoff` | Concrete, steel and strand; amounts with your rates |
| `midas_parametric_study`, `midas_optimization` | Many models from one recipe; cheapest one that keeps your limits |
| `midas_batch` | Many .mcb or .mct files, on copies; goes on after a stop |
| `midas_regression_test`, `midas_compare_results` | Repeat known answers after an update; compare two revisions |

Example: *"Make the 30 m PSC model, import it, run the analysis and compare the reactions."*

## Good to know

- `work/journal.txt` lists every change sent to MIDAS, with the start of its data. It holds no key.
- Only one program at a time can use MIDAS through this server, so Claude Code and Codex cannot mix their work.
- The benchmark, journal, one-program lock, full read-back and per-girder table follow ideas from the BridgeNX 0.1.0 package. The code here is new.

## Load combinations

Combinations hold static load cases (ST), moving load, response spectrum and settlement only. Construction stage results (CS) and load cases of the type Construction Stage Load are refused. In a model with stages the permanent loads stand twice: as static cases with their own type (D, DC, DW, PS ...) for the combinations, and as cases of the type CS, last in the list and in their own load groups, for the stages. One exception: the `.mct` files of `psc_make_mct` take the permanent loads and the prestress from the stage results (CS), like the 30 m reference deck they follow.

`midas_irc_combinations` reads the load cases of the open model and sorts them by load type and name. It first shows the groups and all combinations. After your yes it writes them and reads every value back. If MIDAS does not take one, all are put back as before.

- Made: ULS basic and seismic (Table B.2), SLS rare, frequent and quasi-permanent (Table B.3), special vehicle (cl. 204.5.4), and envelopes.
- Not made: accidental, construction stage, fatigue, equilibrium and foundation (Tables B.1 and B.4).
- You must give the SLS factors on prestress (losses with r_inf and r_sup). Prestress is not in ULS.
- Run it again after a change of loads: it updates its own combinations (names with `IRC-`) and leaves yours alone.
- The API has no key for the serviceability type. For PSC design set rare, frequent or quasi-permanent in the Load Combinations window, or import the .mct file that the tool also writes.

## Audit list: what is covered

| Item | State |
|---|---|
| Capabilities, schema sync, snapshot, diff, preflight, checkpoint, batch write, job recovery, solver log, result check, plates, envelopes | made |
| Generators for model, mesh, substructure, tendons, stages | made |
| IRC:6 loads, load check, combinations | made; no centrifugal force, water current, collision or fatigue vehicle |
| Eigenvalue, spectrum, buckling, nonlinear, time history | made |
| Truss, arch, heat of hydration, biaxial strength of columns and piles, 3D view | made |
| Steel design, rating | made as far as the API goes: steel code set in the model; rating only AASHTO-LRFR19 |
| RC and PSC design to IRC:112 | **not possible by the API.** The code can be set; run the design in the window. Own checks are preliminary |
| Composite steel girder design | **not possible by the API** |
| Excel, PDF, pictures, quantities, parametric study, optimization, regression, batch, compare | made |
| Window control | only reading dialogs and pressing one named button after a yes |

## What was corrected on 29-12-2026

Findings that other projects measured on the real program were built in. The main ones:

- Load lines at one node are joined by MIDAS and never removed by a change. Undo and "replace" now delete such a record and write it again.
- 42 tables give new records their own number. Other numbers are refused, and undo looks for the numbers MIDAS really gave.
- Errors hidden in a 200 answer, in bare text or in an empty answer are recognised.
- The analysis saves first, needs a file name, follows the solver files when the answer gets lost, and checks that results exist.
- Result tables are found by their form, not their name, and load cases that MIDAS leaves out are named.
- **No load case gets lost.** MIDAS leaves a load case out of a result table without a word when it does not know the name, or when `:max` / `:min` is missing or too much. Here every asked case, and its max and min, must be in the answer; else the tool, the report and the plate envelope stop and name the case. An envelope, and a combination with a moving load somewhere inside, is asked as max and min. Stage results `(CS)` and other results are asked in two requests and joined.
- **Order of the moving load:** code, lanes, vehicles, then the cases, also for `midas_db_write`. A lane is checked for its form: elements, cross beam group, direction, and impact as the added part (0.26, not 1.26).
- Deleting looks first for elements, loads, stages and combinations that use the record.
- The moving load settings used two wrong keys (`bRG`, `bDG`); now `bRGP`, `bDGP`.

These facts were **not** measured by this server. `midas_known_risks` lists them.

## Limits

- IS 456, IS 800, IS 875, IS 1893 and the IRS Bridge Rules are not in the library. Their factors and formulas are built in and must be checked against your own copy.
- `midas_cable_stayed_generator` gives a start model, with the deck loads on the cross beams. Final cable tensions, sag and stages are found in MIDAS. Suspension bridges need form finding: use the wizard of MIDAS.
- Railway train names, the tub section, tapered composite sections and patch loads follow formats of the MIDASIT library and were not proven on a real model yet.
- Moving load codes of other countries and own creep laws have no own tool. `midas_batch_write` can write their tables.
- `midas_pipe_cooling`: writing this table was refused by the program in measurements of another project, and the units are not proven. Look at one pipe in MIDAS first. Factors on WALL elements use a table that only the MIDASIT library knows.
- `midas_import_mesh` reads text files with first order elements only, no pyramids.

- Studies build from an empty model with the generators. The result is only as complete as the recipe. Combinations are not part of a recipe.
- The optimization checks only the limits you give. With many variables it finds a local best.
- **IRC:112 PSC design results are not in the official API.** Run the PSC design in the MIDAS window. `psc_design_check` is your own preliminary engine, and it does not yet use MIDAS forces.
- `midas_mct_command` and `midas_analysis_progress` use paths that are not in the official manual.
- `midas_hydration_heat`: the unit of the specific heat in MIDAS is not proven yet. Compare the highest temperature with the own calculation first.
- `irc_section_capacity` does not add second order moments (`irc_column_slenderness` gives them) and has no shear or crack width check.
- Trusses and arches are centre-line models without connections. The deck slab is not in them; add its weight as a load. Without stringers the load tools put deck loads on the cross beams. Without top bracing the verticals (in a plain Warren truss the diagonals) are always rigid, because their frames hold the top chord; check its buckling all the same.
- "Asks first" depends on the AI passing on your answer. Keep the approval prompts of Claude Code or Codex switched on.
- Model data passes through the MIDASIT cloud server. Ask the client first if the project is confidential.
- If a message says UNKNOWN STATE, look at the model before repeating the step.
- A responsible engineer must check the model, site data and results.
- Ideas taken from other projects are listed in [THIRD_PARTY.md](THIRD_PARTY.md).
