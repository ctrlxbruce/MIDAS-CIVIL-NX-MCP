# Verification of the calculation tools

Every row is made by the program itself: the tool of the server is called with the input of a published example or of a formula worked by hand, and its answer is set beside the known value. Repeat it with `python verify.py` or, in the chat, with the tool `irc_verification`.

| | |
|---|---|
| Examples | 208 |
| Values compared | 850 |
| Within the tolerance | **850** |
| Tools covered | 39 |
| Values where the book departs from its own rule or numbers | 24, all listed below |

| Source | Values that agree | Values compared |
|---|---|---|
| IRC:SP:105-2015, Explanatory Handbook to IRC:112-2011 | 265 | 265 |
| Commentary with Worked Examples for IRC:6-2017, Volume 2 (Indian Association of Structural Engineers) | 362 | 362 |
| IRC:112-2020, tables of the code | 134 | 134 |
| IRC:6-2017, tables of the code | 43 | 43 |
| closed formula of structural mechanics, worked by hand | 46 | 46 |

Without the values of the next list, half of the differences are below 0.01 %, 95 % are below 1.4 % and the largest is 4.3 %; most of it is the rounding of the printed numbers.

## What this proves and what it does not

- It proves that the formulas of these tools give the results of the published examples.
- It does **not** prove results of MIDAS Civil NX, models made by the generators, or your input. Those are tested apart: `tests/run_all.py` with a simulated MIDAS, and `LIVE TEST.bat` on your own Civil NX.
- The handbook IRC:SP:105 explains IRC:112-2011; the tools follow IRC:112-2020. The examples used here have the same rules in both, except where a note says so.
- The books belong to the Indian Roads Congress and to the Indian Association of Structural Engineers. This page gives only the number of the example, its page, and numbers. For the examples themselves please buy the books.

## Where the book departs from its own rule or numbers

The tool was not bent to fit these. The corrected value is worked by hand; the check runs against it. Please check these places yourself before you copy them from a book.

| Example | Page | Value | Book | Corrected | Tool | Why |
|---|---|---|---|---|---|---|
| Creep and shrinkage of a composite girder | 34-36 | Total 0-14 d | 18.04 | 41.07 | 41.051 | The book repeats the value of 14-28 days; its own parts add up to 34.26 + 6.81 = 41.07. |
| 10.3-2 Tee beam, links at V = 856 kN | 83-84 | Links Asw/s, mm2/mm | 0.97 | 0.67 | 0.67149 | The book prints 0.97; its own stress gives 0.67. |
| 10.4-1 Footing, perimeter at 2 d | 106-108 | W, m2 | 13.17 | 14.18 | 14.177 | The five parts of the book add up to 14.17, not 13.17. |
| 10.4-1 Footing, perimeter at 2 d | 106-108 | Stress with moment, MPa | 0.172 | 0.1682 | 0.16826 | Follows from the corrected W. |
| 10.4-1 Footing, perimeter at d | 107 | W, m2 | 6.838 | 6.276 | 6.276 | The formula of the book gives 6.276 with its own numbers. |
| 10.4-1 Footing, perimeter at d | 107 | Stress with moment, MPa | 0.425 | 0.4378 | 0.43738 | Follows from the corrected W. |
| 10.5-2 Torsion of an I-girder with slab | 113-115 | Links of the web, mm2/mm | 0.22 | 0.2024 | 0.20074 | The torque and area of the book with its steel stress of 361 MPa give 0.2024. |
| 11.2 Slenderness limit of the pier | 129-130 | Omega | 0.107 | 0.1355 | 0.13546 | The book divides by 34 MPa here but takes fcd = 26.8 MPa two lines before. |
| 11.2 Slenderness limit of the pier | 129-130 | Slenderness limit | 29.608 | 30.24 | 30.299 | Follows from the corrected omega. |
| 11.3 Second order moment of the pier | 131-132 | Second order deflection, m | 0.065 | 0.6413 | 0.64121 | The book divides le2 / r by 10 pi2 = 98.7. The code says c = 10, or 8 for a constant moment. The deflection of the book is ten times too small. |
| 11.3 Second order moment of the pier | 131-132 | Second order moment, kNm | 4906 | 48430 | 48425 | Follows from the divisor above: ten times the value of the book. Do not copy this step of the book. |
| 12.2 Least steel of the same slab | 149-150 | Least steel, mm2/m | 1280.7 | 1113.6 | 1113.6 | The product printed in the book, 0.4 x 1.0 x 3.5 x 175000 / 220, is 1113.6. |
| 12.3 Crack width of the same slab | 149-150 | Crack width, mm | 0.2 | 0.2163 | 0.21636 | The two factors of the book, 287.2 mm and 0.753e-3, give 0.216 mm. |
| 15.1 Ties of a rectangular pier | 193 | Confinement across b | 0.1258 | 0.13242 | 0.13244 | The book divides by the full size of 2.0 and 2.5 m; the clause says the core, 1.9 and 2.4 m. |
| 15.1 Ties of a rectangular pier | 193 | Confinement across h | 0.1341 | 0.13969 | 0.1398 | Same reason. |
| B-1 Shell element, load case 1 | 212-214 | Tension x bottom, MPa | 0.799 | 0.9425 | 0.94199 | The book subtracts the shear stress where the code adds its size. |
| 204-1 Live load on a simple span of 30 m | 14-17 | Moment over the support, kNm, 2 lanes A | -96 | -192.4 | -192.38 | The book gives one lane here and two lanes in all other rows. |
| 214-7 Earthquake, submerged fill | 99-101 | Ca | 0.431 | 0.41834 | 0.41834 | With the lambda and delta of the book the formula and a trial wedge both give 0.418. |
| 214-7 Earthquake, submerged fill | 99-101 | Total force, kN/m | 53.93 | 52.292 | 52.292 | Follows from Ca. |
| 214-7 Earthquake, submerged fill | 99-101 | Total horizontal, kN/m | 53.11 | 51.065 | 51.065 | Follows from Ca, with the lean of the wall. |
| 214-8 Earthquake, partly submerged fill | 102-106 | Ca horizontal, submerged | 0.425 | 0.40852 | 0.40852 | Follows from Ca of 214-7. |
| 214-8 Earthquake, partly submerged fill | 102-106 | Factor at 3 m, submerged | 0.154 | 0.14068 | 0.14067 | Follows from Ca of 214-7. |
| 214-8 Earthquake, partly submerged fill | 102-106 | Force of the surcharge, dry part, kN/m | 11.94 | 7.96 | 7.8343 | The book uses the factor 3 of the fill for the surcharge too; Fig. 14 has 2, which also gives the total of cl. 214.1.2.3. |
| 214-8 Earthquake, partly submerged fill | 102-106 | Moment of the surcharge, dry part, kNm/m | 20.47 | 13.647 | 13.43 | Same factor. |

## IRC:SP:105-2015, Explanatory Handbook to IRC:112-2011

**Creep and shrinkage of a composite girder** (PDF p. 34-36), `irc_creep_shrinkage`. The book takes kh = 0.75 for h0 = 387 mm; interpolation in Table 6.7 gives 0.728, which the tool uses unless kh is given.

| Value | Known | Tool | Difference |
|---|---|---|---|
| Notional size h0, mm | 387 | 386.59 | -0.11 % |
| Autogenous shrinkage, 1e-6 | 65 | 65 | 0.00 % |
| Beta as, 14 d | 0.527 | 0.52685 | -0.03 % |
| Beta as, 28 d | 0.653 | 0.65295 | -0.01 % |
| Beta as, 90 d | 0.85 | 0.85004 | 0.00 % |
| Autogenous left after 14 d | 34.24 | 34.245 | 0.01 % |
| Autogenous 14-28 d | 8.2 | 8.1972 | -0.03 % |
| Autogenous 28-90 d | 12.81 | 12.81 | 0.00 % |
| Autogenous after 90 d | 9.75 | 9.7476 | -0.02 % |
| Drying shrinkage, final | 236.77 | 236.75 | -0.01 % |
| Beta ds, 14 d | 0.02874 | 0.02875 | 0.03 % |
| Beta ds, 28 d | 0.07031 | 0.070327 | 0.02 % |
| Beta ds, 90 d | 0.21845 | 0.21848 | 0.02 % |
| Drying to 14 d | 6.8052 | 6.8065 | 0.02 % |
| Drying to 28 d | 16.647 | 16.65 | 0.02 % |
| Drying to 90 d | 51.718 | 51.726 | 0.02 % |
| Total 0-14 d | 18.04 | 41.051 | see the list above |
| Total 14-28 d | 18.04 | 18.041 | 0.00 % |
| Total 28-90 d | 47.88 | 47.886 | 0.01 % |
| Total after 90 d | 194.78 | 194.77 | -0.00 % |
| Alpha 1 | 0.852 | 0.85198 | -0.00 % |
| Alpha 2 | 0.955 | 0.95526 | 0.03 % |
| Alpha 3 | 0.892 | 0.89188 | -0.01 % |
| Beta fcm | 2.532 | 2.5323 | 0.01 % |
| Phi RH | 1.29 | 1.2904 | 0.03 % |
| Beta t0 | 0.557 | 0.55703 | 0.01 % |
| Beta H | 828.08 | 828 | -0.01 % |
| Phi 0 | 1.82 | 1.8202 | 0.01 % |
| Beta c, 28 d | 0.293 | 0.29258 | -0.14 % |
| Beta c, 90 d | 0.476 | 0.47577 | -0.05 % |
| Creep coefficient, 28 d | 0.533 | 0.53257 | -0.08 % |
| Creep coefficient, 90 d | 0.866 | 0.86601 | 0.00 % |
| Creep strain 14-28 d for 10 MPa | 0.000157 | 0.00015664 | -0.23 % |
| Creep strain 28-90 d | 9.81e-05 | 9.8072e-05 | -0.03 % |
| Creep strain after 90 d | 0.000281 | 0.00028066 | -0.12 % |

**C8.1 Steel of a solid slab** (PDF p. 51-52), `irc_flexure_steel`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Beta 1 | 0.80952 | 0.80952 | 0.00 % |
| Beta 2 | 0.41597 | 0.41597 | -0.00 % |
| fcd, MPa | 15.633 | 15.633 | 0.00 % |
| Neutral axis, mm | 167.02 | 166.92 | -0.06 % |
| Limit of the axis, mm | 393.21 | 393.25 | 0.01 % |
| Lever arm, mm | 568.02 | 568.07 | 0.01 % |
| Steel, mm2 | 4859 | 4858.6 | -0.01 % |

**C8.2 Pier under axial force and bending** (PDF p. 52-54), `irc_section_capacity`. The book rounds the depth of the resultant to 0.42 x.

| Value | Known | Tool | Difference |
|---|---|---|---|
| Moment capacity at N = 17398 kN, kNm | 16399 | 16310 | -0.54 % |

**C8.4 Axial capacity with little eccentricity** (PDF p. 56-57), `irc_section_capacity`. The tool uses a strain of 0.002 in the bars, the book 0.75 fyk.

| Value | Known | Tool | Difference |
|---|---|---|---|
| Compression capacity, kN | 82416 | 82565 | 0.18 % |

**C8.4 Pier with bending about both axes** (PDF p. 56-57), `irc_biaxial_bending`

| Value | Known | Tool | Difference |
|---|---|---|---|
| NEd / NRd | 0.21 | 0.20991 | -0.04 % |
| Alpha | 1.092 | 1.0916 | -0.04 % |
| Use | 0.708 | 0.70809 | 0.01 % |

**C8.3 Prestressed girder with cast slab** (PDF p. 54-56), `irc_section_capacity`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Moment capacity, kNm | 18195 | 18184 | -0.06 % |

**C9.1 Wall, both stresses compressive** (PDF p. 60), `irc_membrane_design`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Steel needed (0 = none) | 0 | 0 | same |

**C9.2 Wall with large shear, 500 mm** (PDF p. 61), `irc_membrane_design`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Tension to carry in y, MPa | 0.81 | 0.80769 | -0.28 % |
| Concrete stress, MPa | 10.01 | 10.008 | -0.02 % |
| Limit, MPa | 9.3368 | 9.3368 | 0.00 % |

**C9.2 Same wall, 600 mm** (PDF p. 61), `irc_membrane_design`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Tension to carry in y, MPa | 0.67 | 0.67308 | 0.46 % |
| Concrete stress, MPa | 8.34 | 8.3397 | -0.00 % |

**10.3-1 Slab without links** (PDF p. 72), `irc_shear_design`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Steel ratio | 0.0057 | 0.005712 | 0.21 % |
| K | 1.53 | 1.5394 | 0.61 % |
| Resistance, kN/m | 302 | 301.3 | -0.23 % |
| Least resistance, kN/m | 221 | 222.95 | 0.88 % |

