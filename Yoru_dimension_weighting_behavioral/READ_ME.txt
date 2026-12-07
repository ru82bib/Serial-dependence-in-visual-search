YORU DIMENSION WEIGHTING — BEHAVIORAL
Revision: 2026-12-07-samsung-s22e450bw-behavioral

RUN THE EXPERIMENT

Open dimension_weighting_behavioral.py in PsychoPy Coder and click Run.
PsychoPy, NumPy and Pillow are required. The experiment uses a display,
keyboard. Keep the scripts and assets folder together. This version
runs independently of the Yoru EyeLink and WP1 folders.

Use dimension_weighting_behavioral.psyexp for PsychoPy Builder. Both launchers
use the same trial controller. Give any compiled Builder script a different
filename to preserve the Coder launcher.

Enter a numeric participant ID, such as 001. Leave seed blank for a new plan
or enter an integer to replay a participant's schedule. Odd IDs begin with
shape SD and even IDs begin with color DD. Space starts or continues the
session. Escape ends the run and saves completed trials.
The assignment repeats every four numeric IDs: 001 diamond and SD first,
002 diamond and DD first, 003 triangle and SD first, 004 triangle and DD first.
The same target applies to all practice and main blocks for a participant.
The opening screen shows "Your target is the DIAMOND." or "Your target is
the TRIANGLE." with the assigned outline and a bar rotation illustration
before the first practice trial.

The Coder dialog exposes screen choice and monitor dimensions. The lab defaults
are for the Samsung S22E450BW: fullscreen 1680 × 1050, screen index 0,
active panel width 47.376 cm and viewing distance 60 cm. Screen index 0 selects the first display. The launchers
measure refresh and save both the display geometry and effective refresh in the
trial plan.

TASK AND TIMING

Both practice blocks come before the main trials. The starting condition
has 16 practice trials (8 distractor-present and 8 absent), followed by 10
in the other condition (5 present and 5 absent). Each practice screen names
its distractor type, and its first trial shows the distractor. The eight
108-trial main blocks then alternate SD and DD, with seven breaks between
them. Odd IDs
start with SD, and even IDs start with DD. Each main block has 54 present
and 54 absent distractors. There are 890 trials in total. Each break shows
the number of main blocks completed, and the final screen confirms 8 of 8.

Participants find their assigned target shape in an array of 8 items and
reproduce its bar angle with the Left and Right arrow keys. Left turns the
bar counterclockwise and Right turns it clockwise. A tap moves it by 1
degree. Holding a key for 180 ms starts rotation at 110 degrees per second.
Confirm the displayed angle with a fresh Space press. In SD, the other
green shape is the distractor. In DD, the distractor is a red circle.

Each trial uses a 500–800 ms scheduled fixation, a 800 ms search display
and a 200 ms blank, followed by reproduction. The response deadline is
4 seconds from the first display flip of the reproduction bar. The bar starts
at least 20° from the target, with either direction of adjustment equally
likely. Space confirms the last displayed angle. Timeouts show “too slow” for
500 ms. In practice, responses with axial error greater than 50° show
“wrong” for 500 ms.

The schedule, shapes, carriers, bar sizes and response handling follow Yoru.
The upright diamond and triangle match the circle's 2.0° visible height,
including the stroke. The 0.9° search bar fits inside each outline at any
bar angle. The outlines and bars share a stroke capped at 0.14° or 8 pixels,
whichever is smaller. Ring radius is 5.0° and adjacent centers are 3.8268° apart.

SPATIAL BALANCE

Within each main condition, every position receives 27 targets on
distractor-present trials, 27 targets on distractor-absent trials, and 27
distractors. The target and distractor occupy distinct positions. At ring
separations of one through four steps, both conditions have 62, 61, 62, and
31 same-trial pairs, respectively. Each of the first three distances has two
possible directions, while the opposite position has one.

The preceding distractor and current target can also occupy the same
position on successive trials. For ring separations zero through four, the
spatial sampler rounds counts in the ratio 1:2:2:2:1. SD and DD get the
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

SAVED DATA

Sessions write the completed-trial CSV, PSYDAT, LOG, trial-plan JSON and
active-trial frame intervals under data_behavioral/. Trial rows and the
trial plan identify acquisition_mode=behavioral.

trial_number and session_trial_number span 1–890. For main analysis, use
nonempty trial_number and is_practice=False. Prior-trial predictors reset at
block and practice boundaries. Timeouts retain the stimulus history and the
last displayed angle. response_valid=False identifies unconfirmed responses.
Angles are axial, with 0° vertical, 90° horizontal and clockwise positive.
The trial CSV saves the signed initial response offset and shortest separation
from the target.
Spatial separation fields give ring steps and center-to-center degrees for
the current pair and for the previous distractor to the current target.
The CSV also records lag1_presence_transition and
same_trial_distractor_difference (current distractor minus current target,
wrapped to the axial range). The same-trial field is blank on absent trials.

OFFLINE CHECKS

The sequence audit checks absolute-angle counts, within-block orientation
histories, distractor presence transitions and spatial balance. To
reproduce the included audit without a PsychoPy window, run:

    python3 check_sequence.py --participant 001 --seed 123

Run the headless timing, input and launcher tests with:

    python3 -B -m unittest -v test_dimension_weighting_behavioral

The software checks simulate runs. Verify physical display timing on the
computer used for data collection.
