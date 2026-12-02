MAIN PARAMETERS - PRACTICE, HIDDEN MOUSE AND PNG STIMULI
Revision: 2026-12-01-target-shape-counterbalance-eyelink

Main trials                   864 (8 blocks x 108)
Practice trials               26 extra: 16 before the first context, 10 before the second
Total session trials          890 including practice
Practice presence             First block 8 present / 8 absent; second block 5 / 5
Distractor contexts           Shape SD: other gray shape; color DD: red circle
Block order                   Grouped by context; odd IDs SD first, even IDs DD first
Blocks per context            4 (432 trials per context)
Present / absent per block    Exactly 54 / 54 (50% / 50%)
Present / absent per context  Exactly 216 / 216
Target                        Gray diamond or gray triangle, fixed per participant
Search display                12 items with balanced, distinct target/distractor locations
Search-bar orientations       36 axial values: 0, 5, ..., 175 degrees
Outer-shape rotation          Independent static angles: 0, 5, ..., 355 degrees
Rotation pivot                Each item center; inner-bar screen angles remain independent
Target absolute-angle counts  Six of each angle in present trials and six in absent trials per context
Distractor angle counts       Exactly 6 of each angle per context, on present trials
Sampling                      Presence-stratified pools; paired SD/DD screening and spatial balance
History screening bins        [-90,-60), [-60,-30), [-30,0), [0,30), [30,60), [60,90)
Usable within-block histories  856 total; 428 per context; previous-present about 214/context
Fixation                      Random 500-800 ms, independently sampled, refresh-frame rounded
EyeLink fixation control      Main only, then 200 ms continuous gaze within 3 deg of center
Search / blank                800 ms / 200 ms
Reproduction                  Hidden cursor; relative circular mouse motion; fresh left click
Response-bar length           1.35 deg (item bars 0.9 deg); both use the same stroke width
Response deadline             3000 ms from response-bar onset
Timeout feedback              Red "too slow" for 500 ms, then next trial
Practice error feedback       Red "wrong" for 500 ms when axial error exceeds 50 deg
PNG stimuli                   Bars and all outlines use calibrated PNG textures
Outline thickness             Shared bar and outline stroke, capped at 0.14 deg or 8 px, whichever is smaller
Initial response orientation  Random start at least 20 degrees from the target (axial distance)
Breaks                        Seven; after each 108 completed trials except the last block
Accuracy feedback in main     None; timeout feedback remains active
Eye tracking                  Select dummy or EyeLink 1000, right eye at 1000 Hz
Lab display                   Fullscreen 1024 x 768, 52.2 cm width, 60 cm viewing distance
Display geometry              Ring radius 5.9143 deg; outline height 2.0 deg; bars 0.9 deg
Stimulus colors               PsychoPy rgb background [0,0,0], gray [.5,.5,.5], red [1,-1,-1]

ACCEPTANCE PARAMETERS - EXPLICIT IMPLEMENTATION DEFAULTS

The PDF defines qualitative criteria. The numerical limits below are
configurable defaults for this implementation, not numerical cutoffs quoted
from the PDF and not a sample-size or power calculation.

Pooled history uniformity     Each six-bin count within +/-20% of its uniform expectation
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
Acceptance calculations are in sequence_sampling.py and spatial_sampling.py. The seed and every
threshold/result are saved with the participant's complete trial plan.
Changing counts requires present and absent totals divisible by 36 per context,
and revalidation.

HOW TO RUN

Keep the Python, Builder and assets files together. Open dimension_weighting.py
in PsychoPy Coder and use the same PsychoPy and EyeLink installation that runs
WP1_180_180_clean. The Coder launcher exposes the monitor dimensions, screen
index and tracker settings in its startup dialog. A screen index of 0 selects
the first display. The optional Builder file dimension_weighting.psyexp uses
the same controller and lab display defaults. Use Coder for display overrides.

Enter a numeric participant ID, e.g. 001 or 002. Odd IDs receive four SD main
blocks followed by four DD main blocks. Even IDs receive the reverse order.
The assignment repeats every four numeric IDs: 001 diamond and SD first,
002 diamond and DD first, 003 triangle and SD first, 004 triangle and DD first.
The same target applies to all practice and main blocks for a participant.
Leave seed blank to generate a new participant-specific sequence, or enter
an integer to replay the same participant ID, seed and experiment revision.
Select dummy for a behavioral or software check. Select eyelink on the lab
station to record gaze. In EyeLink mode the fullscreen window and framebuffer
must match the configured display pixels, and the refresh measurement must
succeed. Leave the EDF name blank for a generated name, or enter up to eight
letters or digits. The default host is 100.1.1.1 and the device path matches WP1.
Press Space to start or continue after breaks. Escape ends the session early
and saves completed trials.
The complete main sequence is generated and screened before the first trial.
Each context starts with its own practice block. Participants complete 16
practice trials and four main blocks in the first context, take a break,
then complete 10 practice trials and four main blocks in the second context.
Practice uses the same display, mouse control, scheduled fixation and timeout
as main. The 26 independently sampled practice trials sit outside the main
acceptance audit. History resets at each block and phase boundary.