**10.3-2 Tee beam, links at V = 1234 kN** (PDF p. 83-84), `irc_shear_design`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Shear stress, MPa | 1.34 | 1.3436 | 0.27 % |
| Links Asw/s, mm2/mm | 0.97 | 0.96802 | -0.20 % |
| Largest stress at 45 degrees, MPa | 4.19 | 4.1605 | -0.70 % |
| Largest stress at 21.8 degrees, MPa | 2.89 | 2.8693 | -0.72 % |
| Least links in the web 650 mm | 0.667 | 0.66716 | 0.02 % |

**10.3-2 Tee beam, links at V = 1020 kN** (PDF p. 83-84), `irc_shear_design`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Shear stress, MPa | 2.88 | 2.8875 | 0.26 % |
| Links Asw/s, mm2/mm | 0.8 | 0.80717 | 0.90 % |
| Least links in the web 250 mm | 0.256 | 0.2566 | 0.23 % |

**10.3-2 Tee beam, links at V = 856 kN** (PDF p. 83-84), `irc_shear_design`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Shear stress, MPa | 2.42 | 2.4232 | 0.13 % |
| Links Asw/s, mm2/mm | 0.97 | 0.67149 | see the list above |
| Least links in the web 250 mm | 0.256 | 0.2566 | 0.23 % |

**10.3-2 Tee beam, links at V = 759 kN** (PDF p. 83-84), `irc_shear_design`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Shear stress, MPa | 2.15 | 2.1486 | -0.06 % |
| Links Asw/s, mm2/mm | 0.6 | 0.5954 | -0.77 % |
| Least links in the web 250 mm | 0.256 | 0.2566 | 0.23 % |

**10.3-2 Tee beam, links at V = 544 kN** (PDF p. 83-84), `irc_shear_design`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Shear stress, MPa | 1.54 | 1.54 | -0.00 % |
| Links Asw/s, mm2/mm | 0.43 | 0.42674 | -0.76 % |
| Least links in the web 250 mm | 0.256 | 0.2566 | 0.23 % |

**10.3-2 Same beam at a stress of 4.03 MPa** (PDF p. 84), `irc_shear_design`. The book uses 4.19 MPa as the strut limit at 45 degrees, the formula gives 4.16; near the limit this moves the angle by 0.7 degrees.

| Value | Known | Tool | Difference |
|---|---|---|---|
| Strut angle, degrees | 37.06 | 37.806 | 2.01 % |
| Links Asw/s, mm2/mm | 2.107 | 2.1661 | 2.80 % |

**10.3-3 Box girder, uncracked web, section 1-1** (PDF p. 85-88), `irc_shear_design`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Shear resistance, kN | 4338 | 4368.7 | 0.71 % |

**10.3-3 Box girder, uncracked web, section 2-2** (PDF p. 85-88), `irc_shear_design`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Shear resistance, kN | 4356 | 4386.9 | 0.71 % |

**10.3-3 Box girder, uncracked web, section 3-3** (PDF p. 85-88), `irc_shear_design`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Shear resistance, kN | 4382 | 4412.4 | 0.69 % |

**10.3-3 Box girder, uncracked web, section 4-4** (PDF p. 85-88), `irc_shear_design`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Shear resistance, kN | 2664 | 2683.1 | 0.72 % |

**10.3-3 Same box, level 350 mm below the deck, section 1-1** (PDF p. 88), `irc_shear_design`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Shear resistance, kN | 4813 | 4865.5 | 1.09 % |

**10.3-3 Same box, level 350 mm below the deck, section 2-2** (PDF p. 88), `irc_shear_design`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Shear resistance, kN | 5372 | 5428.1 | 1.04 % |

**10.3-3 Same box, level 350 mm below the deck, section 4-4** (PDF p. 88), `irc_shear_design`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Shear resistance, kN | 3478 | 3503.4 | 0.73 % |

**10.3-3 Links at section 4-4** (PDF p. 87), `irc_shear_design`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Alpha cw | 1.227 | 1.2272 | 0.01 % |
| Strut limit at 45 degrees, kN | 5443 | 5371.5 | -1.31 % |
| Strut limit at 21.8 degrees, kN | 3736 | 3704.5 | -0.84 % |
| Links of one of the two legs, mm2/mm | 0.964 | 0.96469 | 0.07 % |

**10.3-3 Links at section 5-5** (PDF p. 87), `irc_shear_design`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Alpha cw | 1.25 | 1.25 | 0.00 % |
| Strut limit at 45 degrees, kN | 5664 | 5602.1 | -1.09 % |
| Strut limit at 21.8 degrees, kN | 3888 | 3863.5 | -0.63 % |

**10.4-1 Footing, perimeter at 2 d** (PDF p. 106-108), `irc_punching_shear`

| Value | Known | Tool | Difference |
|---|---|---|---|
| K | 1.565 | 1.5657 | 0.04 % |
| Perimeter, m | 11.85 | 11.854 | 0.03 % |
| Area inside, m2 | 10.908 | 10.909 | 0.01 % |
| Soil relief, kN | 1255 | 1255 | 0.00 % |
| Net force, kN | 745 | 744.95 | -0.01 % |
| Resistance, MPa | 0.417 | 0.41754 | 0.13 % |
| Least resistance, MPa | 0.359 | 0.3593 | 0.08 % |
| W, m2 | 13.17 | 14.177 | see the list above |
| Stress with moment, MPa | 0.172 | 0.16826 | see the list above |

**10.4-1 Footing, perimeter at d** (PDF p. 107), `irc_punching_shear`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Perimeter, m | 7.925 | 7.927 | 0.03 % |
| Area inside, m2 | 4.7 | 4.7272 | 0.58 % |
| Net force, kN | 1413 | 1409.1 | -0.28 % |
| Resistance, MPa | 0.834 | 0.83508 | 0.13 % |
| W, m2 | 6.838 | 6.276 | see the list above |
| Stress with moment, MPa | 0.425 | 0.43738 | see the list above |

**10.4-1 Footing, face of the column** (PDF p. 108), `irc_punching_shear`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Perimeter, m | 4 | 4 | 0.00 % |
| W, m2 | 1.5 | 1.5 | 0.00 % |
| Stress, MPa | 1.44 | 1.44 | 0.00 % |
| Limit, MPa | 4.16 | 4.1605 | 0.01 % |

**10.5-1 Torsion of a box girder** (PDF p. 112-113), `irc_torsion_design`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Links, one leg, mm2/mm | 0.32 | 0.32335 | 1.05 % |
| Long steel, mm2/mm | 2.02 | 2.0209 | 0.05 % |

**10.5-1 Torsion of a box girder, struts** (PDF p. 113), `irc_torsion_design`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Largest torque of the struts, kNm | 33077 | 33110 | 0.10 % |

**10.5-2 Torsion of an I-girder with slab** (PDF p. 113-115), `irc_torsion_design`

| Value | Known | Tool | Difference |
|---|---|---|---|
| k, slab | 0.305 | 0.30532 | 0.11 % |
| k, top flange | 0.203 | 0.20374 | 0.36 % |
| k, web | 0.263 | 0.26332 | 0.12 % |
| Torsion constant, 1e8 mm4 | 148.13 | 149.55 | 0.96 % |
| Torque of the slab, kNm | 6.2 | 6.1248 | -1.21 % |
| Torque of the top flange, kNm | 4.28 | 4.2573 | -0.53 % |
| Torque of the web, kNm | 21.57 | 21.393 | -0.82 % |
| Torque of the bottom flange, kNm | 17.97 | 18.225 | 1.42 % |
| Wall of the top flange, m | 0.11 | 0.11 | 0.00 % |
| Ak of the top flange, m2 | 0.0406 | 0.0406 | 0.00 % |
| Links of the top flange, mm2/mm | 0.146 | 0.14529 | -0.49 % |
| Strut limit of the top flange, kNm | 41.67 | 41.698 | 0.07 % |
| Wall of the web, m | 0.1125 | 0.1125 | 0.00 % |
| Ak of the web, m2 | 0.14766 | 0.14766 | 0.00 % |
| Strut limit of the web, kNm | 155 | 155.1 | 0.06 % |
| Links of the web, mm2/mm | 0.22 | 0.20074 | see the list above |

**11.1 Effective length of a tall pier, monolithic top** (PDF p. 128-129), `irc_column_slenderness`

| Value | Known | Tool | Difference |
|---|---|---|---|
| EI / l, 1e7 kNm | 3.347 | 3.347 | -0.00 % |
| k of the base | 0.153 | 0.15326 | 0.17 % |
| k of the top | 0.1 | 0.1 | 0.00 % |
| First factor | 1.267 | 1.2669 | -0.00 % |
| Second factor | 1.236 | 1.2359 | -0.01 % |
| Effective length, m | 58.282 | 58.279 | -0.00 % |

**11.2 Slenderness limit of the pier** (PDF p. 129-130), `irc_column_slenderness`

| Value | Known | Tool | Difference |
|---|---|---|---|
| A | 0.658 | 0.65816 | 0.02 % |
| n | 0.118 | 0.11753 | -0.39 % |
| Radius of gyration, m | 1.241 | 1.2413 | 0.02 % |
| Slenderness | 46.964 | 46.95 | -0.03 % |
| Omega | 0.107 | 0.13546 | see the list above |
| Slenderness limit | 29.608 | 30.299 | see the list above |

**11.3 Second order moment of the pier** (PDF p. 131-132), `irc_column_slenderness`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Effective depth, m | 3.939 | 3.939 | 0.00 % |
| Curvature 1/r0, 1e-6/mm | 1.226 | 1.2264 | 0.04 % |
| Beta | 0.337 | 0.33698 | -0.00 % |
| k phi | 1.539 | 1.5392 | 0.01 % |
| kr | 1 | 1 | 0.00 % |
| Curvature, 1e-6/mm | 1.888 | 1.8877 | -0.02 % |
| Second order deflection, m | 0.065 | 0.64121 | see the list above |
| Second order moment, kNm | 4906 | 48425 | see the list above |

**11.4 Girder before the slab is cast** (PDF p. 133), `irc_thin_beam_stability`

| Value | Known | Tool | Difference |
|---|---|---|---|
| l / b | 29.63 | 29.63 | -0.00 % |
| Limit of l / b | 56.628 | 56.628 | -0.00 % |
| h / b | 1.889 | 1.8889 | -0.01 % |
| Imperfection, m | 0.133 | 0.13333 | 0.25 % |
| 60 b, m | 81 | 81 | 0.00 % |
| 250 b2 / h, m | 178.68 | 178.68 | 0.00 % |

**12.1 Stresses of a slab in service** (PDF p. 147-148), `irc_crack_width`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Uncracked stress, MPa | 7.05 | 7.0531 | 0.04 % |
| Short term axis, mm | 78.02 | 78.025 | 0.01 % |
| Short term I in steel units, 1e6 mm4 | 140.63 | 140.63 | -0.00 % |
| Short term concrete, MPa | 13.98 | 13.982 | 0.01 % |
| Short term steel, MPa | 217.06 | 217.06 | 0.00 % |
| Long term E, GPa | 23.41 | 23.411 | 0.01 % |
| Long term axis, mm | 92.17 | 92.165 | -0.01 % |
| Long term I in steel units, 1e6 mm4 | 128.9 | 128.9 | -0.00 % |
| Long term concrete, MPa | 12.05 | 12.052 | 0.02 % |
| Long term steel, MPa | 221 | 221.01 | 0.00 % |

**12.2 Least steel of the same slab** (PDF p. 149-150), `irc_least_crack_steel`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Least steel, mm2/m | 1280.7 | 1113.6 | see the list above |

**12.3 Crack width of the same slab** (PDF p. 149-150), `irc_crack_width`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Effective height, mm | 85.9 | 85.945 | 0.05 % |
| Effective steel ratio | 0.029 | 0.02924 | 0.83 % |
| Largest distance of cracks, mm | 287.2 | 286.28 | -0.32 % |
| Mean strain, 1e-3 | 0.753 | 0.75578 | 0.37 % |
| Crack width, mm | 0.2 | 0.21636 | see the list above |
| Steel stress for 0.3 mm, MPa | 288 | 279.44 | -2.97 % |

