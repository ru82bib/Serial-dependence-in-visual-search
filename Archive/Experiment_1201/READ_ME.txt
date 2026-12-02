MAIN PARAMETERS - PRACTICE, HIDDEN MOUSE AND PNG STIMULI
Revision: 2026-11-30-matched-png-outline-strokes

Main trials                   864 (8 blocks x 108)
Practice trials               36 extra: two 18-trial mini-blocks, one SD and one DD
Total session trials          900 including practice
Practice presence             9 present / 9 absent per mini-block
Distractor contexts           Shape SD: gray triangle; color DD: red circle
Block order                   Alternating SD/DD; odd IDs SD first, even IDs DD first
Blocks per context            4 (432 trials per context)
Present / absent per block    Exactly 54 / 54 (50% / 50%)
Present / absent per context  Exactly 216 / 216
Target                        Gray diamond, always present
Search display                12 items at randomized, distinct target/distractor locations
Search-bar orientations       36 axial values: 0, 5, ..., 175 degrees
Outer-shape rotation          Independent static angles: 0, 5, ..., 355 degrees
Rotation pivot                Each item center; inner-bar screen angles remain independent
Target absolute-angle counts  Exactly 12 of each angle per context
Distractor angle counts       Exactly 6 of each angle per context, on present trials
Sampling                      Common balanced pools; independent participant/context shuffles
History screening bins        [-90,-60), [-60,-30), [-30,0), [0,30), [30,60), [60,90)
Usable within-block histories  856 total; 428 per context; previous-present about 214/context
Fixation                      Random 500-800 ms, independently sampled, refresh-frame rounded
Search / blank                800 ms / 200 ms
Reproduction                  Hidden cursor; relative circular mouse motion; fresh left click
Response-bar length           1.35 deg (item bars 0.9 deg); both 8-pixel width
Response deadline             3000 ms from response-bar onset
Timeout feedback              Red "too slow" for 500 ms, then next trial
Practice error feedback       Red "wrong" for 500 ms when axial error exceeds 50 deg
PNG stimuli                   Bars and all outlines use calibrated PNG textures
Outline thickness             Circle reference retained; triangle and diamond match its 8-pixel stroke
Initial response orientation  Independent continuous random angle in [0,180)
Breaks                        Seven; after each 108 completed trials except the last block
Accuracy feedback in main     None; timeout feedback remains active
Eye tracking                  None
Display geometry              Ring radius 5.9143 deg; carrier size 2 deg; bars 0.9 deg
Stroke / colors               8 pixels; background [0,0,0], gray [.5,.5,.5], red [1,-1,-1]

ACCEPTANCE PARAMETERS - EXPLICIT IMPLEMENTATION DEFAULTS

The PDF defines qualitative criteria. The numerical limits below are
configurable defaults for this implementation, not numerical cutoffs quoted
from the PDF and not a sample-size or power calculation.

History-bin uniformity        Each six-bin count within +/-20% of its uniform expectation
Small / medium / large        Absolute changes 0-25 / 30-55 / 60-90 deg; within +/-20% of expected counts
SD/DD history comparability   Per-bin proportion difference <= .20 x (1/6) = 3.33 percentage points
Four presence transitions     Each type within +/-20% of one quarter of eligible transitions
SD/DD transition comparison   Per-type proportion difference <= .20 x (1/4) = 5 percentage points
Raw predictor correlation     Absolute Pearson r <= .10
Circular-feature correlation  Maximum absolute cross-correlation <= .15
Binned predictor association  Six-by-six Cramer's V <= .20
Candidate limit               10,000 independently shuffled candidates per context
On limit reached              Stop before trials; report failure; never relax criteria silently

Edit the main constants and SEQUENCE_CRITERIA near the top of
  dimension_weighting_runtime.py
Acceptance calculations are in sequence_sampling.py. The seed and every
threshold/result are saved with the participant's complete trial plan.
Changing counts requires divisibility by 36 at context level and revalidation.

HOW TO RUN

Extract the complete folder and keep its Python and Builder files together.
Open dimension_weighting.psyexp in PsychoPy Builder, or dimension_weighting.py
in PsychoPy Coder. Both use the same scheduler and the same planned trial count.
The compiled desktop script uses the installed PsychoPy 2026.2.4 compiler.