Practice and main instructions appear at the start of each context's practice
and main trials. Space continues each screen. There are seven break screens,
including the break immediately before the second practice block.

FILES TO KEEP TOGETHER

  dimension_weighting.psyexp       Editable Builder experiment
  dimension_weighting.py           PsychoPy Coder launcher
  dimension_weighting_runtime.py   Parameters, display, response and trial flow
  dimension_weighting_display.py   WP1 lab monitor geometry and refresh setup
  dimension_weighting_eyelink.py   WP1 EyeLink setup, calibration and acquisition
  sequence_sampling.py             Orientation pools and paired acceptance checks
  spatial_sampling.py              Main-trial location and distance balancing
  assets/bar_white.png             Transparent rectangular bar PNG
  assets/circle_white.png          Reference seamless circle PNG
  assets/stimulus_textures.py      Calibrated circle/diamond/triangle PNG generation
  check_sequence.py                Offline sequence checker; no display required
  example_sequence_audit.json      Example accepted-plan audit, participant 001, seed 123

The example audit contains planned stimulus statistics, not participant responses.
The Builder loop uses len(dw.schedule). Export compiled Builder Python under
a different filename to keep the Coder launcher.

SAMPLING AND SCREENING METHOD

The EyeLink and behavioral versions use the same planned trials for the same
participant ID and seed. This includes practice, main-block order, bar and
outline angles, spatial layout, initial response angle and requested fixation.

The first trial of each block has no lag-1 history. PA denotes a present trial
followed by an absent trial within the same block. PP denotes two successive
present trials. On all eligible trials, the target history is the previous
target angle minus the current target angle, wrapped to [-90, 90). Distractor
history uses the previous distractor angle minus the current target angle.
The six bins use 30-degree intervals with a left-inclusive lower bound.

There are 428 eligible target histories per context. The number of previous-
present histories can range from 212 to 216 because block-ending trials
are excluded. The pooled history screen also checks the previous-distractor
absolute change groups 0-25, 30-55, and 60-90 degrees, which have respective
expectations 11/36, 12/36, and 13/36 on the signed 5-degree grid.

SPATIAL BALANCE

Within each main condition, every position receives 18 targets on
distractor-present trials, 18 targets on distractor-absent trials, and 18
distractors. The target and distractor occupy distinct positions. At ring
separations of one through six steps, both conditions have 40, 39, 39, 39,
39 and 20 same-trial pairs. These counts follow the geometry of the ring.
Each of the first five distances has two possible directions, while the
opposite position has one.

The preceding distractor and current target can also occupy the same
position on successive trials. For ring separations zero through six, the
spatial sampler rounds counts in the ratio 1:2:2:2:2:2:1. SD and DD get the
same counts when they have the same number of eligible pairs. Eligibility
excludes trials across block boundaries and requires a distractor on the
preceding trial. When totals differ, the two distance proportions must
match within 0.5 percentage points in each bin.

The spatial assignment uses a separate seed stream after the orientation
and presence sequence is accepted. Practice positions are sampled
independently. The trial plan includes a spatial audit for main trials.

ORIENTATION AND SEQUENCE CHECKS

Each main condition uses six copies of every target angle on distractor-present
trials and six on distractor-absent trials. On present trials it also uses
six copies of each distractor angle. The target and distractor pools are
shuffled independently before screening. Six signed 30-degree bins cover
the wrapped angular differences.

The original pooled checks keep their 20% relative coverage and matching
limits. Present-to-absent (PA) checks allow 35% relative deviation from
uniform for both lag angle distributions and a 40% relative difference
between SD and DD per bin (6.67 percentage points). Same-trial angle
differences use 25% within-condition and 30% between-condition limits
(5 percentage points between conditions). The two absolute orientations
on the same trial use the pooled dependence thresholds: absolute Pearson
r up to 0.10, maximum circular feature correlation up to 0.15, and
Cramér's V up to 0.20. The smaller PA and PP subsets use limits of 0.20,
0.25, and 0.30 for the same three measures. PA checks compare the two lag
predictors. PP checks compare the same-trial angle difference with each
of the lag predictors.