**12.4 Prestressed beam, transfer and decompression** (PDF p. 151-154), `irc_partial_prestress`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Prestressing force, kN | 81.5 | 81.5 | 0.00 % |
| Top stress, MPa | -1.087 | -1.0867 | 0.03 % |
| Bottom stress, MPa | 4.709 | 4.7089 | -0.00 % |
| Steel strain, 1e-3 | 4.179 | 4.1795 | 0.01 % |
| Concrete strain at the steel, 1e-3 | 0.1017 | 0.10171 | 0.01 % |
| Steel force at decompression, kN | 83.483 | 83.483 | 0.00 % |
| Top stress, MPa | 5.334 | 5.3337 | -0.01 % |
| Bottom stress, MPa | -1.623 | -1.6233 | -0.02 % |
| Top strain, 1e-4 | 1.616 | 1.6163 | 0.02 % |
| Compression, kN | 92.006 | 92.006 | -0.00 % |
| Tension, kN | 8.522 | 8.5223 | 0.00 % |
| Moment, kNm | 14.505 | 14.505 | 0.00 % |

**12.4 Same beam cracked, with tension in the concrete** (PDF p. 155-157), `irc_partial_prestress`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Moment at 3 MPa, extra, kNm | 3.098 | 3.0976 | -0.01 % |
| Moment at 3 MPa, kNm | 17.603 | 17.603 | -0.00 % |
| Zero stress, mm | 88.336 | 88.336 | -0.00 % |
| Uncracked depth, mm | 105.56 | 105.56 | 0.00 % |
| Top stress, MPa | 15.387 | 15.387 | -0.00 % |
| Top strain, 1e-4 | 4.663 | 4.6626 | -0.01 % |
| Steel strain, 1e-3 | 5.029 | 5.029 | -0.00 % |
| Steel force, kN | 98.064 | 98.064 | 0.00 % |
| Rise of steel stress, MPa | 145.81 | 145.81 | 0.00 % |
| Compression, kN | 101.94 | 101.94 | 0.00 % |
| Tension in the concrete, kN | 3.875 | 3.8752 | 0.01 % |

**13.1 End block, 400 x 600 mm** (PDF p. 166-167), `irc_end_block`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Mean concrete stress, MPa | 10.03 | 10.025 | -0.05 % |
| Stress limit, MPa | 16.8 | 16.8 | 0.00 % |
| Bursting steel, mm2 | 1732 | 1732.3 | 0.02 % |
| Spalling steel, mm2 | 346.5 | 346.46 | -0.01 % |

**13.1 End block, 500 x 600 mm** (PDF p. 168), `irc_end_block`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Mean concrete stress, MPa | 8.02 | 8.02 | 0.00 % |
| Bursting steel, mm2 | 995.6 | 995.59 | -0.00 % |

**15.1 Ties of a rectangular pier** (PDF p. 193), `irc_ductile_confinement`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Axial force ratio | 0.0914 | 0.091429 | 0.03 % |
| Core area, m2 | 4.56 | 4.56 | 0.00 % |
| Tie area across b, mm2 | 1356.5 | 1357.2 | 0.05 % |
| Tie area across h, mm2 | 1808.6 | 1809.6 | 0.05 % |
| Confinement needed by formula | 0.0732 | 0.073247 | 0.06 % |
| Least confinement | 0.12 | 0.12 | 0.00 % |
| Confinement across b | 0.1258 | 0.13244 | see the list above |
| Confinement across h | 0.1341 | 0.1398 | see the list above |

**15.2 Hoops of a round pier** (PDF p. 194), `irc_ductile_confinement`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Gross area, m2 | 3.7994 | 3.8013 | 0.05 % |
| Core area, m2 | 3.4619 | 3.4636 | 0.05 % |
| Axial force ratio | 0.0902 | 0.090194 | -0.01 % |
| Hoop ratio | 0.0065 | 0.0065246 | 0.38 % |
| Confinement given | 0.1814 | 0.18146 | 0.03 % |
| 1.4 x formula | 0.102 | 0.10189 | -0.10 % |
| Least confinement | 0.18 | 0.18 | 0.00 % |
| Hoop ratio needed | 0.006472 | 0.0064722 | 0.00 % |
| Hoop area needed, mm2 | 311.64 | 311.64 | -0.00 % |
| Hoop bar needed, mm | 19.92 | 19.919 | -0.00 % |

**B-1 Shell element, load case 1** (PDF p. 212-214), `irc_shell_design`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Layer, mm | 112 | 112 | 0.00 % |
| Lever arm, mm | 188 | 188 | 0.00 % |
| Inner layer, mm | 76 | 76 | 0.00 % |
| nx top, kN/m | 274.6 | 274.64 | 0.01 % |
| nx bottom, kN/m | -97.5 | -97.499 | 0.00 % |
| ny top, kN/m | 9.2 | 9.1583 | -0.45 % |
| ny bottom, kN/m | -12.6 | -12.618 | -0.15 % |
| nxy top, kN/m | 18.2 | 18.227 | 0.15 % |
| nxy bottom, kN/m | 8 | 8.0033 | 0.04 % |
| Principal stress top, MPa | 2.5443 | 2.4633 | -3.19 % |
| Principal shear, kN/m | 21.247 | 21.247 | -0.00 % |
| Shear term, kN/m | 46.278 | 45.619 | -1.42 % |
| Tension x bottom, MPa | 0.799 | 0.94199 | see the list above |

**B-1 Shell element, load case 2** (PDF p. 215-216), `irc_shell_design`

| Value | Known | Tool | Difference |
|---|---|---|---|
| nx top, kN/m | -130.3 | -130.27 | 0.02 % |
| nx bottom, kN/m | 55.2 | 55.153 | -0.09 % |
| ny top, kN/m | 99.8 | 99.754 | -0.05 % |
| ny bottom, kN/m | -63.2 | -63.224 | -0.04 % |
| nxy top, kN/m | -4.3 | -4.2549 | 1.05 % |
| nxy bottom, kN/m | 9.6 | 9.5749 | -0.26 % |
| Tension y bottom, MPa | 0.579 | 0.57934 | 0.06 % |
| Concrete bottom, MPa | 0.5073 | 0.50728 | -0.00 % |
| Concrete limit, MPa | 7.261 | 7.2619 | 0.01 % |

**B-1 Is the shell cracked** (PDF p. 217), `irc_shell_design`. phi is a small difference of large numbers; the book rounds its factors. Both say cracked.

| Value | Known | Tool | Difference |
|---|---|---|---|
| J2 | 2.5792 | 2.5792 | 0.00 % |
| J3 | -0.549 | -0.54866 | 0.06 % |
| I1 | 3.19 | 3.19 | 0.00 % |
| cos 3 theta | -0.344 | -0.34413 | -0.04 % |
| Phi (above 0 = cracked) | 0.0213 | 0.021072 | -1.07 % |

**Combinations of a continuous beam, span moment** (PDF p. 208-210), `irc_combine_effects`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Strength, max | 148.5 | 148.5 | 0.00 % |
| Strength, min | 43.125 | 43.125 | 0.00 % |
| Rare, max | 105 | 105 | 0.00 % |
| Rare, min | 48.75 | 48.75 | 0.00 % |
| Frequent, max | 94 | 93.75 | -0.27 % |
| Frequent, min | 51.56 | 51.562 | 0.00 % |

**Combinations of a continuous beam, support moment** (PDF p. 208-210), `irc_combine_effects`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Strength, min | -180.2 | -180.22 | -0.01 % |
| Strength, max | -64.875 | -64.875 | 0.00 % |
| Rare, min | -127.65 | -127.65 | 0.00 % |
| Rare, max | -68.25 | -68.25 | 0.00 % |
| Frequent, min | -114.48 | -114.49 | -0.01 % |

**Combinations of a continuous beam, middle span** (PDF p. 208-210), `irc_combine_effects`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Strength, max | 76 | 75.938 | -0.08 % |
| Strength, min | -16.35 | -16.35 | 0.00 % |
| Rare, max | 52.5 | 52.5 | 0.00 % |
| Rare, min | -4.65 | -4.65 | 0.00 % |
| Frequent, max | 44.06 | 44.062 | 0.01 % |

**C8.1 Same slab in the RC section check** (PDF p. 51-52), `irc_rc_section_check`. The RC check uses the rectangular block, the book the parabola-rectangle.

| Value | Known | Tool | Difference |
|---|---|---|---|
| Moment capacity with 4859 mm2, kNm | 1200 | 1204 | 0.34 % |

**12.1 Same slab in service in the RC section check** (PDF p. 147-148), `irc_rc_section_check`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Concrete stress, MPa | 13.98 | 14.015 | 0.25 % |
| Steel stress, MPa | 217.06 | 216.98 | -0.04 % |

## Commentary with Worked Examples for IRC:6-2017, Volume 2 (Indian Association of Structural Engineers)

**204-1 Live load on a simple span of 30 m** (PDF p. 14-17), `irc_live_load_effects`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Moment over the support, kNm, 70R wheeled | -143 | -143.44 | -0.31 % |
| Moment over the support, kNm, 70R tracked | -47 | -47.388 | -0.83 % |
| Moment over the support, kNm, 2 lanes A | -96 | -192.38 | see the list above |
| Moment over the support, kNm, special vehicle | -135 | -135 | 0.00 % |
| Shear at the support, kN, 70R wheeled | 932 | 932.86 | 0.09 % |
| Shear at the support, kN, 70R tracked | 711 | 711.32 | 0.04 % |
| Shear at the support, kN, 2 lanes A | 910 | 910.74 | 0.08 % |
| Shear at the support, kN, special vehicle | 1890 | 1890 | 0.00 % |
| Moment at L/4, kNm, 70R wheeled | 5010 | 5008.6 | -0.03 % |
| Moment at L/4, kNm, 70R tracked | 4001 | 4000.1 | -0.02 % |
| Moment at L/4, kNm, 2 lanes A | 5062 | 5062.9 | 0.02 % |
| Moment at L/4, kNm, special vehicle | 10125 | 10125 | 0.00 % |
| Shear at L/4, kN, 70R wheeled | 651 | 651.61 | 0.09 % |
| Shear at L/4, kN, 70R tracked | 518 | 518.82 | 0.16 % |
| Shear at L/4, kN, 2 lanes A | 614 | 614.3 | 0.05 % |
| Shear at L/4, kN, special vehicle | 1080 | 1080 | 0.00 % |
| Moment at L/2, kNm, 70R wheeled | 6613 | 6612.6 | -0.01 % |
| Moment at L/2, kNm, 70R tracked | 5335 | 5334.5 | -0.01 % |
| Moment at L/2, kNm, 2 lanes A | 6201 | 6201.3 | 0.01 % |
| Moment at L/2, kNm, special vehicle | 13500 | 13500 | 0.00 % |
| Shear at L/2, kN, 70R wheeled | 370 | 370.36 | 0.10 % |
| Shear at L/2, kN, 70R tracked | 326 | 326.32 | 0.10 % |
| Shear at L/2, kN, 2 lanes A | 302 | 302.68 | 0.22 % |
| Shear at L/2, kN, special vehicle | 495 | 495 | 0.00 % |

**204-2 Live load on three spans of 30 m, one vehicle in a lane** (PDF p. 18-21), `irc_live_load_effects`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Moment in the end span, tracked, kNm, 70R tracked | 4189 | 4190.3 | 0.03 % |
| Hogging in the end span, kNm, 70R wheeled | -1236 | -1237.9 | -0.16 % |
| Hogging in the end span, kNm, 70R tracked | -916 | -915.9 | 0.01 % |
| Hogging in the end span, kNm, 2 lanes A | -1238 | -1239.5 | -0.12 % |
| Support moment, kNm, 70R tracked | -2348 | -2350.2 | -0.09 % |
| Support moment, kNm, special vehicle | -8087 | -8087.2 | -0.00 % |
| Moment at L/4 of the middle span, kNm, 70R wheeled | 2679 | 2678.8 | -0.01 % |
| Moment at L/4 of the middle span, kNm, 70R tracked | 2462 | 2454.4 | -0.31 % |
| Moment at L/4 of the middle span, kNm, 2 lanes A | 2678 | 2677.8 | -0.01 % |
| Hogging there, kNm, 70R wheeled | -2202 | -2203.2 | -0.05 % |
| Hogging there, kNm, 70R tracked | -1616 | -1615.8 | 0.02 % |
| Hogging there, kNm, 2 lanes A | -2225 | -2226.7 | -0.07 % |
| Hogging there, kNm, special vehicle | -4952 | -4956.2 | -0.08 % |
| Moment in the end span, special, kNm, special vehicle | 9908 | 9908.9 | 0.01 % |
| Shear at the end, special, kN, special vehicle | 1645 | 1650.2 | 0.32 % |

**204-2 Same bridge, trains following each other** (PDF p. 18-21), `irc_live_load_effects`. The book does not name the distance of the trains; 19 m between the axles fits its values.