Enter a numeric participant ID, e.g. 001 or 002. Odd IDs receive
SD-DD-SD-DD-SD-DD-SD-DD; even IDs receive DD-SD-DD-SD-DD-SD-DD-SD.
Leave seed blank to generate a new participant-specific sequence, or enter
an integer to replay the same participant ID, seed and experiment revision.
If Pilot mode substitutes "pilot", replace it with a numeric participant ID.
Press Space to start or continue after breaks. Escape ends the session early.
The complete main sequence is generated and screened before the first trial.
Two practice mini-blocks precede the main experiment. Their order follows the
counterbalanced starting dimension (odd: SD then DD; even: DD then SD). Each
practice mini-block has 18 trials, with 9 present and 9 absent distractors.
Practice uses the same display, mouse control, timing and timeout as main.
Practice stimuli are independently sampled; they are not included in the
main acceptance audit or the 864 main trials. History resets between the
practice mini-blocks and before the first main trial.

Each practice mini-block starts with the practice instructions. After the
36 practice trials, main instructions appear. Space continues each screen.
The seven main-block break screens remain in place.

FILES TO KEEP TOGETHER

  dimension_weighting.psyexp       Editable Builder experiment
  dimension_weighting.py           Compiled desktop launcher
  dimension_weighting_runtime.py   Parameters, display, response and trial flow
  sequence_sampling.py             Independent pools and acceptance checks
  assets/bar_white.png             Transparent rectangular bar PNG
  assets/circle_white.png          Reference seamless circle PNG
  assets/stimulus_textures.py      Calibrated circle/diamond/triangle PNG generation
  check_sequence.py                Offline sequence checker; no display required
  example_sequence_audit.json      Example accepted-plan audit, participant 001, seed 123

The example audit contains planned stimulus statistics, not participant responses.
The Builder loop uses len(dw.schedule); recompiling preserves the planned count.

SAMPLING AND SCREENING METHOD

The common master pools contain 432 target entries (12 copies per orientation)
and 216 salient-distractor entries (6 copies per orientation). Separate copies
of these same multisets are shuffled independently for each context and
participant. These are balanced finite pools, sampled without replacement;
this implements the final acceptance criteria selected from the PDF.

Each candidate contains four 108-trial blocks per context. Each block has an
independently shuffled presence sequence with exactly 54 present and 54 absent
trials. The shuffled target pool supplies all trials; the independently
shuffled distractor pool supplies present trials only. Equal target/distractor
orientations and repeated target orientations are allowed. Other items' inner
bars are independent random draws from the same 36-angle grid.

No target or distractor orientation is calculated from a desired difference.
No final-trial presence status is forced. The previous direct 5-degree
history-difference quota is replaced by checks of complete pool shuffles.
Acceptance conditions introduce constraints in the final retained sequences;
independent INITIAL shuffling does not make an accepted finite sequence iid.

For every within-block consecutive pair:
  delta_target     = wrap180(previous target - current target)
  delta_distractor = wrap180(previous distractor - current target)
  wrap180(x)       = (x + 90) % 180 - 90

The first trial of every block has no eligible history. If the previous
salient distractor was absent, delta_distractor is missing, never zero.
The current trial can be present or absent in the distractor-history analysis.
There are 428 eligible target histories per context. Eligible previous-present
histories vary from 212 to 216, depending on the four block-ending trials.
Actual counts, including present->absent and present->present, are saved.

Six signed bins are left-inclusive and right-exclusive. A difference of +90
wraps to -90, so every possible difference belongs to exactly one bin. All
36 original 5-degree differences remain available in the data. Exact equality
of their individual counts is neither required nor imposed.

Coverage is checked for target histories overall, distractor histories,
and target histories separately after previous-present and previous-absent
trials. For a distribution containing N observations, each of its six bins
must lie within 20% of N/6. For N=214, this allows 29-42 observations per bin.
SD/DD comparisons use proportions because the eligible counts can differ.
The same approximate-comparability rule is applied to all four distributions.
It also checks the small/medium/large physical-change proportions between contexts.

PHYSICAL SMALL AND LARGE CHANGES

The shortest unsigned angle between the previous distractor bar and current
target bar is abs(wrap180(previous distractor - current target)), from 0 to
90 degrees. The audit explicitly groups these into 0-25, 30-55, and 60-90 deg.
For a uniform SIGNED 36-angle grid, these groups contain respectively 11, 12,
and 13 signed levels. Their expected proportions are therefore 11/36, 12/36,
and 13/36, rather than exactly one third each. The unique 0 and 90-degree
endpoints cause this discrete-grid difference. Candidates must stay within
20% of those weighted expectations; SD/DD proportions are also compared
relative to these weights. All 19 unsigned magnitude counts are saved.

Example accepted plan (participant 001, seed 123):
  Physical change group       Shape SD       Color DD
  0-25 degrees                72             70
  30-55 degrees               64             64
  60-90 degrees               78             79
  Eligible previous-present   214            213