The sampler draws alternately from the two seeded condition streams and
retains candidates that pass their individual checks. Each valid candidate
is compared with the other condition's retained candidates. The first
compatible pair is accepted, with up to 10,000 draws per condition. The
audit records the selected draw in each condition, total draws, valid
candidates, and pairs compared.

TIMING, RESPONSE AND APPEARANCE

Random 500-800 ms fixation -> EyeLink gaze hold when applicable -> 800 ms
search -> 200 ms blank -> central reproduction with a 3000-ms response
limit. The limit starts at the response
bar's first display flip. A fresh left-button press is timestamped when Pyglet
dispatches it. Dispatch timestamps at or after the deadline are rejected. A
late trial displays red "too slow" for 500 ms and then advances automatically.
Feedback duration is rounded to whole refresh frames. The feedback appears
on the next display refresh after timeout detection.

The cursor is hidden throughout instructions and active trials, including
reproduction. The starting bar is randomized each trial, with a shortest
angular separation of at least 20 degrees from the target. The two
directions of adjustment are equally likely by design.
Circular mouse movement changes the bar by the same angular displacement
from that starting angle. It does not point directly toward the mouse's
absolute screen position. The mouse baseline is captured at the response
bar's first visible refresh. For a held mouse button, release it and press again
to confirm. A press confirms the most recently flipped bar angle, including
when the mouse moves and clicks within the same refresh interval.

If the pointer passes within 0.10 visual degrees of the center, the bar holds
its angle and the movement baseline resets; leaving the center does not
cause a sudden orientation jump. Responses remain continuous, not rounded
to the 5-degree stimulus grid. The cursor is restored when the experiment closes.

The same padded rectangular PNG supplies item bars and the response bar.
Visible item-bar length is 0.9 degrees; response-bar length is 1.35 degrees
(50% longer). Both use the same visible stroke width. PNG canvas padding
is accounted for, so lengths refer to the visible rectangle, not its canvas.
The same texture rotates at every orientation, avoiding vector-line cap changes.

At startup, all three outline PNGs are generated for the monitor profile and
cached beside the session's data under *_stimuli/. The circle uses a closed
analytic annulus tinted gray or red as appropriate. The diamond and triangle
are scaled about their item centers to match the circle's visible diameter,
including the stroke at their tips. Polygon stroke is measured perpendicular
to each side. Keep the supplied assets folder with the experiment.

PRACTICE FEEDBACK

Only practice trials receive accuracy feedback. For a confirmed response:
  error = abs((response - target + 90) % 180 - 90)
If error exceeds 50 degrees, red "wrong" appears for 500 ms. Exactly 50 degrees
is allowed. Smaller errors receive no correctness message. A timeout receives
only "too slow", not "wrong". Main trials have no accuracy feedback; their
3000-ms deadline and "too slow" message remain active.

INSTRUCTION TEXT

Main:
find the {target_shape} and report the angle of the bar inside it by adjusting the bar with the mouse. click to respond. try to react as quick and accurate as possible.

Practice:
this is a practice block. find the {target_shape} and report the angle of the bar inside it by adjusting the bar with the mouse. click to respond. try to react as quick and accurate as possible.

Both instruction screens name the assigned target and add a space-bar start cue.

Outer outlines are upright throughout the experiment. With a diamond target,
the SD distractor is a gray triangle. With a triangle target, it is a gray
diamond. The DD distractor is a red circle for both assignments. An absent
distractor is replaced by an ordinary gray circle, retaining 12 items.
Target and salient distractor locations cannot coincide.

Inner bars have their own absolute screen orientations. The recorded target
and distractor angles, history predictors and acceptance checks use bar
angles. The trial plan records outline angles separately. The optional
ROTATE_ITEM_OUTLINES setting changes the polygons' on-screen height with
rotation.

Each visible outline is 2.0 degrees tall in the default upright display,
including the stroke. The 0.9-degree search bar fits at every bar angle.
The ring radius preserves the old array's adjacent-item spacing (3.0615 deg).
All search outlines and internal/response bars share a stroke capped at
0.14 degrees and 8 pixels. The angular cap gives approximately 2.88 pixels at
the default lab geometry and leaves clearance between adjacent shapes.
White bars/fixation use RGB [1,1,1]. The measured refresh updates both the flip
prediction and dropped-frame threshold. The trial plan saves the requested
and actual display sizes, monitor geometry and effective refresh.

EYE TRACKING