| Value | Known | Tool | Difference |
|---|---|---|---|
| Shear at the end, 70R wheeled, kN | 910 | 912.78 | 0.31 % |
| Moment in the end span, 70R wheeled, kNm | 5461 | 5460.2 | -0.01 % |
| Shear at the end, 2 lanes A, kN | 887 | 888.68 | 0.19 % |
| Moment in the end span, 2 lanes A, kNm | 5175 | 5178 | 0.06 % |
| Support moment, 2 lanes A, kNm | -4775 | -4789.7 | -0.31 % |

**204-2 Special vehicle in one direction only** (PDF p. 18-21), `irc_live_load_effects`. The book moves this vehicle one way here. Both ways gives -2632 and 4706.

| Value | Known | Tool | Difference |
|---|---|---|---|
| Hogging in the end span, kNm | -2327 | -2323.9 | 0.13 % |
| Moment at L/4 of the middle span, kNm | 4378 | 4373.6 | -0.10 % |

**204-3 Pier reactions of a three lane deck** (PDF p. 22-23), `irc_live_load_effects`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Reaction 1A, kN | 469 | 469.43 | 0.09 % |
| Reaction 2A, kN | 938 | 938.87 | 0.09 % |
| Reaction 3A, kN | 1407 | 1408.3 | 0.09 % |
| Reaction 70R wheeled, kN | 961 | 960.98 | -0.00 % |
| Reaction 70R tracked, kN | 730 | 730.57 | 0.08 % |
| Reaction 70R wheeled + A, kN | 1430 | 1430.4 | 0.03 % |
| Reaction 70R tracked + A, kN | 1199 | 1200 | 0.08 % |

**204-3 and 205 Same with the reduction for three lanes** (PDF p. 23-29), `irc_live_load_effects`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Reaction 3A x 0.9, kN | 1266 | 1267.5 | 0.12 % |
| Reaction (70R wheeled + A) x 0.9, kN | 1287 | 1287.4 | 0.03 % |
| Reaction (70R tracked + A) x 0.9, kN | 1079 | 1080 | 0.09 % |
| Moment 1A, kNm | 3101 | 3100.7 | -0.01 % |
| Moment 3A x 0.9, kNm | 8371 | 8371.8 | 0.01 % |
| Moment (70R wheeled + A) x 0.9, kNm | 8742 | 8742 | -0.00 % |
| Moment (70R tracked + A) x 0.9, kNm | 7592 | 7591.7 | -0.00 % |
| Congestion factor | 1.15 | 1.15 | 0.00 % |

**206-1 Railing of a footway** (PDF p. 30-31), `irc_railing_load`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Moment of the rail, kNm | 0.6 | 0.6075 | 1.25 % |
| Shear of the rail, kN | 1.35 | 1.35 | 0.00 % |
| Force on the post, kN | 2.7 | 2.7 | 0.00 % |
| Moment of the post, kNm | 2.97 | 2.97 | 0.00 % |

**206-2 Footway load, span 30 m** (PDF p. 32-33), `irc_load_factors`. IRC:6 gives the footway load in kN since Amendment 6.

| Value | Known | Tool | Difference |
|---|---|---|---|
| Footway load, kN/m2 | 3 | 3 | 0.00 % |

**208-1 Concrete, 30 m, impact** (PDF p. 36), `irc_load_factors`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Class A | 1.125 | 1.125 | 0.00 % |
| 70R wheeled | 1.125 | 1.125 | 0.00 % |
| 70R tracked | 1.1 | 1.1 | 0.00 % |

**208-1 Steel, 30 m, impact** (PDF p. 36), `irc_load_factors`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Class A | 1.21 | 1.2069 | -0.26 % |
| 70R wheeled | 1.21 | 1.2069 | -0.26 % |
| 70R tracked | 1.1 | 1.1 | 0.00 % |

**208-2 Concrete, 20 m, impact** (PDF p. 37), `irc_load_factors`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Class A | 1.173 | 1.1731 | 0.01 % |
| 70R wheeled | 1.173 | 1.1731 | 0.01 % |
| 70R tracked | 1.1 | 1.1 | 0.00 % |

**208-3 Cantilever, 38 m, impact** (PDF p. 38), `irc_load_factors`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Class A | 1.103 | 1.1023 | -0.07 % |
| 70R wheeled | 1.103 | 1.1023 | -0.07 % |
| 70R tracked | 1.1 | 1.1 | 0.00 % |

**208-3 Long span, 100 m, impact** (PDF p. 39), `irc_load_factors`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Class A | 1.088 | 1.0882 | 0.02 % |
| 70R wheeled | 1.088 | 1.0882 | 0.02 % |
| 70R tracked | 1.088 | 1.0882 | 0.02 % |

**208-5 Steel bridge, deck slab 2.167 m, impact** (PDF p. 41), `irc_load_factors`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Class A | 1.5 | 1.5 | 0.00 % |
| 70R wheeled | 1.25 | 1.25 | 0.00 % |
| 70R tracked | 1.25 | 1.25 | 0.00 % |

**208-5 Steel bridge, cross beam 12 m, impact** (PDF p. 42), `irc_load_factors`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Class A | 1.353 | 1.3529 | -0.00 % |
| 70R wheeled | 1.25 | 1.25 | 0.00 % |
| 70R tracked | 1.1 | 1.1 | 0.00 % |

**208-5 Steel bridge, chord 52 m, impact** (PDF p. 42), `irc_load_factors`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Class A | 1.154 | 1.1539 | -0.01 % |
| 70R wheeled | 1.154 | 1.1539 | -0.01 % |
| 70R tracked | 1.1 | 1.1 | 0.00 % |

**209-1 Wind on a simple span, twin box** (PDF p. 41-47), `irc_wind_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Pressure, N/m2 | 443.6 | 443.63 | 0.01 % |
| Drag factor | 2.03 | 2.0311 | 0.06 % |
| Across, kN | 180.8 | 181.38 | 0.32 % |
| Along, kN | 45.2 | 45.346 | 0.32 % |
| Vertical, kN | 329.4 | 329.39 | -0.00 % |
| Pier across, kN | 36.2 | 36.2 | -0.00 % |
| Pier along, kN | 9 | 9.05 | 0.56 % |
| Speed with live load, m/s | 21.71 | 21.718 | 0.04 % |
| Pressure with live load, N/m2 | 283 | 283.43 | 0.15 % |
| Deck with live load, across, kN | 115.4 | 115.88 | 0.42 % |
| Vertical with live load, kN | 210.1 | 210.44 | 0.16 % |
| On the live load, kN | 47.1 | 47.139 | 0.08 % |
| Total across, kN | 162 | 163.02 | 0.63 % |
| Total along, kN | 41 | 40.756 | -0.60 % |
| Height of the total, m | 2.27 | 2.2696 | -0.02 % |
| Pier across with live load, kN | 23.1 | 23.128 | 0.12 % |
| Pier along with live load, kN | 5.8 | 5.7819 | -0.31 % |

**209-2 Bowstring bridge, wind on the windward truss** (PDF p. 48-53), `irc_wind_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Pressure, N/m2 | 655 | 655.26 | 0.04 % |
| Force, kN | 423 | 422.41 | -0.14 % |

**209-2 Bowstring bridge, wind on the deck, first part** (PDF p. 48-53), `irc_wind_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Pressure, N/m2 | 655 | 655.26 | 0.04 % |
| Force, kN | 182 | 181.78 | -0.12 % |

**209-2 Bowstring bridge, wind on the deck, second part** (PDF p. 48-53), `irc_wind_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Pressure, N/m2 | 655 | 655.26 | 0.04 % |
| Force, kN | 184 | 184.52 | 0.28 % |

**209-2 Bowstring bridge, wind on the leeward truss** (PDF p. 48-53), `irc_wind_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Pressure, N/m2 | 655 | 655.26 | 0.04 % |
| Force, kN | 298 | 298.05 | 0.02 % |

**209-2 Bowstring bridge, full wind** (PDF p. 48-53), `irc_wind_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Speed, m/s | 43.15 | 43.154 | 0.01 % |
| Pressure, N/m2 | 1116.9 | 1116.9 | -0.00 % |

**209-3 Wind on two decks side by side** (PDF p. 54-61), `irc_wind_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Speed, m/s | 27.26 | 27.256 | -0.01 % |
| Pressure, N/m2 | 446.7 | 446.71 | 0.00 % |
| Drag factor | 2.07 | 2.072 | 0.10 % |
| Across, kN | 209 | 209.53 | 0.26 % |
| Along, kN | 52.3 | 52.383 | 0.16 % |
| Vertical of both decks, kN | 663.3 | 663.36 | 0.01 % |
| Pier across, kN | 94.3 | 94.345 | 0.05 % |
| Pressure with live load, N/m2 | 286.6 | 286.57 | -0.01 % |
| Deck with live load, kN | 134.1 | 134.42 | 0.24 % |
| On the live load, kN | 47.7 | 47.663 | -0.08 % |
| Pier with live load, kN | 60.5 | 60.524 | 0.04 % |

**210-1 Water current on pier, cap and well** (PDF p. 62-65), `irc_water_current`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Pier, 35 degrees, across the pier, kN | 15.18 | 15.175 | -0.03 % |
| Cap, 35 degrees, across the pier, kN | 3.44 | 3.4381 | -0.06 % |
| Well, 35 degrees, across the pier, kN | 6.68 | 6.6786 | -0.02 % |
| Pier, 35 degrees, along the pier, kN | 30.95 | 30.951 | 0.00 % |
| Cap, 35 degrees, along the pier, kN | 7.01 | 7.0123 | 0.03 % |
| Well, 35 degrees, along the pier, kN | 13.62 | 13.622 | 0.01 % |
| Pier, 5 degrees, along the pier, kN | 45.78 | 45.776 | -0.01 % |
| Cap, 5 degrees, along the pier, kN | 10.37 | 10.371 | 0.01 % |
| Well, 5 degrees, along the pier, kN | 20.15 | 20.146 | -0.02 % |
| Pier, 0 degrees, along the pier, kN | 46.13 | 46.126 | -0.01 % |
| Cap, 0 degrees, along the pier, kN | 10.45 | 10.45 | 0.00 % |
| Well, 0 degrees, along the pier, kN | 20.3 | 20.3 | 0.00 % |

**210-2 Water current on an open foundation pier** (PDF p. 66-68), `irc_water_current`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Pier, 0 degrees, along the pier, kN | 41.18 | 41.184 | 0.01 % |
| Pier, 20 degrees, across the pier, kN | 4.82 | 4.8176 | -0.05 % |
| Pier, 20 degrees, along the pier, kN | 36.37 | 36.366 | -0.01 % |

**210-3 Water current on pier, pile cap and piles** (PDF p. 69-72), `irc_water_current`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Pier, 50 degrees, across the pier, kN | 92.28 | 92.277 | -0.00 % |
| Cap, 50 degrees, across the pier, kN | 13.94 | 13.938 | -0.02 % |
| Piles, 50 degrees, across the pier, kN | 19.34 | 19.339 | -0.01 % |
| Pier, 50 degrees, along the pier, kN | 19.06 | 19.058 | -0.01 % |
| Cap, 50 degrees, along the pier, kN | 9.81 | 9.8133 | 0.03 % |
| Piles, 50 degrees, along the pier, kN | 13.62 | 13.616 | -0.03 % |
| Pier, 10 degrees, across the pier, kN | 4.74 | 4.7416 | 0.03 % |
| Cap, 10 degrees, across the pier, kN | 0.72 | 0.71618 | -0.53 % |
| Piles, 10 degrees, across the pier, kN | 0.99 | 0.99372 | 0.38 % |
| Pier, 10 degrees, along the pier, kN | 44.74 | 44.735 | -0.01 % |
| Cap, 10 degrees, along the pier, kN | 23.03 | 23.035 | 0.02 % |
| Piles, 10 degrees, along the pier, kN | 31.96 | 31.961 | 0.00 % |

**211-1 Bearings of a simple span, 70R wheeled** (PDF p. 73-74), `irc_bearing_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Fixed bearing, kN | 306 | 305.55 | -0.15 % |
| Free bearing, kN | 206 | 205.55 | -0.22 % |

**211-1 Bearings of a simple span, 2 lanes A** (PDF p. 73-74), `irc_bearing_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Fixed bearing, kN | 254 | 254.45 | 0.18 % |
| Free bearing, kN | 204 | 204.45 | 0.22 % |

**211-1 Bearings of a simple span, special vehicle** (PDF p. 73-74), `irc_bearing_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Fixed bearing, kN | 257 | 256.5 | -0.19 % |
| Free bearing, kN | 257 | 256.5 | -0.19 % |

