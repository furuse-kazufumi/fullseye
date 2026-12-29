# アナログ波形の測定 / Analog waveform measurements

電圧・電流・圧力・荷重は符号と単位を保ったまま扱う。全演算は Python の
`fullseye.ledger`、Studio の台帳、MCP のパイプラインで利用できる。

Use the existing signal and table types for voltage, current, pressure, and force.
Keep signed values in engineering units. Operators accept a finite signal with an
explicit sample rate, explicit coordinate/value pairs, or a column table as listed below.

| Operator | Input → output | Interpretation and limits |
|---|---|---|
| `waveform_edges` | Time/level pairs → pulse timing table | State levels are plateau medians in the input unit. Rise and fall time span 10–90% of the state swing. Width spans rising to falling 50% crossings, period spans successive rising 50% crossings, and duty is the high width divided by its enclosing period. Overshoot and undershoot are positive fractions of the swing. Settling spans the 50% crossing to final entry into the selected tolerance band during the observed dwell. Sample brackets and plateau noise give approximate bounds. Missing events give null and ambiguous states raise. These definitions carry no claim of standards conformity. |
| `waveform_harmonics` | Uniform signal, rate in Hz → harmonic and distortion table | A Hann-windowed FFT locates the strongest tone. A continuous-frequency sine fit on the original samples handles leakage from fractional periods. Specify the fundamental when it is weaker than another line, or to fit a sufficiently well-conditioned subperiod record. The table gives peak amplitude, nominal and folded Hz, and an alias flag per order. Colliding orders and orders at DC or Nyquist have unidentifiable amplitudes. THD compares modeled harmonic RMS to fundamental RMS. SNR uses fit residual noise and SINAD includes noise plus harmonic power. ENOB is sine-referred. Frequency and amplitude bounds assume independent equal-variance Gaussian residuals. |
| `waveform_envelope_check` | Good-part columns, candidate pairs → aligned band and excursion intervals | The first subset sets the median template and a separate calibration subset sets one tolerance band over the chosen time or stroke axis. A single bounded shift is determined by mean absolute deviation. Excursions give side, start, end and peak excess in the input unit. Coordinate values hold until the next sample. Incomplete support or too few good parts gives `cannot_tell`. With exchangeable parts, split conformal calibration bounds the marginal record-level false alarm probability across calibrations. A single production batch can have a different rate. Measure it on independent good parts from the same process. |
| `scale_sensor_signal` | Seconds/reading pairs → physical units, bounds and statuses | Presets take numeric mA or V. Two-point mode supplies explicit input and output endpoints. Below the current preset's open-wire threshold the result is `broken_wire`, with a null measurement. Out-of-range readings are labeled separately. Zero in the voltage preset is a valid endpoint. Use stuck detection when a sustained flat reading is abnormal for that process. |
| `align_signals` | Two time/value records with rates → shared seconds, values and validity | Omit missing source rows. Interpolation only spans adjacent source samples, with nulls and validity flags at gaps or outside coverage. Lowering the rate reports alias risk from the declared input bandwidth. If bandwidth is unavailable, the result reports that the risk is unknown. Linear interpolation leaves anti-alias filtering to the caller. |

## CSV から回答まで / CSV to an answer

Use the unit-bearing CSV format of `table_write_csv`. In MCP, open a local CSV
from an allowed folder using `fullseye_load_image` with `kind="text"`. On the returned handle, run a pipeline with
`table_read_csv`, `table_field_signal` with the measurement column name,
then `waveform_harmonics` with the verified sample rate. Read the answer
from the final value handle. A time column with gaps needs clock alignment
or selection of a contiguous segment before this harmonic analysis.

単位付き CSV は `table_read_csv` で読み、`table_field_signal` で列を選ぶ。
標本化周波数を確認して `waveform_harmonics` に渡す。欠測のある区間は切り出すか、
共通の時刻格子にそろえて有効区間を確認する。

In the seeded synthetic stroke test, a band targeting 10% marginal false
alarms rejected 32 of 200 independent good traces (16%) for one fitted
band. The coverage experiment draws the reference parts and held-out parts
independently and reports the realized rate for that band.

## 図の検証表 / Figure gates

| Gate | Evidence produced by `examples/analog_waveform_inspection.py` |
|---|---|
| Subject and input → result → truth | Press-fit cross-section, reference and bad-part force, tolerance band and justified excess. Motor winding, measured current, fitted peaks and injected peaks. |
| Failure and limits | Press-fit highlighted outside interval, and a current trace with harmonic energy against its pure-fundamental trace. |
| Shape and order | Press cross-section from polygon vertices, with clearance before contact. Motor winding circuit from points. Curves maintain increasing sample coordinates. |
| Numbers | Display text is taken from the same run and checked against the synthetic formula. These inspection images have no exhibit ledger entry. |
| Scale, resolution and text | Fixed engineering axes and vector series. The export measures Japanese glyph availability, font size, text extent and zero text overlap with the data area. |
| Rendering and determinism | `Drawing` and the diagram window's `DiagramModel.save` path render the same static frame twice and verify identical PNG bytes. Each PNG is its first, middle and last frame. |
| Samples and runtime | The example reports the displayed time samples, full fit length and elapsed export time. The larger independent coverage runs are in `tests/test_analog_records.py` and `tests/test_analog_waveforms.py`. |
| Regeneration | Use `tools/regen_all.py` and `tools/regen_all.py --check` for the generated operator notes, search and cards. |
