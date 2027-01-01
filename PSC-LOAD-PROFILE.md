# PSC deck loads and combinations

Use the **reviewed** profile in `psc_make_mct` for a new comparison MCT.
The tool writes a file only. Import into an empty comparison model after
reviewing site data. Existing models and combinations are never migrated.
The default **reference** mode retains the legacy template for reproducibility.

## Example tool arguments

```json
{
  "span": 30,
  "width": 8.4,
  "girders": 3,
  "depth": 1.6,
  "load_profile": "reviewed",
  "inputs": {"zone": 2, "soil": 1, "Ieq": 1.2, "Req": 1, "ts": 0.22},
  "project_loads": {"wind_x": 0.31, "wind_y": 3.63, "transverse_z": -0.26}
}
```

These are comparison inputs only. Verify the site spectrum, wind pressure,
vehicle definitions, impact convention and design factors before project use.
The preliminary optimiser does not recalculate its design for the optional
wind and lane overrides. A successful export is not a design approval.

## Load application

* Use the standard straight PSC layout with an explicit span. The bearing,
  slab, diaphragm and construction sequence follow the reference generator.
* The deck-top barrier UDL acts on both exterior girders. The local Y offset
  is signed and equals half the girder spacing minus 225 mm. The unit load
  remains 8 kN/m. No second nodal barrier load is created.
* The existing train braking resultant is distributed over the sum of actual
  girder lengths. For the 30 m two-lane example, 196.2 kN / 86.85 m gives
  2.259067 kN/m per line. The original braking lever arm is retained.
* The wet and surfacing loads retain the template tributary widths. CS-4 must
  activate both finishes. Check every gradient against the composite depth.
* Optional project_loads values wind_x, wind_y, uplift, traffic_x and
  traffic_y are nonnegative kN/m per girder. transverse_z is signed metres
  from the offset. Two-lane lane_70r and lane_sv values are inward distances
  in metres from the exterior girder axes. Clearance checks still apply.
* For a specified jack_kn per tendon end, also provide strands. The input
  is converted to a jack ratio before section selection and must pass the
  optimiser bounds and design checks. Do not also specify inputs.jack.
  The writer rounds the displayed force to 0.1 kN.

## Combination checks

The reference permanent, traffic, thermal, wind and prestress factors stay
unchanged. ULS-BASIC groups U1 through U6. ULS-SEISMIC groups the additive
U7 and U8 branches. ULS-ENV envelops both families. The four service and
strength result families remain distinct. The checker verifies the 24 signed
seismic vectors, opposing thermal alternatives and service branch types.
A separate generic IRC preview checks for missing static slab and barrier
counterparts by name. This heuristic cannot establish physical equivalence
or reproduce staged results.

## Offline verification

From MIDAS MCP Server, run `.venv\Scripts\python.exe -X utf8 tests\test_pscref.py`
for the PSC suite or `TEST WITHOUT MIDAS.bat nopause` for the full suite.
The safety test expects no visible Civil NX window. Do not close an active
project to run that test. No live solver or design-module verification is
implied by these checks.