**211-2 Pier between spans of 30 and 40 m, 70R wheeled** (PDF p. 75-77), `irc_bearing_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Case I, kN | 373 | 373.38 | 0.10 % |
| Case II, kN | 236 | 235.71 | -0.12 % |

**211-2 Pier between spans of 30 and 40 m, 2 lanes A** (PDF p. 75-77), `irc_bearing_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Case I, kN | 281 | 281.69 | 0.25 % |
| Case II, kN | 151 | 151.59 | 0.39 % |

**211-2 Pier between spans of 30 and 40 m, special vehicle** (PDF p. 75-77), `irc_bearing_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Case I, kN | 255 | 254.65 | -0.14 % |
| Case II, kN | 120 | 119.55 | -0.38 % |

**211-3 Continuous bridge, 70R wheeled** (PDF p. 78-80), `irc_bearing_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Fixed bearing, kN | 371 | 370.96 | -0.01 % |

**211-3 Continuous bridge, 2 lanes A** (PDF p. 78-80), `irc_bearing_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Fixed bearing, kN | 338 | 338.2 | 0.06 % |

**211-3 Continuous bridge, special vehicle** (PDF p. 78-80), `irc_bearing_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Fixed bearing, kN | 391 | 391 | 0.00 % |

**212-1 Centrifugal force** (PDF p. 81-82), `irc_centrifugal_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Force, kN | 239 | 239.09 | 0.04 % |
| Moment at the pier cap, kNm | 1004 | 1004.2 | 0.02 % |

**213-1 Buoyancy of an underpass** (PDF p. 83-84), `irc_buoyancy`. Surfacing is put in as 88 / 0.9 because the book does not reduce it.

| Value | Known | Tool | Difference |
|---|---|---|---|
| Uplift, kN/m | 846 | 846 | 0.00 % |
| Safety | 1.12 | 1.1189 | -0.10 % |

**214-1 Active pressure, fill with a slope of 20 degrees** (PDF p. 85-86), `irc_earth_pressure`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Ka | 0.414 | 0.4142 | 0.05 % |
| Pressure at the base, kN/m2 | 43.39 | 43.392 | 0.01 % |
| Force, kN/m | 126.27 | 126.27 | 0.00 % |
| Horizontal, kN/m | 118.66 | 118.66 | -0.00 % |
| Vertical, kN/m | 43.19 | 43.187 | -0.01 % |
| Point above the base, m | 2.44 | 2.4444 | 0.18 % |

**214-1 Same at the stem** (PDF p. 86), `irc_earth_pressure`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Ka | 0.442 | 0.4418 | -0.05 % |
| Pressure, kN/m2 | 37.38 | 37.376 | -0.01 % |
| Force, kN/m | 87.83 | 87.834 | 0.00 % |
| Horizontal, kN/m | 81.18 | 81.185 | 0.01 % |
| Vertical, kN/m | 33.52 | 33.523 | 0.01 % |
| Point above the base, m | 1.974 | 1.974 | 0.00 % |

**214-2 Well foundation, active and passive** (PDF p. 87-88), `irc_earth_pressure`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Ka | 0.297 | 0.29731 | 0.11 % |
| Active pressure, kN/m2 | 59.4 | 59.463 | 0.11 % |
| Active force, kN/m | 594 | 594.63 | 0.11 % |
| Active horizontal, kN/m | 558.18 | 558.77 | 0.11 % |
| Active vertical, kN/m | 203.16 | 203.38 | 0.11 % |
| Kp | 6.11 | 6.1054 | -0.08 % |
| Passive pressure, kN/m2 | 1221.1 | 1221.1 | 0.00 % |

**214-3 Pressure at rest** (PDF p. 89), `irc_earth_pressure`

| Value | Known | Tool | Difference |
|---|---|---|---|
| K0 | 0.43 | 0.42642 | -0.83 % |
| Pressure, kN/m2 | 23.03 | 23.027 | -0.01 % |
| Force, kN/m | 34.54 | 34.54 | 0.00 % |

**214-4 Live load surcharge** (PDF p. 90-91), `irc_earth_pressure`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Ka | 0.315 | 0.31515 | 0.05 % |
| Pressure of the fill, kN/m2 | 28.36 | 28.363 | 0.01 % |
| Surcharge, kN/m2 | 6.81 | 6.8072 | -0.04 % |
| Total at the base, kN/m2 | 35.17 | 35.171 | 0.00 % |
| Force of the surcharge, kN/m | 34.09 | 34.036 | -0.16 % |

**214-5 Earthquake, dry fill** (PDF p. 92-95), `irc_earth_pressure`. From 214-2 on the book leaves the lean of the wall (2.4 degrees) out of the horizontal part, although it counted it in 214-1. The tool always counts it: 1.6 % less.

| Value | Known | Tool | Difference |
|---|---|---|---|
| Lambda, + Av | 6.68 | 6.6839 | 0.06 % |
| Lambda, - Av | 7.01 | 7.0094 | -0.01 % |
| Ca, + Av | 0.409 | 0.40858 | -0.10 % |
| Ca, - Av | 0.394 | 0.39409 | 0.02 % |
| Total force, kN/m | 91.92 | 91.93 | 0.01 % |
| Horizontal, kN/m | 86.4 | 84.971 | -1.65 % |
| Static force, kN/m | 70.91 | 70.909 | -0.00 % |
| Static horizontal, kN/m | 66.63 | 65.541 | -1.63 % |
| Increment, horizontal, kN/m | 19.742 | 19.43 | -1.58 % |

**214-6 Earthquake, surcharge** (PDF p. 96-98), `irc_earth_pressure`. From 214-2 on the book leaves the lean of the wall (2.4 degrees) out of the horizontal part, although it counted it in 214-1. The tool always counts it: 1.6 % less.

| Value | Known | Tool | Difference |
|---|---|---|---|
| Total force, kN/m | 44.12 | 44.127 | 0.01 % |
| Static force, kN/m | 34 | 34.036 | 0.11 % |
| Static horizontal, kN/m | 32 | 31.46 | -1.69 % |
| Increment, kN/m | 10.08 | 10.091 | 0.10 % |
| Increment, horizontal, kN/m | 9.5 | 9.3266 | -1.83 % |
| Point above the base / h | 0.66 | 0.66 | 0.00 % |

**214-7 Earthquake, submerged fill** (PDF p. 99-101), `irc_earth_pressure`. The book puts Ws = 20 (kN/m3) into the formula for lambda, but the clause asks for g/cm3, 2.0. That raises lambda from 7.0 to 13.2 degrees and the earthquake force by 20 %. The value 20 is used here only to repeat the numbers of the book; the tool refuses it.

| Value | Known | Tool | Difference |
|---|---|---|---|
| Lambda, degrees | 7.03 | 7.0322 | 0.03 % |
| Ca | 0.431 | 0.41834 | see the list above |
| Total force, kN/m | 53.93 | 52.292 | see the list above |
| Total horizontal, kN/m | 53.11 | 51.065 | see the list above |

**214-8 Earthquake, partly submerged fill** (PDF p. 102-106), `irc_earth_pressure`. The book puts Ws = 20 (kN/m3) into the formula for lambda, but the clause asks for g/cm3, 2.0. That raises lambda from 7.0 to 13.2 degrees and the earthquake force by 20 %. The value 20 is used here only to repeat the numbers of the book; the tool refuses it.

| Value | Known | Tool | Difference |
|---|---|---|---|
| Ka horizontal | 0.296 | 0.29129 | -1.59 % |
| Ca horizontal, dry | 0.384 | 0.37765 | -1.65 % |
| Ca horizontal, submerged | 0.425 | 0.40852 | see the list above |
| Factor at the top | 0.263 | 0.25907 | -1.49 % |
| Factor at 3 m, dry | 0.105 | 0.10363 | -1.31 % |
| Factor at 3 m, submerged | 0.154 | 0.14067 | see the list above |
| Force, dry fill, kN/m | 12.79 | 12.591 | -1.56 % |
| Moment, dry fill, kNm/m | 14.92 | 14.689 | -1.55 % |
| Point, dry fill, m | 1.17 | 1.1667 | -0.28 % |
| Force of the surcharge, dry part, kN/m | 11.94 | 7.8343 | see the list above |
| Moment of the surcharge, dry part, kNm/m | 20.47 | 13.43 | see the list above |
| Point of the surcharge, dry part, m | 1.71 | 1.7143 | 0.25 % |

**215-1 Box girder, temperature gradient, heating** (PDF p. 107-111), `irc_temperature_stress`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Area, m2 | 6 | 6 | 0.00 % |
| Inertia, m4 | 8.652 | 8.6523 | 0.00 % |
| Centroid, m | 1.128 | 1.1276 | -0.04 % |
| Restraint force, kN | 10091 | 10091 | 0.00 % |
| Restraint moment, kNm | 9477.5 | 9473.5 | -0.04 % |
| Heating at 0.00 m, MPa | 4.13 | 4.1324 | 0.06 % |
| Heating at 0.15 m, MPa | -1.17 | -1.1682 | 0.16 % |
| Heating at 0.40 m, MPa | -2.48 | -2.4784 | 0.06 % |
| Heating at 2.85 m, MPa | 0.2 | 0.20408 | 2.04 % |
| Heating at 3.00 m, MPa | 1.2 | 1.1999 | -0.01 % |

**215-1 Same, cooling** (PDF p. 112-115), `irc_temperature_stress`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Restraint force, kN | 9230.5 | 9230.5 | -0.00 % |
| Restraint moment, kNm | 3338.4 | 3334.7 | -0.11 % |
| Cooling at 0.00 m, MPa | -2.22 | -2.2246 | -0.21 % |
| Cooling at 0.25 m, MPa | 1.6 | 1.5995 | -0.03 % |
| Cooling at 0.50 m, MPa | 1.78 | 1.7803 | 0.02 % |
| Cooling at 2.50 m, MPa | 1.01 | 1.0095 | -0.05 % |
| Cooling at 2.75 m, MPa | 0.6 | 0.59632 | -0.61 % |
| Cooling at 3.00 m, MPa | -1.8 | -1.7968 | 0.18 % |

**215-3 Continuity moments, two spans** (PDF p. 118-121), `irc_temperature_stress`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Heating, kNm | 14247 | 14210 | -0.26 % |
| Heating at 0.00 m, MPa | 5.99 | 5.9843 | -0.09 % |
| Heating at 0.15 m, MPa | 0.44 | 0.43741 | -0.59 % |
| Heating at 0.40 m, MPa | -1.28 | -1.2834 | -0.27 % |
| Heating at 2.85 m, MPa | -2.63 | -2.6247 | 0.20 % |
| Heating at 3.00 m, MPa | -1.88 | -1.8752 | 0.25 % |

**215-3 Continuity moments, three spans** (PDF p. 122-124), `irc_temperature_stress`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Heating, kNm | 11398 | 11368 | -0.26 % |
| Heating at 0.00 m, MPa | 5.62 | 5.6139 | -0.11 % |
| Heating at 0.40 m, MPa | -1.52 | -1.5225 | -0.16 % |
| Heating at 2.85 m, MPa | -2.06 | -2.0589 | 0.05 % |
| Heating at 3.00 m, MPa | -1.27 | -1.2602 | 0.77 % |

**215-3 Cooling at the support, two spans** (PDF p. 121), `irc_temperature_stress`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Cooling at 0.00 m, MPa | -2.88 | -2.8765 | 0.12 % |
| Cooling at 0.25 m, MPa | 1.09 | 1.0921 | 0.19 % |
| Cooling at 0.50 m, MPa | 1.42 | 1.4175 | -0.18 % |
| Cooling at 2.50 m, MPa | 1.81 | 1.8029 | -0.39 % |
| Cooling at 2.75 m, MPa | 1.54 | 1.5343 | -0.37 % |
| Cooling at 3.00 m, MPa | -0.71 | -0.71436 | -0.61 % |

**215-3 Cooling at the support, three spans** (PDF p. 124), `irc_temperature_stress`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Cooling at 0.00 m, MPa | -2.75 | -2.7461 | 0.14 % |
| Cooling at 0.25 m, MPa | 1.19 | 1.1936 | 0.30 % |
| Cooling at 0.50 m, MPa | 1.49 | 1.49 | 0.00 % |
| Cooling at 2.50 m, MPa | 1.65 | 1.6442 | -0.35 % |
| Cooling at 2.75 m, MPa | 1.35 | 1.3467 | -0.25 % |
| Cooling at 3.00 m, MPa | -0.93 | -0.93085 | -0.09 % |

**215-2 Range of temperature, concrete bridge** (PDF p. 116-117), `irc_bridge_temperature`. The rise is not compared: Amendment 6 has added 4 C to the highest temperature since the book was printed.

| Value | Known | Tool | Difference |
|---|---|---|---|
| Fall, C | 35.5 | 35.5 | 0.00 % |
| Setting, upper, C | 29.7 | 29.7 | 0.00 % |
| Setting, lower, C | 9.7 | 9.7 | 0.00 % |

**215-2 Range of temperature, metal bridge, no snow** (PDF p. 116-117), `irc_bridge_temperature`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Rise, C | 50.5 | 50.5 | 0.00 % |
| Fall, C | 45.5 | 45.5 | 0.00 % |
| Setting, upper, C | 29.7 | 29.7 | 0.00 % |
| Setting, lower, C | 9.7 | 9.7 | 0.00 % |

**215-2 Range of temperature, metal bridge in snow** (PDF p. 117), `irc_bridge_temperature`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Highest, C | 50 | 50 | 0.00 % |
| Lowest, C | -35 | -35 | 0.00 % |
| Rise, C | 52.5 | 52.5 | 0.00 % |
| Fall, C | 52.5 | 52.5 | 0.00 % |

**220-1 Barge impact, loaded** (PDF p. 125-128), `irc_barge_impact`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Energy, Nm | 1.667e+06 | 1.667e+06 | 0.00 % |
| Damage, mm | 319.4 | 319.44 | 0.01 % |
| Force, kN | 6511 | 6511.1 | 0.00 % |
| Force per metre, kN/m | 16278 | 16278 | -0.00 % |

**220-1 Barge impact, empty** (PDF p. 128), `irc_barge_impact`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Energy, Nm | 6.0543e+05 | 6.0543e+05 | 0.00 % |
| Damage, mm | 119.7 | 119.68 | -0.01 % |
| Force, kN | 6191 | 6191.5 | 0.01 % |
| Force per metre, kN/m | 15479 | 15479 | -0.00 % |

**221-1 Snow load** (PDF p. 129-130), `irc_snow_load`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Line load, kN/m, 0.25 m | 9.375 | 9.375 | 0.00 % |
| Moment at L/2, kNm, 0.25 m | 1052 | 1054.7 | 0.26 % |
| Moment at L/4, kNm, 0.25 m | 788 | 791.02 | 0.38 % |
| Shear, kN, 0.25 m | 141 | 140.62 | -0.27 % |
| Line load, kN/m, 0.5 m | 18.75 | 18.75 | 0.00 % |
| Moment at L/2, kNm, 0.5 m | 2104 | 2109.4 | 0.26 % |
| Moment at L/4, kNm, 0.5 m | 1577 | 1582 | 0.32 % |
| Shear, kN, 0.5 m | 281 | 281.25 | 0.09 % |
| Line load, kN/m, 0.7 m | 26.25 | 26.25 | 0.00 % |
| Moment at L/2, kNm, 0.7 m | 2946 | 2953.1 | 0.24 % |
| Moment at L/4, kNm, 0.7 m | 2208 | 2214.8 | 0.31 % |
| Shear, kN, 0.7 m | 394 | 393.75 | -0.06 % |

**222-1 Vehicle collision at 80 km/h** (PDF p. 131-133), `irc_vehicle_collision`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Speed factor | 1.78 | 1.7778 | -0.12 % |
| Residual, normal, kN | 445 | 444.44 | -0.12 % |
| Main, normal, kN | 890 | 888.89 | -0.12 % |
| Residual, parallel, kN | 890 | 888.89 | -0.12 % |
| Main, parallel, kN | 1780 | 1777.8 | -0.12 % |

**222-1 Vehicle collision at 40 km/h** (PDF p. 131-133), `irc_vehicle_collision`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Speed factor | 0.5 | 0.5 | 0.00 % |
| Residual, normal, kN | 125 | 125 | 0.00 % |
| Main, normal, kN | 250 | 250 | 0.00 % |
| Residual, parallel, kN | 250 | 250 | 0.00 % |
| Main, parallel, kN | 500 | 500 | 0.00 % |

**222-3 Collision with a foot bridge at 80 km/h** (PDF p. 136), `irc_vehicle_collision`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Normal, kN | 178 | 177.78 | -0.12 % |
| Parallel, kN | 178 | 177.78 | -0.12 % |

**222-3 Collision with a foot bridge at 40 km/h** (PDF p. 136), `irc_vehicle_collision`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Normal, kN | 50 | 50 | 0.00 % |
| Parallel, kN | 50 | 50 | 0.00 % |

**B-1 Curved box girder, overturning, live load leading** (PDF p. 137-146), `irc_equilibrium_check`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Overturning, kNm | 32579 | 32575 | -0.01 % |
| Restoring, kNm | 36669 | 36671 | 0.00 % |

**B-1 Same with centrifugal force, no congestion** (PDF p. 147), `irc_equilibrium_check`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Overturning, kNm | 31498 | 31499 | 0.00 % |

**B-1 Same, wind leading** (PDF p. 148), `irc_equilibrium_check`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Overturning, kNm | 30317 | 30315 | -0.01 % |

**B-1 Same, wind leading, with centrifugal force** (PDF p. 149), `irc_equilibrium_check`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Overturning, kNm | 29488 | 29490 | 0.01 % |

**B-1 Same, special vehicle** (PDF p. 150), `irc_equilibrium_check`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Overturning, kNm | 32142 | 32144 | 0.01 % |

**B-2.1 Combinations at the middle of the end span, without congestion** (PDF p. 152), `irc_combine_effects`

| Value | Known | Tool | Difference |
|---|---|---|---|
| live load leading, permanent loads adding, kNm | 24739 | 24738 | -0.00 % |
| wind leading, permanent loads adding, kNm | 22925 | 22924 | -0.01 % |
| wind alone, permanent loads adding, kNm | 16645 | 16644 | -0.01 % |
| special vehicle, permanent loads adding, kNm | 27796 | 27795 | -0.00 % |
| live load leading, permanent loads relieving, kNm | 20267 | 20266 | -0.00 % |
| wind leading, permanent loads relieving, kNm | 18453 | 18452 | -0.00 % |
| wind alone, permanent loads relieving, kNm | 12173 | 12172 | -0.01 % |
| special vehicle, permanent loads relieving, kNm | 23324 | 23323 | -0.00 % |

**B-2.1 Combinations at the middle of the end span, with congestion** (PDF p. 152), `irc_combine_effects`

| Value | Known | Tool | Difference |
|---|---|---|---|
| live load leading, permanent loads adding, kNm | 25968 | 25966 | -0.01 % |
| wind leading, permanent loads adding, kNm | 23867 | 23866 | -0.01 % |
| live load leading, permanent loads relieving, kNm | 21496 | 21495 | -0.01 % |
| wind leading, permanent loads relieving, kNm | 19395 | 19394 | -0.01 % |

**B-2.1 Combinations at the inner support, without congestion** (PDF p. 153), `irc_combine_effects`

| Value | Known | Tool | Difference |
|---|---|---|---|
| live load leading, permanent loads adding, kNm | -29237 | -29238 | -0.00 % |
| wind leading, permanent loads adding, kNm | -27696 | -27696 | -0.00 % |
| wind alone, permanent loads adding, kNm | -22205 | -22205 | 0.00 % |
| special vehicle, permanent loads adding, kNm | -31180 | -31181 | -0.00 % |
| live load leading, permanent loads relieving, kNm | -23271 | -23272 | -0.00 % |
| wind leading, permanent loads relieving, kNm | -21730 | -21730 | -0.00 % |
| wind alone, permanent loads relieving, kNm | -16239 | -16239 | 0.00 % |
| special vehicle, permanent loads relieving, kNm | -25215 | -25215 | 0.00 % |

**B-2.1 Combinations at the inner support, with congestion** (PDF p. 153), `irc_combine_effects`

| Value | Known | Tool | Difference |
|---|---|---|---|
| live load leading, permanent loads adding, kNm | -30311 | -30312 | -0.00 % |
| wind leading, permanent loads adding, kNm | -28519 | -28520 | -0.00 % |
| live load leading, permanent loads relieving, kNm | -24345 | -24346 | -0.00 % |
| wind leading, permanent loads relieving, kNm | -22553 | -22554 | -0.00 % |

**B-2.1 Combinations at the quarter of the middle span, hogging, without congestion** (PDF p. 154), `irc_combine_effects`

| Value | Known | Tool | Difference |
|---|---|---|---|
| live load leading, permanent loads adding, kNm | -4700 | -4699.3 | 0.01 % |
| wind leading, permanent loads adding, kNm | -3929 | -3928.3 | 0.02 % |
| wind alone, permanent loads adding, kNm | -1370 | -1369.6 | 0.03 % |
| special vehicle, permanent loads adding, kNm | -7045 | -7044.9 | 0.00 % |
| live load leading, permanent loads relieving, kNm | -4332 | -4331.2 | 0.02 % |
| wind leading, permanent loads relieving, kNm | -3561 | -3560.2 | 0.02 % |
| wind alone, permanent loads relieving, kNm | -1002 | -1001.5 | 0.05 % |
| special vehicle, permanent loads relieving, kNm | -6677 | -6676.8 | 0.00 % |

**B-2.1 Combinations at the quarter of the middle span, hogging, with congestion** (PDF p. 154), `irc_combine_effects`

| Value | Known | Tool | Difference |
|---|---|---|---|
| live load leading, permanent loads adding, kNm | -5200 | -5200.3 | -0.01 % |
| live load leading, permanent loads relieving, kNm | -4832 | -4832.2 | -0.00 % |
| wind leading, permanent loads relieving, kNm | -3945 | -3944.3 | 0.02 % |

**B-2.2 Combinations of a simple span** (PDF p. 155-156), `irc_combine_effects`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Live load with congestion, wind, kNm | 51159 | 51160 | 0.00 % |
| Special vehicle, kNm | 50794 | 50795 | 0.00 % |

**B-2.2 Largest strength load, Annex B of Amendment 8** (PDF p. Annex B-2.2), `irc_combine_effects`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Live load leading = 135 + 17.5 + 75 + 18 | 245.5 | 245.5 | 0.00 % |

## IRC:112-2020, tables of the code

**Table 6.5, M20** (Table 6.5), `irc_concrete_properties`. The table is rounded to two figures.

| Value | Known | Tool | Difference |
|---|---|---|---|
| fcm, MPa | 30 | 30 | 0.00 % |
| fctm, MPa | 1.9 | 1.9083 | 0.44 % |
| Ecm, GPa | 29 | 28.608 | -1.35 % |
| eps_c1, 1e-3 | 1.9 | 1.8742 | -1.36 % |
| eps_c2, 1e-3 | 2 | 2 | 0.00 % |
| eps_cu2, 1e-3 | 3.5 | 3.5 | 0.00 % |
| exponent_n | 2 | 2 | 0.00 % |

**Table 6.5, M25** (Table 6.5), `irc_concrete_properties`. The table is rounded to two figures.

| Value | Known | Tool | Difference |
|---|---|---|---|
| fcm, MPa | 35 | 35 | 0.00 % |
| fctm, MPa | 2.2 | 2.2144 | 0.66 % |
| Ecm, GPa | 30 | 29.962 | -0.13 % |
| eps_c1, 1e-3 | 2 | 1.966 | -1.70 % |
| eps_c2, 1e-3 | 2 | 2 | 0.00 % |
| eps_cu2, 1e-3 | 3.5 | 3.5 | 0.00 % |
| exponent_n | 2 | 2 | 0.00 % |

**Table 6.5, M30** (Table 6.5), `irc_concrete_properties`. The table is rounded to two figures.

| Value | Known | Tool | Difference |
|---|---|---|---|
| fcm, MPa | 40 | 40 | 0.00 % |
| fctm, MPa | 2.5 | 2.5006 | 0.02 % |
| Ecm, GPa | 31 | 31.187 | 0.60 % |
| eps_c1, 1e-3 | 2 | 2.049 | 2.45 % |
| eps_c2, 1e-3 | 2 | 2 | 0.00 % |
| eps_cu2, 1e-3 | 3.5 | 3.5 | 0.00 % |
| exponent_n | 2 | 2 | 0.00 % |

**Table 6.5, M35** (Table 6.5), `irc_concrete_properties`. The table is rounded to two figures.

| Value | Known | Tool | Difference |
|---|---|---|---|
| fcm, MPa | 45 | 45 | 0.00 % |
| fctm, MPa | 2.8 | 2.7713 | -1.03 % |
| Ecm, GPa | 32 | 32.308 | 0.96 % |
| eps_c1, 1e-3 | 2.1 | 2.1252 | 1.20 % |
| eps_c2, 1e-3 | 2 | 2 | 0.00 % |
| eps_cu2, 1e-3 | 3.5 | 3.5 | 0.00 % |
| exponent_n | 2 | 2 | 0.00 % |

**Table 6.5, M40** (Table 6.5), `irc_concrete_properties`. The table is rounded to two figures.

| Value | Known | Tool | Difference |
|---|---|---|---|
| fcm, MPa | 50 | 50 | 0.00 % |
| fctm, MPa | 3 | 3.0293 | 0.98 % |
| Ecm, GPa | 33 | 33.346 | 1.05 % |
| eps_c1, 1e-3 | 2.2 | 2.1958 | -0.19 % |
| eps_c2, 1e-3 | 2 | 2 | 0.00 % |
| eps_cu2, 1e-3 | 3.5 | 3.5 | 0.00 % |
| exponent_n | 2 | 2 | 0.00 % |

**Table 6.5, M45** (Table 6.5), `irc_concrete_properties`. The table is rounded to two figures.

| Value | Known | Tool | Difference |
|---|---|---|---|
| fcm, MPa | 55 | 55 | 0.00 % |
| fctm, MPa | 3.3 | 3.2767 | -0.70 % |
| Ecm, GPa | 34 | 34.313 | 0.92 % |
| eps_c1, 1e-3 | 2.3 | 2.2616 | -1.67 % |
| eps_c2, 1e-3 | 2 | 2 | 0.00 % |
| eps_cu2, 1e-3 | 3.5 | 3.5 | 0.00 % |
| exponent_n | 2 | 2 | 0.00 % |

**Table 6.5, M50** (Table 6.5), `irc_concrete_properties`. The table is rounded to two figures.

| Value | Known | Tool | Difference |
|---|---|---|---|
| fcm, MPa | 60 | 60 | 0.00 % |
| fctm, MPa | 3.5 | 3.5152 | 0.43 % |
| Ecm, GPa | 35 | 35.221 | 0.63 % |
| eps_c1, 1e-3 | 2.3 | 2.3235 | 1.02 % |
| eps_c2, 1e-3 | 2 | 2 | 0.00 % |
| eps_cu2, 1e-3 | 3.5 | 3.5 | 0.00 % |
| exponent_n | 2 | 2 | 0.00 % |

**Table 6.5, M55** (Table 6.5), `irc_concrete_properties`. The table is rounded to two figures.

| Value | Known | Tool | Difference |
|---|---|---|---|
| fcm, MPa | 65 | 65 | 0.00 % |
| fctm, MPa | 3.7 | 3.7458 | 1.24 % |
| Ecm, GPa | 36 | 36.076 | 0.21 % |
| eps_c1, 1e-3 | 2.4 | 2.3819 | -0.76 % |
| eps_c2, 1e-3 | 2 | 2 | 0.00 % |
| eps_cu2, 1e-3 | 3.5 | 3.5 | 0.00 % |
| exponent_n | 2 | 2 | 0.00 % |

**Table 6.5, M60** (Table 6.5), `irc_concrete_properties`. The table is rounded to two figures.

| Value | Known | Tool | Difference |
|---|---|---|---|
| fcm, MPa | 70 | 70 | 0.00 % |
| fctm, MPa | 4 | 3.9695 | -0.76 % |
| Ecm, GPa | 37 | 36.888 | -0.30 % |
| eps_c1, 1e-3 | 2.4 | 2.4372 | 1.55 % |
| eps_c2, 1e-3 | 2 | 2 | 0.00 % |
| eps_cu2, 1e-3 | 3.5 | 3.5 | 0.00 % |
| exponent_n | 2 | 2 | 0.00 % |

**Table 6.5, M65** (Table 6.5), `irc_concrete_properties`. The table is rounded to two figures.

| Value | Known | Tool | Difference |
|---|---|---|---|
| fcm, MPa | 75 | 75 | 0.00 % |
| fctm, MPa | 4.4 | 4.4172 | 0.39 % |
| Ecm, GPa | 38 | 37.659 | -0.90 % |
| eps_c1, 1e-3 | 2.5 | 2.4899 | -0.40 % |
| eps_c2, 1e-3 | 2.1 | 2.1227 | 1.08 % |
| eps_cu2, 1e-3 | 3.3 | 3.3298 | 0.90 % |
| exponent_n | 1.9 | 1.8879 | -0.64 % |

**Table 6.5, M70** (Table 6.5), `irc_concrete_properties`. The table is rounded to two figures.

| Value | Known | Tool | Difference |
|---|---|---|---|
| fcm, MPa | 80 | 80 | 0.00 % |
| fctm, MPa | 4.5 | 4.5434 | 0.96 % |
| Ecm, GPa | 38 | 38.395 | 1.04 % |
| eps_c1, 1e-3 | 2.5 | 2.5402 | 1.61 % |
| eps_c2, 1e-3 | 2.2 | 2.2197 | 0.90 % |
| eps_cu2, 1e-3 | 3.1 | 3.0677 | -1.04 % |
| exponent_n | 1.7 | 1.7127 | 0.75 % |

**Table 6.5, M75** (Table 6.5), `irc_concrete_properties`. The table is rounded to two figures.

| Value | Known | Tool | Difference |
|---|---|---|---|
| fcm, MPa | 85 | 85 | 0.00 % |
| fctm, MPa | 4.7 | 4.6629 | -0.79 % |
| Ecm, GPa | 39 | 39.1 | 0.26 % |
| eps_c1, 1e-3 | 2.6 | 2.5884 | -0.45 % |
| eps_c2, 1e-3 | 2.3 | 2.288 | -0.52 % |
| eps_cu2, 1e-3 | 2.9 | 2.8835 | -0.57 % |
| exponent_n | 1.6 | 1.5895 | -0.65 % |

**Table 6.5, M80** (Table 6.5), `irc_concrete_properties`. The table is rounded to two figures.

| Value | Known | Tool | Difference |
|---|---|---|---|
| fcm, MPa | 90 | 90 | 0.00 % |
| fctm, MPa | 4.8 | 4.7764 | -0.49 % |
| Ecm, GPa | 40 | 39.776 | -0.56 % |
| eps_c1, 1e-3 | 2.6 | 2.6347 | 1.33 % |
| eps_c2, 1e-3 | 2.3 | 2.3442 | 1.92 % |
| eps_cu2, 1e-3 | 2.8 | 2.7599 | -1.43 % |
| exponent_n | 1.5 | 1.5069 | 0.46 % |

**Table 6.5, M85** (Table 6.5), `irc_concrete_properties`. The table is rounded to two figures.

| Value | Known | Tool | Difference |
|---|---|---|---|
| fcm, MPa | 95 | 95 | 0.00 % |
| fctm, MPa | 4.9 | 4.8845 | -0.32 % |
| Ecm, GPa | 40 | 40.427 | 1.07 % |
| eps_c1, 1e-3 | 2.7 | 2.6792 | -0.77 % |
| eps_c2, 1e-3 | 2.4 | 2.3933 | -0.28 % |
| eps_cu2, 1e-3 | 2.7 | 2.682 | -0.67 % |
| exponent_n | 1.5 | 1.4548 | -3.01 % |

**Table 6.5, M90** (Table 6.5), `irc_concrete_properties`. The table is rounded to two figures.

| Value | Known | Tool | Difference |
|---|---|---|---|
| fcm, MPa | 100 | 100 | 0.00 % |
| fctm, MPa | 5 | 4.9877 | -0.25 % |
| Ecm, GPa | 41 | 41.053 | 0.13 % |
| eps_c1, 1e-3 | 2.7 | 2.7222 | 0.82 % |
| eps_c2, 1e-3 | 2.4 | 2.4374 | 1.56 % |
| eps_cu2, 1e-3 | 2.6 | 2.6367 | 1.41 % |
| exponent_n | 1.4 | 1.4246 | 1.75 % |

**Tables 15.3 and 15.4, M20 with Fe 500** (Tables 15.3, 15.4), `irc_anchorage_lap`. The table rests on tension strengths rounded to one decimal.

| Value | Known | Tool | Difference |
|---|---|---|---|
| Bond stress, MPa | 1.95 | 2.0037 | 2.76 % |
| Anchorage / bar | 54 | 54.246 | 0.46 % |

**Tables 15.3 and 15.4, M25 with Fe 500** (Tables 15.3, 15.4), `irc_anchorage_lap`. The table rests on tension strengths rounded to one decimal.

| Value | Known | Tool | Difference |
|---|---|---|---|
| Bond stress, MPa | 2.25 | 2.3251 | 3.34 % |
| Anchorage / bar | 47 | 46.748 | -0.54 % |

**Tables 15.3 and 15.4, M30 with Fe 500** (Tables 15.3, 15.4), `irc_anchorage_lap`. The table rests on tension strengths rounded to one decimal.

| Value | Known | Tool | Difference |
|---|---|---|---|
| Bond stress, MPa | 2.7 | 2.6256 | -2.75 % |
| Anchorage / bar | 40 | 41.398 | 3.49 % |

**Tables 15.3 and 15.4, M35 with Fe 500** (Tables 15.3, 15.4), `irc_anchorage_lap`. The table rests on tension strengths rounded to one decimal.

| Value | Known | Tool | Difference |
|---|---|---|---|
| Bond stress, MPa | 3 | 2.9098 | -3.01 % |
| Anchorage / bar | 36 | 37.355 | 3.76 % |

**Tables 15.3 and 15.4, M40 with Fe 500** (Tables 15.3, 15.4), `irc_anchorage_lap`. The table rests on tension strengths rounded to one decimal.

| Value | Known | Tool | Difference |
|---|---|---|---|
| Bond stress, MPa | 3.2 | 3.1808 | -0.60 % |
| Anchorage / bar | 34 | 34.173 | 0.51 % |

**Tables 15.3 and 15.4, M45 with Fe 500** (Tables 15.3, 15.4), `irc_anchorage_lap`. The table rests on tension strengths rounded to one decimal.

| Value | Known | Tool | Difference |
|---|---|---|---|
| Bond stress, MPa | 3.4 | 3.4406 | 1.19 % |
| Anchorage / bar | 32 | 31.592 | -1.27 % |

**Tables 15.3 and 15.4, M50 with Fe 500** (Tables 15.3, 15.4), `irc_anchorage_lap`. The table rests on tension strengths rounded to one decimal.

| Value | Known | Tool | Difference |
|---|---|---|---|
| Bond stress, MPa | 3.75 | 3.6909 | -1.58 % |
| Anchorage / bar | 29 | 29.449 | 1.55 % |

**Tables 15.3 and 15.4, M55 with Fe 500** (Tables 15.3, 15.4), `irc_anchorage_lap`. The table rests on tension strengths rounded to one decimal.

| Value | Known | Tool | Difference |
|---|---|---|---|
| Bond stress, MPa | 4 | 3.9331 | -1.67 % |
| Anchorage / bar | 27 | 27.636 | 2.36 % |

**Tables 15.3 and 15.4, M60 with Fe 500** (Tables 15.3, 15.4), `irc_anchorage_lap`. The table rests on tension strengths rounded to one decimal.

| Value | Known | Tool | Difference |
|---|---|---|---|
| Bond stress, MPa | 4.3 | 4.168 | -3.07 % |
| Anchorage / bar | 25 | 26.079 | 4.32 % |

**Fatigue: 25 mm bars, 40 MPa from the train, 30 m simple span** (Annexure A-8), `irc_fatigue_check`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Lambda s1 | 1.18 | 1.18 | 0.00 % |
| Equivalent range = 1.4 x 1.18 x 1.025 x 40, MPa | 67.732 | 67.732 | 0.00 % |
| Resistance between 16 and 40 mm, MPa | 191.25 | 191.25 | 0.00 % |

**Fatigue: curved tendon over an inner support, critical length 50 m** (Annexure A-8), `irc_fatigue_check`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Lambda s1 half way between 1.05 and 1.40 | 1.225 | 1.225 | 0.00 % |
| Lambda s2 = (0.5 / 2)^(1/7) | 0.82034 | 0.82034 | -0.00 % |
| Joint factor = 1.3 (1 - 2 / 26) | 1.2 | 1.2 | 0.00 % |
| Equivalent range, MPa | 43.261 | 43.261 | -0.00 % |

**Web less a grouted steel duct wider than b / 8** (cl. 10.3.3.3 (5), Amendment 1), `irc_shear_design`

| Value | Known | Tool | Difference |
|---|---|---|---|
| 300 - 0.5 x 90, mm | 255 | 255 | 0.00 % |

**Precast girder 30 m, flange 0.8 m, depth 1.8 m** (cl. 11.4), `irc_girder_stability`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Slenderness | 37.5 | 37.5 | 0.00 % |
| Limit = 70 / (h/b)^(1/3) | 53.42 | 53.42 | 0.00 % |
| Restraints not further than 60 b, m | 48 | 48 | 0.00 % |

## IRC:6-2017, tables of the code

**Clause 208, concrete, 9 m** (cl. 208), `irc_load_factors`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Class A | 1.3 | 1.3 | 0.00 % |
| 70R wheeled | 1.25 | 1.25 | 0.00 % |
| 70R tracked | 1.1 | 1.1 | 0.00 % |

**Clause 208, concrete, 12 m** (cl. 208), `irc_load_factors`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Class A | 1.25 | 1.25 | 0.00 % |
| 70R wheeled | 1.25 | 1.25 | 0.00 % |
| 70R tracked | 1.1 | 1.1 | 0.00 % |

**Clause 208, concrete, 45 m** (cl. 208), `irc_load_factors`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Class A | 1.0882 | 1.0882 | 0.00 % |
| 70R wheeled | 1.0882 | 1.0882 | 0.00 % |
| 70R tracked | 1.0882 | 1.0882 | 0.00 % |

**Table 7, congestion, 10 m** (Table 7), `irc_load_factors`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Congestion factor | 1 | 1 | 0.00 % |

**Table 7, congestion, 30 m** (Table 7), `irc_load_factors`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Congestion factor | 1.15 | 1.15 | 0.00 % |

**Table 7, congestion, 40 m** (Table 7), `irc_load_factors`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Congestion factor | 1.3 | 1.3 | 0.00 % |

**Table 7, congestion, 50 m** (Table 7), `irc_load_factors`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Congestion factor | 1.45 | 1.45 | 0.00 % |

**Table 7, congestion, 60 m** (Table 7), `irc_load_factors`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Congestion factor | 1.6 | 1.6 | 0.00 % |

**Table 7, congestion, 70 m** (Table 7), `irc_load_factors`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Congestion factor | 1.7 | 1.7 | 0.00 % |

**Table 7, congestion, 90 m** (Table 7), `irc_load_factors`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Congestion factor | 1.7 | 1.7 | 0.00 % |

**Table 6, carriageway 5 m** (Table 6), `irc_load_factors`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Design lanes | 1 | 1 | 0.00 % |

**Table 6, carriageway 7.5 m** (Table 6), `irc_load_factors`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Design lanes | 2 | 2 | 0.00 % |

**Table 6, carriageway 9.6 m** (Table 6), `irc_load_factors`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Design lanes | 3 | 3 | 0.00 % |

**Table 6, carriageway 13.1 m** (Table 6), `irc_load_factors`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Design lanes | 4 | 4 | 0.00 % |

**Table 6, carriageway 16.6 m** (Table 6), `irc_load_factors`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Design lanes | 5 | 5 | 0.00 % |

**Table 6, carriageway 20.1 m** (Table 6), `irc_load_factors`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Design lanes | 6 | 6 | 0.00 % |

**Table 12, plain, 10 m** (Table 12), `irc_wind_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Speed, m/s | 27.8 | 27.8 | 0.00 % |
| Pressure, N/m2 | 463.7 | 463.7 | 0.00 % |