The acquisition settings follow WP1_180_180_clean: EyeLink 1000 Desktop,
right eye at 1000 Hz, and nine-point calibration. In eyelink mode the
operator calibrates after the first practice block, before any main trials.
Recording pauses for the second practice block and resumes for the next main
block using the current calibration. Recording continues across main-block
breaks up to the start of the second practice instructions.

On each main EyeLink trial the cross stays visible after the scheduled
500–800 ms fixation. Search starts after 200 ms of continuous valid gaze
within 3 degrees of center, using the WP1 fixation hold duration and radius.
Missing or out-of-range gaze restarts the hold. After 15 seconds without a
valid hold, the session pauses. On Yoru's recovery screen, press R to
recalibrate or Escape to end the session. Press Space at the calibration
prompt to enter native EyeLink setup. Use the EyeLink setup controls to
complete calibration, then O to leave setup. Yoru retries the same trial
after a successful recalibration. If EyeLink reports that calibration was
cancelled or unsuccessful, Yoru returns to the recovery screen. The
operator can retry as many times as needed. Practice and dummy runs proceed
to search after the scheduled fixation.

EyeLink ioHub HDF5 and the native EDF are written to the session's *_eyelink/
folder, which also contains acquisition_report.json. Event markers link to
trial_number and include TRIALID, trial condition, fixation/search/blank/
response/feedback onsets, fixation gate events, confirmations, timeouts and
TRIAL_RESULT. A result
code of 0 is confirmation, 1 is timeout, and 2 marks an interrupted active
trial. HDF5 onset markers use the actual flip timestamps in ioHub's clock.
EDF messages use tracker time at message receipt. Inspect the acquisition
report after a lab run for EDF, eye samples and experiment messages.

Break message:
feel free to take a break at this point. continue by pressing space bar

SAVED DATA AND OFFLINE INSPECTION

Sessions save CSV, PSYDAT, LOG, *_trial_plan.json and active-trial frame
intervals under data/.
The CSV marks fixation_gate_required and saves the measured gate duration,
continuous hold duration and counts of retries and successful recalibrations
for main EyeLink trials.
The trial plan includes the full planned sequence, source seeds, revision,
thresholds, candidate attempt counts and sequence_validation audit. The CSV
contains completed trial rows, including timeout rows; an aborted session may
not realize plan balance. Filter CSV to nonempty trial_number and
is_practice=False for the 864 main trial rows. trial_number/session_trial_number
run from 1 to 890; experimental_trial_number runs 1 to 864 only in main, and
practice_trial_number runs 1 to 26 only in practice. session_phase identifies
practice versus main. The saved main acceptance audit excludes practice.

For analysis, use block_context for SD versus DD. On absent trials,
condition is absent in both contexts. The CSV records acquisition_mode,
lag1_presence_transition and same_trial_distractor_difference (current
distractor minus current target, wrapped to the axial range). Spatial
separation fields give ring steps and center-to-center degrees for both
the current pair and the previous distractor to the current target.
distractor_present describes the current trial. block numbers
identify 16- or 10-trial practice or 108-trial main blocks; session_phase distinguishes
them, and context_block counts blocks within a context.
lag1_target_difference and lag1_distractor_difference are recomputed from the
actual consecutive displayed stimuli. lag1_*_bin fields use zero-based bins
0-5 in the order above; planned_lag1_* fields allow independent verification.

Timeout rows have response_valid=False and response_timed_out=True.
response_angle, signed_error, confirmation_time and confirmation_rt are missing;
final_displayed_response_angle records the last angle actually flipped to
the screen and is populated for both confirmations and timeouts.
response_end_time records the end of the response window, and feedback_text
records "too slow", "wrong", or no feedback. Initial bar/mouse offset and
separate bar/outline angles are logged. The signed initial response offset
and shortest separation from the target are saved for each trial. A timed-out display still contributes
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
A full 890-trial controller simulation checks both practice blocks, both
practice-to-main transitions, seven breaks, 856 main within-block
histories, bar orientations, hidden relative mouse control,
PNG sizing, confirmed responses, timeouts and feedback. Focused checks exercise
clicks immediately before, exactly at and after the 3000-ms deadline, the
50-degree practice boundary, timeout history, and center/seam mouse movement.
PNG checks verify visible bar lengths/strokes on three monitor profiles and
circle continuity at 3,600 angular samples.
The Builder experiment and Coder launcher use this same runtime. Run
python3 -B -m unittest -v test_dimension_weighting for the headless timing,
mouse response, tracking and acquisition regressions.

Live stimulus appearance, screen timing and physical EyeLink recording still
require verification on the lab equipment.