The largest deviation from the weighted expectation is about 11%.
This is approximate balance, not a quota on every individual magnitude.

The four presence transitions are PP, PA, AP, AA, where the first letter is
PREVIOUS presence and the second is CURRENT presence. Each is checked against
428/4=107 observations per context, with the stated tolerance. Transitions
across breaks are excluded from every coverage and dependence calculation.
These are approximate constraints, not exact 107-per-type quotas.
Example plan (participant 001, seed 123):
  Previous -> current         Shape SD       Color DD
  Present -> present          104            107
  Present -> absent           110            106
  Absent -> present           110            108
  Absent -> absent            104            107

Target-history/distractor-history dependence is evaluated on the SAME eligible
previous-present transitions, using three complementary diagnostics:
  - Raw signed-angle Pearson correlation.
  - All 16 cross-correlations of sin(2d), cos(2d), sin(4d), cos(4d) features,
    with d converted from degrees to radians. These respect circular wrapping.
  - Cramer's V for the six-by-six joint history-bin table, to check broader
    binned associations including some nonlinear relationships.
Passing these limits bounds the measured associations; it does not prove
statistical independence or exclude every possible nonlinear dependency.

The SD candidate is accepted when its local checks pass. Independent DD
candidates are then generated until local and SD/DD comparison checks pass.
The bounded number of candidates, accepted context seeds, all histograms,
joint tables, diagnostics and pass/fail results are recorded. No response
accuracy, response time or other participant outcome is used to select a plan.

TIMING, RESPONSE AND APPEARANCE

Random 500-800 ms fixation -> 800 ms search -> 200 ms blank -> central
reproduction with a 3000-ms response limit. The limit starts at the response
bar's actual screen onset. Input at or after that deadline is rejected. A
late trial displays red "too slow" for 500 ms and then advances automatically.
Feedback duration is rounded to whole refresh frames. The feedback appears
on the next display refresh after timeout detection.

The cursor is hidden throughout instructions and active trials, including
reproduction. The bar starts at a new independent random angle each trial.
Circular mouse movement changes the bar by the same angular displacement
from that starting angle. It does not point directly toward the mouse's
absolute screen position. The mouse baseline is captured at the response
bar's first visible refresh. Held mouse buttons cannot confirm a new response:
release, then left-click to confirm. No cursor repositioning is used.

If the pointer passes within 0.10 visual degrees of the center, the bar holds
its angle and the movement baseline resets; leaving the center does not
cause a sudden orientation jump. Responses remain continuous, not rounded
to the 5-degree stimulus grid. The cursor is restored when the experiment closes.

The same padded rectangular PNG supplies item bars and the response bar.
Visible item-bar length is 0.9 degrees; response-bar length is 1.35 degrees
(50% longer). Both have an 8-screen-pixel visible width. PNG canvas padding
is accounted for, so lengths refer to the visible rectangle, not its canvas.
The same texture rotates at every orientation, avoiding vector-line cap changes.

Circle outlines use a closed analytic annulus PNG, without a polygon endpoint
or open join. At startup the ring texture is calibrated to the monitor profile
for a 2-degree visible outer diameter and 8-pixel stroke. This generated PNG
is cached beside that session's data under *_stimuli/. Its center and outside
are transparent; the closed ring is tinted gray or red as appropriate.
Keep the supplied assets folder with the experiment. Diamond and triangle
outlines now use PNG textures from the same calibrated stroke pipeline as the
circles. Their centerline vertices and rotation pivots are preserved. The
circle's existing thicker stroke is the reference: each polygon's stroke is
8 pixels perpendicular to its sides. This replaces native vector line widths,
which could appear thinner than the PNG circle. All three outline textures
are generated for the monitor profile under the session's *_stimuli/ folder.

PRACTICE FEEDBACK

Only practice trials receive accuracy feedback. For a confirmed response:
  error = abs((response - target + 90) % 180 - 90)
If error exceeds 50 degrees, red "wrong" appears for 500 ms. Exactly 50 degrees
is allowed. Smaller errors receive no correctness message. A timeout receives
only "too slow", not "wrong". Main trials have no accuracy feedback; their
3000-ms deadline and "too slow" message remain active.

INSTRUCTION TEXT

Main:
find the diamond shape and report its angle by adjusting the bar with the mouse. click to respond. try to react as quick and accurate as possible.

Practice:
this is a practice block. find the diamond shape and report its angle by adjusting the bar with the mouse. click to respond. try to react as quick and accurate as possible.

Both instruction screens add a space-bar start cue.