**Table 12, plain, 30 m** (Table 12), `irc_wind_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Speed, m/s | 31.4 | 31.4 | 0.00 % |
| Pressure, N/m2 | 590.2 | 590.2 | 0.00 % |

**Table 12, plain, 60 m** (Table 12), `irc_wind_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Speed, m/s | 33.6 | 33.6 | 0.00 % |
| Pressure, N/m2 | 676.3 | 676.3 | 0.00 % |

**Table 12, plain, 100 m** (Table 12), `irc_wind_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Speed, m/s | 35.3 | 35.3 | 0.00 % |
| Pressure, N/m2 | 747 | 747 | 0.00 % |

**Amendment 10, Table A3.1, TC1, 10 m** (Table A3.1), `irc_wind_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Pressure, N/m2 | 720.37 | 720.37 | 0.00 % |

**Amendment 10, Table A3.1, TC2, 10 m** (Table A3.1), `irc_wind_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Pressure, N/m2 | 653.4 | 653.4 | 0.00 % |

**Amendment 10, Table A3.1, TC3, 10 m** (Table A3.1), `irc_wind_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Pressure, N/m2 | 541.08 | 541.08 | 0.00 % |

**Amendment 10, Table A3.1, TC4, 10 m** (Table A3.1), `irc_wind_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Pressure, N/m2 | 418.18 | 418.18 | -0.00 % |

**Amendment 10, Table A3.1, TC2, 15 m** (Table A3.1), `irc_wind_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Pressure, N/m2 | 720.37 | 720.37 | 0.00 % |

