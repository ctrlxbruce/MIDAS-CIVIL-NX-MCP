# Ideas and numbers from other projects

The code of this server is new. Ideas, record formats, measured facts and comparison values were taken from these projects, all under the MIT licence:

| Project | What it was used for |
|---|---|
| [midas-civil-python](https://github.com/MIDASIT-Co-Ltd/midas-civil-python), Copyright (c) 2025 MIDAS India | Order of writing tables, record formats checked against the manual, ideas for trusses, arches, heat of hydration, selection by place, new alignment, line to plate, model preview, progress of the analysis, formats of floor, plane and time loads, plate stiffness factors, pre-composite cases, composite and tub sections, names of the railway trains, formats of the relaxation codes, tapered composite sections, wall factors and cutting diagrams, corner points of the Super-T girders; its list of methods was used to look for gaps |
| [midas-nx 2.12.1](https://pypi.org/project/midas-nx/), Copyright (c) 2026 Dennis5882 | `live_schemas.json` (key lists the program gives), `result_tables.json` (table names and columns), and most measured facts in `facts.py` |
| [midasplugin](https://github.com/manojkheterpalmidas-arch/midasplugin), Copyright (c) 2026 Manoj Kheterpal; [midas-mct-wizard](https://github.com/shi-zhong111/midas-mct-wizard), Copyright (c) 2026 midas-mct-wizard contributors | Ideas for hidden errors, table search by form, and mistakes in .mct files |
| [concreteproperties](https://github.com/robbievanleeuwen/concrete-properties), Copyright (c) 2023 Robbie van Leeuwen | Idea of the strength of any concrete section, interaction and moment-curvature; its results are the comparison values in `tests/test_extra.py` |

Following a long analysis through the solver files, and load cases that are left out without a word, are observations of other public projects without a licence. Nothing was copied from them.

MIT licence of these projects:

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