Each outer shape receives an independent random STATIC rotation about its own
item/bar center on every trial, in 5-degree steps over the full 360 degrees.
It does not spin during the display and does not orbit around the fixation.
Circles have circular symmetry, so their rotation is visually unchanged.
The target remains the gray four-sided outline, which can appear square-like
at some orientations. Participant instructions identify it as the diamond shape. The salient distractor is a rotated gray triangle in SD
or a red circle in DD. An absent distractor
is replaced by an ordinary gray circle, retaining 12 items. Target and salient
distractor locations are independently randomized and cannot coincide.

Inner bars are separate stimuli with their own absolute screen orientations.
Rotating an outer shape does NOT add its angle to its inner bar. The recorded
target/distractor angles, history predictors and acceptance checks therefore
refer to the actual bar angles. A separate seeded stream controls outer-shape
rotation and leaves bar angles, locations, timing and presence sequences intact.
Set ROTATE_ITEM_OUTLINES near the top of the runtime to configure this behavior.
Both outline angles and bar angles are recorded separately.

Circle diameter is 2 degrees. Diamond and triangle geometry are preserved.
The ring radius preserves the old array's adjacent-item spacing (3.0615 deg).
All search outlines and internal/response bars use an 8-pixel stroke. White
bars/fixation use RGB [1,1,1]. The testMonitor profile, fullscreen mode and
1920 x 1200 setting are retained. Use the lab monitor's calibrated profile.

Break message:
feel free to take a break at this point. continue by pressing space bar

SAVED DATA AND OFFLINE INSPECTION

Sessions save CSV, PSYDAT, LOG and *_trial_plan.json under data/.
The trial plan includes the full planned sequence, source seeds, revision,
thresholds, candidate attempt counts and sequence_validation audit. The CSV
contains completed trial rows, including timeout rows; an aborted session may
not realize plan balance. Filter CSV to nonempty trial_number and
is_practice=False for the 864 main trial rows. trial_number/session_trial_number
run from 1 to 900; experimental_trial_number runs 1 to 864 only in main, and
practice_trial_number runs 1 to 36 only in practice. session_phase identifies
practice versus main. The saved main acceptance audit excludes practice.

Primary analysis uses previous_condition, previous_block_context,
previous_distractor_present, lag1_valid and lag1_distractor_difference.
condition and distractor_present describe the CURRENT trial. block numbers
identify 18-trial practice or 108-trial main blocks; session_phase distinguishes
them, and context_block counts blocks within a context.
lag1_target_difference and lag1_distractor_difference are recomputed from the
actual consecutive displayed stimuli. lag1_*_bin fields use zero-based bins
0-5 in the order above; planned_lag1_* fields allow independent verification.

Timeout rows have response_valid=False and response_timed_out=True.
response_angle, signed_error, confirmation_time and confirmation_rt are missing;
final_displayed_response_angle retains the unconfirmed bar angle separately.
response_end_time records the end of the response window, and feedback_text
records "too slow", "wrong", or no feedback. Initial bar/mouse offset and
separate bar/outline angles are logged. A timed-out display still contributes
valid stimulus history to the next trial within its block, but its previous
response angle is missing. No history crosses practice/main or block boundaries.

Angles are axial: 0 vertical, 90 horizontal, clockwise positive. Signed error
is wrap180(response - current target). All item angles, properties, positions,
indices, response angles and timings are saved. Array cells in CSV use Python
list notation; read with ast.literal_eval. The complete plan uses JSON.

To inspect a plan without PsychoPy or opening a display:
  python3 check_sequence.py --participant 001 --seed 123
To save its audit:
  python3 check_sequence.py --participant 001 --seed 123 --save-audit audit.json
These commands use only the Python standard library. Screen acceptance is
performed before data collection. Check realized coverage again after any
trial exclusions; accepted-plan balance does not guarantee post-exclusion balance.

VALIDATION

Checks independently recalculate absolute-angle counts, six-bin histograms,
presence transitions, circular differences and all dependence diagnostics
across multiple participant IDs and seeds. They verify replay, counterbalanced
orders, bounded failure without relaxing limits, and planned/logged predictors.
A full 900-trial controller simulation checks both practice blocks, the
practice/main instruction transition, seven main breaks, 856 main within-block
histories, independent bar/outline rotations, hidden relative mouse control,
PNG sizing, confirmed responses, timeouts and feedback. Focused checks exercise
clicks immediately before, exactly at and after the 3000-ms deadline, the
50-degree practice boundary, timeout history, and center/seam mouse movement.
PNG checks verify visible bar lengths/strokes on three monitor profiles and
circle continuity at 3,600 angular samples.
The editable Builder experiment and compiled launcher use this same runtime.

Live appearance and measured screen timing have not been rechecked for this
revision. The simulation verifies program flow, not physical display timing.