**Amendment 10, Table A3.1, TC2, 20 m** (Table A3.1), `irc_wind_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Pressure, N/m2 | 748.08 | 748.08 | -0.00 % |

**Amendment 10, Table A3.1, TC2, 30 m** (Table A3.1), `irc_wind_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Pressure, N/m2 | 819.62 | 819.62 | 0.00 % |

**Amendment 10, Table A3.1, TC2, 50 m** (Table A3.1), `irc_wind_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Pressure, N/m2 | 894.44 | 894.44 | -0.00 % |

**Amendment 10, Table A3.2, TC2, 10 m** (Table A3.2), `irc_wind_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Hourly pressure, N/m2 | 293.31 | 293.31 | 0.00 % |

**Amendment 10, Table A3.2, TC2, 30 m** (Table A3.2), `irc_wind_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Hourly pressure, N/m2 | 407.79 | 407.79 | -0.00 % |

**Amendment 10, Table A3.2, TC3, 10 m** (Table A3.2), `irc_wind_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Hourly pressure, N/m2 | 163.35 | 163.35 | 0.00 % |

**Amendment 10, Table A3.2, TC4, 10 m** (Table A3.2), `irc_wind_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Hourly pressure, N/m2 | 37.64 | 37.636 | -0.01 % |

**Amendment 6, Table 15A: rectangle 0.8 m, 50 mm surfacing** (Fig. 15a, Table 15A), `irc_temperature_stress`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Heating force = 300 (0.15 (17.8 + 4) / 2 + 0.24 x 4 / 2 + 0.17 x 2.1 / 2) kN | 681.75 | 681.75 | -0.00 % |

## Closed formula of structural mechanics, worked by hand

**Submerged fill in an earthquake with the density in g/cm3** (IRC:6-2017 cl. 214.1.2.5), `irc_earth_pressure`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Lambda = atan(2 x 0.12 / 1.024), degrees | 13.191 | 13.191 | -0.00 % |
| Ca from a trial wedge, highest thrust of 200000 wedges | 0.51852 | 0.51852 | 0.00 % |

**Wind of Amendment 10 on 30 m, by hand** (IRC:6 cl. 209, Amendment 10), `irc_wind_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Pressure = 653.40 (39 / 33)2, N/m2 | 912.6 | 912.6 | -0.00 % |
| Across = p x 60 x 1.5, kN | 82.134 | 82.134 | -0.00 % |
| Along = 25 %, kN | 20.534 | 20.534 | -0.00 % |
| Vertical = p x 252 x 0.9, kN | 206.98 | 206.98 | 0.00 % |
| With live load the speed falls to 36 m/s: pressure 0.6 x 36 x 36, N/m2 | 777.6 | 777.6 | 0.00 % |

**Metal bridge, shade -10 to 45 C** (IRC:6 cl. 215.2, Amendment 6), `irc_bridge_temperature`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Highest = shade + 15 C | 60 | 60 | 0.00 % |
| Lowest = shade - 10 C | -20 | -20 | 0.00 % |
| Rise from the lower setting temperature | 52.5 | 52.5 | 0.00 % |
| Fall from the upper one | 47.5 | 47.5 | 0.00 % |

**Metal bridge, shade -5.8 to 45.2 C** (IRC:6 cl. 215.2, Amendment 6), `irc_bridge_temperature`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Highest = shade + 15 C | 60.2 | 60.2 | 0.00 % |
| Lowest = shade - 10 C | -15.8 | -15.8 | 0.00 % |
| Rise from the lower setting temperature | 50.5 | 50.5 | 0.00 % |
| Fall from the upper one | 45.5 | 45.5 | 0.00 % |

**Concrete bridge, shade -5.8 to 45.2 C** (IRC:6 cl. 215.2, Amendment 6), `irc_bridge_temperature`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Highest = shade + 4 C | 49.2 | 49.2 | 0.00 % |
| Lowest = shade | -5.8 | -5.8 | 0.00 % |

**Construction stage: strength** (IRC:6 Table B.2, Amendment 8), `irc_combine_effects`

| Value | Known | Tool | Difference |
|---|---|---|---|
| 1.35 x 120 + 1.5 x 10 + 1.5 x 8 | 189 | 189 | 0.00 % |
| Rare: 120 + 10 + 8 | 138 | 138 | 0.00 % |

**Accident with traffic** (IRC:6 Table B.2, Amendment 8), `irc_combine_effects`

| Value | Known | Tool | Difference |
|---|---|---|---|
| 100 + 0.75 x 40 + 500 | 630 | 630 | 0.00 % |

**Tracked vehicle of 70R on a simple span of 20 m** (by hand), `irc_live_load_effects`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Largest reaction = 1.1 x 700 (1 - 4.57 / 40), kN | 682.03 | 682 | -0.00 % |
| Largest moment = 1.1 x 700 (20 / 4 - 4.57 / 8), kNm | 3410.1 | 3409.7 | -0.01 % |

**Concrete bridge in a mild place** (by hand), `irc_bridge_temperature`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Rise with a range below 20 C, with the 4 C of Amendment 6 | 16.5 | 16.5 | 0.00 % |
| Fall | 12.5 | 12.5 | 0.00 % |

**Earth pressure of a smooth vertical wall (Rankine)** (by hand), `irc_earth_pressure`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Ka = tan2(45 - phi/2) | 0.33333 | 0.33333 | -0.00 % |
| Kp = tan2(45 + phi/2) | 3 | 3 | 0.00 % |
| Active force, kN/m | 108 | 108 | 0.00 % |
| Depth without pressure = 2c / (g sqrt Ka), m | 1.9245 | 1.9245 | -0.00 % |
| Passive with cohesion, kN/m2 | 358.64 | 358.64 | -0.00 % |

**Coulomb and Mononobe-Okabe against trial wedges** (by hand), `irc_earth_pressure`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Ka, highest thrust of 200000 wedges | 0.4418 | 0.4418 | 0.00 % |

**Same with an earthquake, level fill** (by hand), `irc_earth_pressure`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Ca, highest thrust of 200000 wedges | 0.40858 | 0.40858 | 0.00 % |

**Slab strip with full plastic steel** (by hand), `irc_flexure_steel`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Steel from C z = M with C = 17/21 fcd b x and z = d - 99/238 x | 1450.1 | 1450.1 | 0.00 % |

**Square column with punching at the face** (by hand), `irc_punching_shear`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Perimeter at 2 d = 4 x 0.4 + pi x 1.0, m | 4.7416 | 4.7416 | -0.00 % |
| Stress there, MPa | 0.67488 | 0.67488 | 0.00 % |
| Stress at the face, MPa | 2 | 2 | 0.00 % |
| Resistance = 0.12 K (80 rho fck)^(1/3), MPa | 0.72173 | 0.72173 | 0.00 % |

**Interface of girder and slab** (by hand), `irc_interface_shear`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Stress = V / (z b), MPa | 0.625 | 0.625 | 0.00 % |
| Resistance = 0.7 x 0.00201 x 434.8, MPa | 0.61174 | 0.61174 | -0.00 % |
| Steel needed, mm2/m | 2053.6 | 2053.6 | -0.00 % |

**Flange of a tee beam** (by hand), `irc_flange_shear`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Stress = dF / (hf dx), MPa | 1.25 | 1.25 | 0.00 % |
| Steel with cot 2, mm2/m | 345 | 345 | 0.00 % |
| With bending = bending + half | 1172.5 | 1172.5 | 0.00 % |

**Least steel for cracking of a slab in tension** (by hand), `irc_least_crack_steel`

| Value | Known | Tool | Difference |
|---|---|---|---|
| As = k kc fct Act / stress = 1 x 1 x 3 x 300000 / 300, mm2 | 3000 | 3000 | 0.00 % |

**Same slab in bending** (by hand), `irc_least_crack_steel`

| Value | Known | Tool | Difference |
|---|---|---|---|
| As with kc = 0.4, mm2 | 600 | 600 | 0.00 % |

**Elastomeric bearings** (by hand), `irc_bearing_force`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Fh / 2 + rating x movement, kN | 220 | 220 | 0.00 % |

**Gradient on a rectangle: no resultant left** (by hand), `irc_temperature_stress`

| Value | Known | Tool | Difference |
|---|---|---|---|
| Heating force from the areas of the old Fig. 17a, kN | 687.75 | 687.75 | 0.00 % |
