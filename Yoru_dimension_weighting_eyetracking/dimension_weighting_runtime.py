"""Shared desktop PsychoPy implementation for dimension_weighting.psyexp.

Pure scheduling/angle helpers can be imported without installing PsychoPy.
Angles are axial: 0 = vertical, 90 = horizontal, clockwise positive.
"""
import atexit
import json
import math
import random
import re
import secrets
from pathlib import Path

if __package__:
    from .dimension_weighting_display import configure_display
    from .dimension_weighting_eyelink import (
        EyeLinkSession, FIXATION_HOLD_SECONDS, FIXATION_RADIUS_DEG,
        FIXATION_TIMEOUT_SECONDS, MAX_FIXATION_SAMPLE_GAP_SECONDS,
    )
    from .sequence_sampling import generate_contexts, HISTORY_BIN_EDGES
    from .spatial_sampling import balance_context_positions, ring_steps
else:
    from dimension_weighting_display import configure_display
    from dimension_weighting_eyelink import (
        EyeLinkSession, FIXATION_HOLD_SECONDS, FIXATION_RADIUS_DEG,
        FIXATION_TIMEOUT_SECONDS, MAX_FIXATION_SAMPLE_GAP_SECONDS,
    )
    from sequence_sampling import generate_contexts, HISTORY_BIN_EDGES
    from spatial_sampling import balance_context_positions, ring_steps

TRIALS_PER_BLOCK = 108
BLOCKS_PER_CONTEXT = 4
PRESENT_PER_BLOCK = 54
TOTAL_BLOCKS = 2 * BLOCKS_PER_CONTEXT
TOTAL_TRIALS = TOTAL_BLOCKS * TRIALS_PER_BLOCK
PRACTICE_TRIALS_PER_BLOCK = (16, 10)
PRACTICE_BLOCKS = len(PRACTICE_TRIALS_PER_BLOCK)
TOTAL_PRACTICE_TRIALS = sum(PRACTICE_TRIALS_PER_BLOCK)
TOTAL_SESSION_TRIALS = TOTAL_TRIALS + TOTAL_PRACTICE_TRIALS
CONTEXT_ORDER_MODE = 'alternating'
ORIENTATION_STEP_DEG = 5
ORIENTATIONS = tuple(range(0, 180, ORIENTATION_STEP_DEG))
SIGNED_DIFFERENCES = tuple(range(-90, 90, ORIENTATION_STEP_DEG))
# Keep outlines upright so each trial has the same 2-degree vertical height.
ROTATE_ITEM_OUTLINES = False
OUTLINE_ROTATION_STEP_DEG = 5
OUTLINE_ROTATIONS = tuple(range(0, 360, OUTLINE_ROTATION_STEP_DEG))
N_ITEMS = 8
EXPERIMENT_REVISION = '2026-12-04-default-1920x1200-eyelink'
# The PDF specifies qualitative limits; these are explicit implementation defaults.
MAX_SEQUENCE_ATTEMPTS = 10000  # Per context; never silently relax acceptance.
SEQUENCE_CRITERIA = {
    'max_history_bin_relative_deviation': 0.20,
    'max_absolute_change_relative_deviation': 0.20,
    'max_context_difference_relative': 0.20,
    'max_transition_relative_deviation': 0.20,
    'max_abs_pearson_r': 0.10,
    'max_abs_circular_feature_r': 0.15,
    'max_cramers_v': 0.20,
    # The transition subsets contain about half as many trials.
    'max_pa_bin_relative_deviation': 0.35,
    'max_pa_context_difference_relative': 0.40,
    'max_stratum_abs_pearson_r': 0.20,
    'max_stratum_abs_circular_feature_r': 0.25,
    'max_stratum_cramers_v': 0.30,
    'max_same_trial_bin_relative_deviation': 0.25,
    'max_same_trial_context_difference_relative': 0.30,
}
FIXATION_MIN_SECONDS = 0.5
FIXATION_MAX_SECONDS = 0.8
SEARCH_SECONDS = 0.8
BLANK_SECONDS = 0.2
RESPONSE_LIMIT_SECONDS = 4.0
RESPONSE_START_MIN_SEPARATION_DEG = 20.0
FEEDBACK_SECONDS = 0.5
PRACTICE_ERROR_LIMIT_DEG = 50.0
RESPONSE_KEY_TAP_DEG = 1.0
RESPONSE_KEY_HOLD_DELAY_SECONDS = 0.18
RESPONSE_KEY_SPEED_DEG_PER_SECOND = 110.0
RADIUS_DEG = 5.0
OUTLINE_HEIGHT_DEG = 2.0
STROKE_WIDTH_PX = 8.0
MAX_STROKE_WIDTH_DEG = 0.14
BAR_LENGTH_DEG = 0.9
RESPONSE_BAR_LENGTH_DEG = 1.35
DIAMOND_VERTICES_DEG = ((0.0, math.sqrt(2.0)), (math.sqrt(2.0), 0.0),
                        (0.0, -math.sqrt(2.0)), (-math.sqrt(2.0), 0.0))
# Place the triangle's incenter at the shared item/bar center before scaling.
TRIANGLE_INRADIUS_DEG = 2.0 / (1.0 + math.sqrt(5.0))
TRIANGLE_VERTICES_DEG = ((0.0, 2.0 - TRIANGLE_INRADIUS_DEG),
                         (-1.0, -TRIANGLE_INRADIUS_DEG),
                         (1.0, -TRIANGLE_INRADIUS_DEG))
BACKGROUND_RGB = (0.0, 0.0, 0.0)
GREEN_RGB = (-0.2, 0.7, -0.2)
RED_RGB = (1.0, -1.0, -1.0)
BAR_RGB = (1.0, 1.0, 1.0)
BLOCK_PROGRESS_TEXT = 'Block {completed} of {total} complete.'
BREAK_TEXT = '\n\nTake a break. Press Space to continue.'
INSTRUCTIONS = (
    'Find your target and remember the angle of the bar inside it. '
    'Use the Left and Right arrow keys to turn the response bar. '
    'Tap for a small adjustment or hold to turn continuously. '
    'Press Space to confirm. Respond as quickly and accurately as you can.'
)
PRACTICE_CONTEXT_CUES = {
    'SD': 'Shape practice. On some trials, you will also see the other green shape.',
    'DD': 'Color practice. On some trials, you will also see a red circle.',
}
START_CUE = '\n\nPress the space bar to begin.'


def wrap180(angle):
    """Map an axial difference to [-90, 90)."""
    return (angle + 90.0) % 180.0 - 90.0


def initial_response_fields(rng, target_angle):
    # Axial angles repeat after 180 degrees. A uniform draw on this arc
    # gives equal probability to either shortest direction of adjustment.
    minimum = RESPONSE_START_MIN_SEPARATION_DEG
    start_angle = (target_angle + rng.uniform(minimum, 180.0 - minimum)) % 180.0
    signed_offset = wrap180(start_angle - target_angle)
    return {
        'initial_response_angle': start_angle,
        'initial_response_target_offset_deg': signed_offset,
        'initial_response_target_separation_deg': abs(signed_offset),
    }


def fixation_frame_count(requested_seconds, frame_period):
    """Round to the nearest refresh while staying within the fixation range."""
    minimum = math.ceil(FIXATION_MIN_SECONDS / frame_period - 1e-9)
    maximum = math.floor(FIXATION_MAX_SECONDS / frame_period + 1e-9)
    if minimum < 1 or maximum < minimum:
        raise ValueError('Display refresh period cannot represent a 500–800 ms fixation.')
    return max(minimum, min(maximum, int(round(requested_seconds / frame_period))))


def trial_data_cell(value):
    """Use PsychoPy's conventional list notation in its wide-text CSV.

    Its writer wraps comma-containing values but does not escape internal JSON
    quotes. Python list notation uses single-quoted carrier names and keeps
    exported columns aligned; the separate trial plan remains proper JSON.
    """
    return repr(value) if isinstance(value, (list, tuple, dict)) else value


def participant_number(value):
    value = str(value).strip()
    if not re.fullmatch(r'[0-9]+', value):
        raise ValueError('Participant must be a nonnegative integer for counterbalancing.')
    return int(value)


def participant_assignment(participant):
    """Assign one target and one context order in each consecutive set of four IDs."""
    number = participant_number(participant)
    contexts = ('SD', 'DD') if number % 2 else ('DD', 'SD')
    target_shape = 'diamond' if number % 4 in (1, 2) else 'triangle'
    return contexts, target_shape


def item_appearance(context, target_shape, target_index, distractor_index):
    shapes = ['circle'] * N_ITEMS
    colors = [list(GREEN_RGB) for _ in range(N_ITEMS)]
    shapes[target_index] = target_shape
    distractor_shape = None
    if distractor_index is not None:
        if context == 'SD':
            distractor_shape = 'triangle' if target_shape == 'diamond' else 'diamond'
            shapes[distractor_index] = distractor_shape
        else:
            distractor_shape = 'circle'
            colors[distractor_index] = list(RED_RGB)
    return {
        'target_shape': target_shape, 'distractor_shape': distractor_shape,
        'item_shapes': shapes, 'item_outline_rgb': colors,
    }


def spatial_distance(target_index, distractor_index):
    if distractor_index is None:
        return None, None
    steps = ring_steps(target_index, distractor_index, N_ITEMS)
    return steps, 2 * RADIUS_DEG * math.sin(math.pi * steps / N_ITEMS)


def presence_transition(previous_present, current_present):
    if previous_present is None:
        return None
    return ('P' if previous_present else 'A') + ('P' if current_present else 'A')


def build_schedule(participant, seed, order_mode=CONTEXT_ORDER_MODE,
                   return_validation=False, max_attempts=None):
    """Preplan independent pool shuffles, accepting only screened sequences.

    Target angles are balanced within each context and presence stratum.
    The sampler screens broad same-trial and history-angle differences and
    selects a compatible SD/DD pair from two independently seeded streams.
    """
    contexts, target_shape = participant_assignment(participant)
    if order_mode == 'alternating':
        order = contexts * BLOCKS_PER_CONTEXT
    elif order_mode == 'grouped':
        order = tuple(c for c in contexts for _ in range(BLOCKS_PER_CONTEXT))
    else:
        raise ValueError("order_mode must be 'grouped' or 'alternating'.")
    blocks, validation = generate_contexts(
        str(participant), seed, ORIENTATIONS, BLOCKS_PER_CONTEXT,
        TRIALS_PER_BLOCK, PRESENT_PER_BLOCK, SEQUENCE_CRITERIA,
        MAX_SEQUENCE_ATTEMPTS if max_attempts is None else max_attempts,
    )
    placements, validation['spatial'] = balance_context_positions(blocks, N_ITEMS, participant, seed)
    fixation_rng = random.Random(f'{participant}:{seed}:fixation-jitter-v2')
    outline_rng = random.Random(f'{participant}:{seed}:outline-rotations-v1')
    used_blocks = {c: 0 for c in contexts}
    trials = []
    for block_index, context in enumerate(order):
        context_block = used_blocks[context]
        block = blocks[context][context_block]
        locations = placements[context][context_block]
        used_blocks[context] += 1
        rng = random.Random(block['block_seed'])
        for trial_index, present in enumerate(block['flags']):
            target_index, distractor_index = locations[trial_index]
            orientations = [rng.choice(ORIENTATIONS) for _ in range(N_ITEMS)]
            orientations[target_index] = block['targets'][trial_index]
            if present:
                orientations[distractor_index] = block['distractors'][trial_index]
            positions = [
                [RADIUS_DEG * math.cos(2 * math.pi * i / N_ITEMS),
                 RADIUS_DEG * math.sin(2 * math.pi * i / N_ITEMS)]
                for i in range(N_ITEMS)
            ]
            valid = trial_index > 0
            previous_present = block['flags'][trial_index - 1] if valid else None
            previous_distractor_index = locations[trial_index - 1][1] if valid else None
            distance_steps, distance_deg = spatial_distance(target_index, distractor_index)
            lag_steps, lag_deg = spatial_distance(target_index, previous_distractor_index)
            previous_distractor = block['distractors'][trial_index - 1] if valid else None
            delta_d = wrap180(previous_distractor - block['targets'][trial_index]) if previous_distractor is not None else None
            delta_t = wrap180(block['targets'][trial_index - 1] - block['targets'][trial_index]) if valid else None
            trials.append({
                'trial_number': len(trials) + 1,
                'experiment_revision': EXPERIMENT_REVISION,
                'block': block_index + 1,
                'context_block': context_block + 1,
                'trial_in_block': trial_index + 1,
                'block_context': context,
                'distractor_present': present,
                'condition': context if present else 'absent',
                'seed': seed,
                'block_seed': block['block_seed'],
                'sequence_candidate_seed': validation['contexts'][context]['candidate_seed'],
                'sequence_candidate_draw': validation['contexts'][context]['candidate_draw'],
                'sequence_candidate_attempts': validation['candidate_attempts'][context],
                'sequence_sampling_mode': 'presence_stratified_pools_paired_search',
                'block_order': '-'.join(order),
                'context_order_mode': order_mode,
                'target_index': target_index,
                'distractor_index': distractor_index,
                'target_distractor_distance_steps': distance_steps,
                'target_distractor_distance_deg': distance_deg,
                'planned_lag1_distractor_target_distance_steps': lag_steps,
                'planned_lag1_distractor_target_distance_deg': lag_deg,
                'target_orientation': orientations[target_index],
                'distractor_orientation': orientations[distractor_index] if present else None,
                'same_trial_distractor_difference': (
                    wrap180(orientations[distractor_index] - orientations[target_index]) if present else None
                ),
                'planned_lag1_valid': valid,
                'planned_lag1_presence_transition': presence_transition(previous_present, present),
                'planned_lag1_distractor_difference': delta_d,
                'planned_lag1_target_difference': delta_t,
                'planned_lag1_distractor_bin': int((delta_d + 90) // 30) if delta_d is not None else None,
                'planned_lag1_target_bin': int((delta_t + 90) // 30) if delta_t is not None else None,
                **initial_response_fields(rng, orientations[target_index]),
                'fixation_requested_seconds': fixation_rng.uniform(FIXATION_MIN_SECONDS, FIXATION_MAX_SECONDS),
                'array_radius_deg': RADIUS_DEG,
                'item_positions_deg': positions,
                'item_orientations': orientations,
                **item_appearance(context, target_shape, target_index, distractor_index),
                'item_outline_orientations': [outline_rng.choice(OUTLINE_ROTATIONS) for _ in range(N_ITEMS)] if ROTATE_ITEM_OUTLINES else [0.0] * N_ITEMS,
                'outline_rotation_mode': 'random_static' if ROTATE_ITEM_OUTLINES else 'fixed',
            })
    return (trials, validation) if return_validation else trials


def build_session_schedule(participant, seed, return_validation=False):
    """Run both practice blocks before the alternating main blocks."""
    main, validation = build_schedule(participant, seed, return_validation=True)
    contexts, target_shape = participant_assignment(participant)
    master = random.Random(f'{participant}:{seed}:practice-v1')
    outline_rng = random.Random(f'{participant}:{seed}:practice-outlines-v1')
    scheduled = []
    practice_number = 0
    for block_number, (context, trial_count) in enumerate(zip(contexts, PRACTICE_TRIALS_PER_BLOCK), 1):
        block_seed = master.getrandbits(64)
        rng = random.Random(block_seed)
        template = next(trial for trial in main if trial['block_context'] == context)
        present_count = (trial_count + 1) // 2
        # Start with a visible example of this block's distractor type.
        flags = [True] * (present_count - 1) + [False] * (trial_count - present_count)
        rng.shuffle(flags)
        flags.insert(0, True)
        previous = None
        for i, present in enumerate(flags):
            practice_number += 1
            locations = list(range(N_ITEMS))
            rng.shuffle(locations)
            target_index, distractor_index = locations[0], locations[1] if present else None
            previous_distractor_index = previous['distractor_index'] if previous else None
            distance_steps, distance_deg = spatial_distance(target_index, distractor_index)
            lag_steps, lag_deg = spatial_distance(target_index, previous_distractor_index)
            angles = [rng.choice(ORIENTATIONS) for _ in range(N_ITEMS)]
            trial = dict(template)
            trial.update({
                'block': block_number, 'context_block': 1, 'trial_in_block': i + 1,
                'block_order': '-'.join(contexts), 'distractor_present': present,
                'condition': context if present else 'absent',
                'block_seed': block_seed, 'sequence_candidate_seed': None, 'sequence_candidate_draw': None,
                'sequence_candidate_attempts': 0, 'sequence_sampling_mode': 'practice_uniform',
                'target_index': target_index, 'distractor_index': distractor_index,
                'target_distractor_distance_steps': distance_steps,
                'target_distractor_distance_deg': distance_deg,
                'planned_lag1_distractor_target_distance_steps': lag_steps,
                'planned_lag1_distractor_target_distance_deg': lag_deg,
                'target_orientation': angles[target_index],
                'distractor_orientation': angles[distractor_index] if present else None,
                'same_trial_distractor_difference': (
                    wrap180(angles[distractor_index] - angles[target_index]) if present else None
                ),
                **initial_response_fields(rng, angles[target_index]),
                'fixation_requested_seconds': rng.uniform(FIXATION_MIN_SECONDS, FIXATION_MAX_SECONDS),
                'item_positions_deg': [list(p) for p in template['item_positions_deg']],
                'item_orientations': angles,
                **item_appearance(context, target_shape, target_index, distractor_index),
                'item_outline_orientations': [outline_rng.choice(OUTLINE_ROTATIONS) for _ in range(N_ITEMS)] if ROTATE_ITEM_OUTLINES else [0.0] * N_ITEMS,
                'is_practice': True, 'session_phase': 'practice',
                'practice_trial_number': practice_number, 'experimental_trial_number': None,
            })
            dt = wrap180(previous['target_orientation'] - trial['target_orientation']) if previous else None
            dd = wrap180(previous['distractor_orientation'] - trial['target_orientation']) if previous and previous['distractor_present'] else None
            trial.update({
                'planned_lag1_valid': previous is not None,
                'planned_lag1_presence_transition': presence_transition(
                    previous['distractor_present'] if previous else None, present,
                ),
                'planned_lag1_target_difference': dt, 'planned_lag1_distractor_difference': dd,
                'planned_lag1_target_bin': int((dt + 90) // 30) if dt is not None else None,
                'planned_lag1_distractor_bin': int((dd + 90) // 30) if dd is not None else None,
            })
            scheduled.append(trial)
            previous = trial
    for original in main:
        trial = dict(original)
        trial.update(is_practice=False, session_phase='main', practice_trial_number=None,
                     experimental_trial_number=original['trial_number'])
        scheduled.append(trial)
    for i, trial in enumerate(scheduled, 1):
        trial['trial_number'] = trial['session_trial_number'] = i
    return (scheduled, validation) if return_validation else scheduled


def prepare_texture_geometry(win, data_path):
    """Calibrate visible PNG dimensions to the current monitor's degrees/pixels."""
    from psychopy.tools.monitorunittools import deg2pix, pix2deg
    if __package__:
        from .assets.stimulus_textures import BAR_VISIBLE_FRACTIONS, CIRCLE_VISIBLE_DIAMETER_FRACTION, create_circle_texture, create_polygon_texture
    else:
        from assets.stimulus_textures import BAR_VISIBLE_FRACTIONS, CIRCLE_VISIBLE_DIAMETER_FRACTION, create_circle_texture, create_polygon_texture
    assets = Path(__file__).resolve().parent / 'assets'
    diameter_px = float(deg2pix(OUTLINE_HEIGHT_DEG, win.monitor))
    # Cap stroke thickness to preserve clearance inside the triangle.
    stroke_deg = min(float(pix2deg(STROKE_WIDTH_PX, win.monitor)), MAX_STROKE_WIDTH_DEG)
    stroke_px = float(deg2pix(stroke_deg, win.monitor))
    if diameter_px <= 2 * stroke_px:
        raise ValueError('Monitor calibration makes the circle too small for its stroke.')
    path = Path(str(data_path) + '_stimuli') / 'circle_white.png'
    circle_path = create_circle_texture(path, stroke_px / diameter_px)
    diamond = create_polygon_texture(
        path.parent / 'diamond_white.png', DIAMOND_VERTICES_DEG, stroke_deg,
        outer_height_deg=OUTLINE_HEIGHT_DEG)
    triangle = create_polygon_texture(
        path.parent / 'triangle_white.png', TRIANGLE_VERTICES_DEG, stroke_deg,
        outer_height_deg=OUTLINE_HEIGHT_DEG)
    return {
        'bar_path': str(assets / 'bar_white.png'), 'circle_path': circle_path,
        'response_rotation_path': str(assets / 'response_rotation.png'),
        'diamond_path': diamond['path'], 'triangle_path': triangle['path'],
        'diamond_size_deg': diamond['size_deg'], 'triangle_size_deg': triangle['size_deg'],
        'diamond_vertices_deg': diamond['vertices_deg'],
        'triangle_vertices_deg': triangle['vertices_deg'],
        'triangle_inradius_deg': triangle['centerline_inradius_deg'],
        'item_bar_size_deg': (stroke_deg / BAR_VISIBLE_FRACTIONS[0], BAR_LENGTH_DEG / BAR_VISIBLE_FRACTIONS[1]),
        'response_bar_size_deg': (stroke_deg / BAR_VISIBLE_FRACTIONS[0], RESPONSE_BAR_LENGTH_DEG / BAR_VISIBLE_FRACTIONS[1]),
        'circle_size_deg': (OUTLINE_HEIGHT_DEG / CIRCLE_VISIBLE_DIAMETER_FRACTION,) * 2,
        'visible_bar_stroke_px': stroke_px,
        'visible_circle_diameter_px': diameter_px,
        'visible_circle_stroke_px': stroke_px,
        'visible_diamond_stroke_px': stroke_px,
        'visible_triangle_stroke_px': stroke_px,
        'visible_stroke_deg': stroke_deg,
        'outline_stroke_reference': 'existing_circle_png',
    }


class ArrayScene:
    """Rotate each outline about its item center; bar angles stay absolute."""
    def __init__(self, win, visual, textures):
        self.circles = [visual.ImageStim(
            win, image=textures['circle_path'], size=textures['circle_size_deg'],
            ori=0, color=GREEN_RGB, colorSpace='rgb',
            interpolate=True, units='deg', autoLog=False,
        ) for _ in range(N_ITEMS)]
        self.diamond = visual.ImageStim(
            win, image=textures['diamond_path'], size=textures['diamond_size_deg'],
            ori=0, color=GREEN_RGB, colorSpace='rgb', interpolate=True,
            units='deg', autoLog=False,
        )
        self.triangle = visual.ImageStim(
            win, image=textures['triangle_path'], size=textures['triangle_size_deg'],
            ori=0, color=GREEN_RGB, colorSpace='rgb', interpolate=True,
            units='deg', autoLog=False,
        )
        self.bars = [visual.ImageStim(
            win, image=textures['bar_path'], size=textures['item_bar_size_deg'],
            ori=0, color=BAR_RGB, colorSpace='rgb', interpolate=True,
            units='deg', autoLog=False,
        ) for _ in range(N_ITEMS)]
        self.outlines = []
        self.prepared_index = None

    def prepare(self, trial, index):
        self.outlines = []
        for i in range(N_ITEMS):
            shape = trial['item_shapes'][i]
            outline = (self.diamond if shape == 'diamond' else
                       self.triangle if shape == 'triangle' else self.circles[i])
            outline.setPos(trial['item_positions_deg'][i], log=False)
            outline.setOri(trial['item_outline_orientations'][i], log=False)
            outline.setColor(trial['item_outline_rgb'][i], colorSpace='rgb', log=False)
            self.outlines.append(outline)
            self.bars[i].setPos(trial['item_positions_deg'][i], log=False)
            self.bars[i].setOri(trial['item_orientations'][i], log=False)
        self.prepared_index = index

    def draw(self):
        for outline in self.outlines:
            outline.draw()
        for bar in self.bars:
            bar.draw()


class ExperimentController:
    """Frame-driven controller, called by Builder routines (one row per trial)."""
    def __init__(self, win, exp_info, experiment, output_dir, keyboard_device=None):
        from psychopy import core, logging, visual
        from psychopy.hardware import keyboard
        from pyglet.window import key

        self.core, self.logging = core, logging
        self.win, self.experiment = win, experiment
        self.keyboard = keyboard_device if keyboard_device is not None else keyboard.Keyboard()
        self.index = -1
        exp_info['participant'] = str(exp_info['participant']).strip()
        participant_number(exp_info['participant'])
        tracking_mode = exp_info.get('eye_tracker', 'dummy')
        if tracking_mode not in ('dummy', 'eyelink'):
            raise ValueError('Eye tracker must be dummy or eyelink.')
        acquisition_mode = 'eyelink' if tracking_mode == 'eyelink' else 'behavioral'
        exp_info['acquisition_mode'] = acquisition_mode
        entered_seed = str(exp_info.get('seed', '')).strip()
        self.seed = int(entered_seed) if entered_seed else secrets.randbits(63)
        exp_info['seed'] = str(self.seed)
        self.schedule, self.sequence_validation = build_session_schedule(
            exp_info['participant'], self.seed, return_validation=True
        )
        exp_info['block_order'] = next(t['block_order'] for t in self.schedule if not t['is_practice'])
        exp_info['target_shape'] = self.schedule[0]['target_shape']
        target_heading = f"Your target is the {exp_info['target_shape'].upper()}."
        self.main_instructions = target_heading + '\n\n' + INSTRUCTIONS
        self.practice_instructions = {
            context: target_heading + '\n\n' + cue + '\n\n' + INSTRUCTIONS
            for context, cue in PRACTICE_CONTEXT_CUES.items()
        }
        exp_info['experiment_revision'] = EXPERIMENT_REVISION
        self.display = configure_display(win, exp_info)
        self.period = float(win.monitorFramePeriod)
        self.phase_frames = {
            'search': max(1, int(round(SEARCH_SECONDS / self.period))),
            'blank': max(1, int(round(BLANK_SECONDS / self.period))),
        }
        for trial in self.schedule:
            trial['fixation_frames'] = fixation_frame_count(trial['fixation_requested_seconds'], self.period)
            trial['fixation_scheduled_seconds'] = trial['fixation_frames'] * self.period
            trial['acquisition_mode'] = acquisition_mode
            trial['fixation_gate_required'] = tracking_mode == 'eyelink' and not trial['is_practice']
        self.feedback_frames = max(1, int(round(FEEDBACK_SECONDS / self.period)))
        self.plan_path = Path(str(experiment.dataFileName) + '_trial_plan.json')
        self.plan_path.parent.mkdir(parents=True, exist_ok=True)
        self.tracker = EyeLinkSession(win, exp_info, experiment.dataFileName) if tracking_mode == 'eyelink' else None
        self.textures = prepare_texture_geometry(win, experiment.dataFileName)
        self.scenes = [ArrayScene(win, visual, self.textures), ArrayScene(win, visual, self.textures)]
        self.scenes[0].prepare(self.schedule[0], 0)
        self.fixation = visual.ShapeStim(
            win, vertices='cross', size=(.5, .5),
            lineWidth=1, lineColor='white', fillColor='white',
            units='deg', autoLog=False,
        )
        self.response_bar = visual.ImageStim(
            win, image=self.textures['bar_path'], size=self.textures['response_bar_size_deg'],
            ori=0, color=BAR_RGB, colorSpace='rgb', interpolate=True,
            pos=(0, 0), units='deg', autoLog=False,
        )
        target_shape = exp_info['target_shape']
        # Scale the padded texture so the visible outline is 9% of the screen height.
        cue_size = tuple(0.09 * side / OUTLINE_HEIGHT_DEG
                         for side in self.textures[f'{target_shape}_size_deg'])
        self.opening_target = visual.ImageStim(
            win, image=self.textures[f'{target_shape}_path'], size=cue_size,
            pos=(-0.15, 0.23), units='height', color=GREEN_RGB, colorSpace='rgb',
            interpolate=True, autoLog=False,
        )
        self.opening_response = visual.ImageStim(
            win, image=self.textures['response_rotation_path'], size=(0.16, 0.16),
            pos=(0.15, 0.23), units='height', color=BAR_RGB, colorSpace='rgb',
            interpolate=True, autoLog=False,
        )
        self.message = visual.TextStim(
            win, text='', color='white', units='height', height=.032,
            wrapWidth=1.35, autoLog=False,
        )
        self.previous = None
        self.stage = None
        self.times = {}
        self.closed = False
        self.completed_trials = 0
        self.trial_active = False
        metadata = {
            'experiment': 'dimension_weighting',
            'experiment_revision': EXPERIMENT_REVISION,
            'participant': str(exp_info['participant']), 'seed': self.seed,
            'target_shape': exp_info['target_shape'],
            'angle_convention': '0 vertical; 90 horizontal; clockwise positive; axial [0,180)',
            'signed_error_convention': 'wrap180(report - target) in [-90,90)',
            'total_trials': TOTAL_TRIALS, 'trials_per_block': TRIALS_PER_BLOCK,
            'total_session_trials': TOTAL_SESSION_TRIALS,
            'practice_trials_per_block': PRACTICE_TRIALS_PER_BLOCK,
            'practice_blocks': PRACTICE_BLOCKS,
            'blocks_per_context': BLOCKS_PER_CONTEXT,
            'context_order_mode': self.schedule[0]['context_order_mode'],
            'stimulus_orientation_grid_deg': list(ORIENTATIONS),
            'orientation_sampling': 'six copies of each target angle per presence stratum and of each salient distractor angle per context; independently shuffled pools with paired SD/DD screening',
            'sequence_validation': self.sequence_validation,
            'history_bin_edges_deg': list(HISTORY_BIN_EDGES),
            'max_sequence_attempts_per_context': MAX_SEQUENCE_ATTEMPTS,
            'present_per_block': PRESENT_PER_BLOCK,
            'background_rgb': BACKGROUND_RGB, 'bar_rgb': BAR_RGB,
            'regular_outline_rgb': GREEN_RGB, 'dd_outline_rgb': RED_RGB,
            'array_radius_deg': RADIUS_DEG, 'array_diameter_deg': 2 * RADIUS_DEG,
            'adjacent_center_distance_deg': 2 * RADIUS_DEG * math.sin(math.pi / N_ITEMS),
            'outline_size_deg': OUTLINE_HEIGHT_DEG, 'outline_width_px': self.textures['visible_bar_stroke_px'],
            'bar_stroke_width_px': self.textures['visible_bar_stroke_px'], 'bar_length_deg': BAR_LENGTH_DEG,
            'response_bar_length_deg': RESPONSE_BAR_LENGTH_DEG,
            'outline_height_deg': OUTLINE_HEIGHT_DEG,
            'stimulus_textures': self.textures,
            'diamond_vertices_deg': self.textures['diamond_vertices_deg'],
            'outline_rotation_policy': ('independent random static outline rotations about each item center; inner-bar orientations are independent absolute screen angles' if ROTATE_ITEM_OUTLINES else 'fixed outer outlines; independent absolute inner-bar screen angles'),
            'rotate_item_outlines': ROTATE_ITEM_OUTLINES,
            'outline_rotation_grid_deg': list(OUTLINE_ROTATIONS),
            'triangle_vertices_deg': self.textures['triangle_vertices_deg'],
            'triangle_inradius_deg': self.textures['triangle_inradius_deg'],
            'nominal_seconds': {'fixation_range': [FIXATION_MIN_SECONDS, FIXATION_MAX_SECONDS], 'search': SEARCH_SECONDS, 'blank': BLANK_SECONDS, 'response_limit': RESPONSE_LIMIT_SECONDS, 'feedback': FEEDBACK_SECONDS},
            'fixation_sampling': 'independent uniform seconds, rounded to the nearest refresh within the range',
            'response_rotation_keys': {'left': 'counterclockwise', 'right': 'clockwise'},
            'response_key_tap_deg': RESPONSE_KEY_TAP_DEG,
            'response_key_hold_delay_seconds': RESPONSE_KEY_HOLD_DELAY_SECONDS,
            'response_key_speed_deg_per_second': RESPONSE_KEY_SPEED_DEG_PER_SECOND,
            'initial_response_min_separation_deg': RESPONSE_START_MIN_SEPARATION_DEG,
            'response_confirmation_policy': 'fresh Space press timed at Pyglet dispatch; confirms the most recently flipped response angle',
            'frame_period_seconds': self.period, 'fixed_phase_frames': dict(self.phase_frames),
            'display': self.display,
            'acquisition_mode': acquisition_mode,
            'eyetracking': self.tracker is not None,
            'eye_tracker': self.tracker.metadata() if self.tracker else {'mode': tracking_mode},
            'feedback': 'red too slow for all timeouts; red wrong for practice axial errors greater than 50 degrees',
            'practice_trials': TOTAL_PRACTICE_TRIALS,
            'practice_error_limit_deg': PRACTICE_ERROR_LIMIT_DEG,
            'main_instructions': self.main_instructions, 'practice_instructions': self.practice_instructions,
            'trials': self.schedule,
        }
        self.plan_path.write_text(json.dumps(metadata, indent=2), encoding='utf-8')
        self.rotation_keys = {key.LEFT: -1, key.RIGHT: 1}
        self.confirm_key = key.SPACE
        self.response_keys_down = set()
        self.rotation_key_starts = {}
        self.win.mouseVisible = False
        self.win.winHandle.push_handlers(
            on_key_press=self._on_key_press, on_key_release=self._on_key_release,
            on_deactivate=self._release_response_keys,
        )
        atexit.register(self.close)

    def _message_start(self, text):
        self.message.text = text
        self.message.color = 'white'
        self.win.mouseVisible = False
        self.message_first_frame = True

    def _message_frame(self):
        return self._message_key(['space']) is None

    def _message_key(self, key_list):
        if self.message_first_frame:
            # Clear on the first visible refresh, so earlier presses cannot skip it.
            self.win.callOnFlip(self.keyboard.clearEvents)
            self.message_first_frame = False
        else:
            pressed = self.keyboard.getKeys(keyList=key_list, waitRelease=False)
            if pressed:
                return getattr(pressed[0], 'name', pressed[0])
        self.message.draw()
        return None

    def start_instructions(self):
        context = self.schedule[0]['block_context']
        self._message_start(self.practice_instructions[context] + START_CUE)

    def _calibrate(self):
        try:
            self.tracker.calibrate()
        finally:
            self.keyboard.clearEvents()

    def _try_calibration(self):
        try:
            self._calibrate()
        except Exception as error:
            self.logging.warning(f'EyeLink calibration did not complete: {error}')
            self._message_start('Calibration could not finish.\n\nR: retry calibration   Escape: stop')
            return False
        return True

    def _start_main_instructions(self):
        self.stage = 'main_instructions'
        self._message_start(self.main_instructions + START_CUE)

    def instructions_frame(self):
        if not self._message_frame():
            return False
        self.opening_target.draw()
        self.opening_response.draw()
        return True

    def start_end(self):
        if self.tracker:
            self.tracker.send('RUN_COMPLETE')
            self.tracker.stop_recording()
        progress = BLOCK_PROGRESS_TEXT.format(completed=TOTAL_BLOCKS, total=TOTAL_BLOCKS)
        self._message_start(progress + '\n\nThe experiment is complete. Thank you.\n\nPress Space to finish.')

    def end_frame(self):
        return self._message_frame()

    def begin_trial(self):
        self.win.mouseVisible = False
        self.index += 1
        self.trial = self.schedule[self.index]
        self.tracking_trial = self.trial['fixation_gate_required']
        if self.previous and (self.previous['block'] != self.trial['block']
                              or self.previous['session_phase'] != self.trial['session_phase']):
            self.previous = None
        self.phase_frames['fixation'] = self.trial['fixation_frames']
        self.scene = self.scenes[self.index % 2]
        if self.scene.prepared_index != self.index:
            raise RuntimeError('Upcoming array was not prepared before the preceding response.')
        self.times = {}
        self.row = {}
        self.first_adjustment_rt = None
        self.confirmation_time = None
        self.confirmation_rt = None
        self.response_end_time = None
        self.response_valid = False
        self.response_timed_out = False
        self.feedback_text = None
        self.break_started = None
        self.break_ended = None
        self.prepared_next = False
        self.dropped_start = self.win.nDroppedFrames
        self.fixation_gate_retries = 0
        self.fixation_gate_recalibrations = 0
        self.fixation_gate_hold = None
        starts_block = self.trial['trial_in_block'] == 1
        if self.trial['experimental_trial_number'] == 1:
            if self.tracking_trial:
                self.tracker.connect()
                if not self._try_calibration():
                    self.stage = 'initial_calibration_recovery'
                    return
            self._start_main_instructions()
        elif self.index and starts_block:
            if self.trial['is_practice']:
                self.stage = 'practice_instructions'
                context = self.trial['block_context']
                self._message_start(self.practice_instructions[context] + START_CUE)
            else:
                self.stage = 'break'
                progress = BLOCK_PROGRESS_TEXT.format(
                    completed=self.trial['block'] - 1, total=TOTAL_BLOCKS
                )
                self._message_start(progress + BREAK_TEXT)
        else:
            self._start_phase('fixation')

    def _start_phase(self, phase):
        self.stage = phase
        self.phase_onset_pending = True
        if phase == 'fixation':
            self.win.recordFrameIntervals = True
        if phase == 'fixation_gate':
            self.fixation_stable_since = None
            self.fixation_last_sample = None
        if phase == 'response':
            self.response_angle = self.trial['initial_response_angle']
            self.response_bar.setOri(self.response_angle, log=False)
            self.rotation_key_starts.clear()
            self.rotation_updated_at = None
            self.pending_confirmation = None
            self.displayed_angle = None
            self.win.mouseVisible = False

    def _stamp_phase(self):
        phase = self.stage
        self.win.timeOnFlip(self.times, phase + '_onset')
        if self.tracking_trial:
            self.win.callOnFlip(self._mark_phase, phase)
        self.phase_onset_pending = False

    def _iohub_time(self, time_sec):
        # Flip and input timestamps use Builder's logging clock. ioHub eye
        # samples use the core clock, so translate the timestamp for HDF5.
        offset = (self.logging.defaultClock.getLastResetTime()
                  - self.core.monotonicClock.getLastResetTime())
        return time_sec + offset

    def _queue_marker(self, text, time_sec):
        self.tracker.queue(text, self._iohub_time(time_sec))

    def _mark_phase(self, phase):
        timestamp = self.times[phase + '_onset']
        number = self.trial['trial_number']
        if phase == 'fixation' and not self.trial_active:
            self.trial_active = True
            self._queue_marker(f'TRIALID {number}', timestamp)
            self._queue_marker(
                f'TRIAL {number} {self.trial["session_phase"]} BLOCK {self.trial["block"]} '
                f'{self.trial["block_context"]} PRESENT {int(self.trial["distractor_present"])}',
                timestamp,
            )
        self._queue_marker(f'{phase.upper()}_ONSET {number}', timestamp)

    def _advance_fixation_gate(self):
        start = self.times['fixation_gate_onset']
        gaze = self.tracker.fresh_gaze()
        now = self.logging.defaultClock.getTime()
        if now >= start + FIXATION_TIMEOUT_SECONDS:
            self._queue_marker(f'FIXATION_GATE_FAILED {self.trial["trial_number"]}', now)
            self.win.recordFrameIntervals = False
            self.stage = 'fixation_recovery'
            self._message_start('Tracking needs attention.\n\nR: recalibrate and retry   Escape: stop')
            return
        if (gaze is None or gaze[0] < self._iohub_time(start)
                or math.hypot(gaze[1], gaze[2]) > FIXATION_RADIUS_DEG):
            self.fixation_stable_since = self.fixation_last_sample = None
            return
        stamp = gaze[0]
        if (self.fixation_last_sample is None or stamp < self.fixation_last_sample
                or stamp - self.fixation_last_sample > MAX_FIXATION_SAMPLE_GAP_SECONDS):
            self.fixation_stable_since = stamp
        self.fixation_last_sample = stamp
        if stamp - self.fixation_stable_since >= FIXATION_HOLD_SECONDS - 1e-9:
            self.fixation_gate_hold = stamp - self.fixation_stable_since
            self.times['fixation_gate_passed'] = now
            self._queue_marker(f'FIXATION_GATE_PASSED {self.trial["trial_number"]}', now)
            self._start_phase('search')

    def _resume_fixation(self):
        if self._message_key(['r']) != 'r' or not self._try_calibration():
            return False
        self.fixation_gate_recalibrations += 1
        self.fixation_gate_retries += 1
        self._start_phase('fixation')
        return True

    def _on_key_press(self, symbol, modifiers):
        if symbol != self.confirm_key and symbol not in self.rotation_keys:
            return
        if symbol in self.response_keys_down:
            return
        self.response_keys_down.add(symbol)

        onset = self.times.get('response_onset')
        if self.stage != 'response' or onset is None or self.pending_confirmation is not None:
            return
        stamp = self.logging.defaultClock.getTime()
        if not onset <= stamp < onset + RESPONSE_LIMIT_SECONDS:
            return
        if symbol == self.confirm_key:
            self.pending_confirmation = stamp, self.displayed_angle
        else:
            self._advance_rotation(stamp)
            step = self.rotation_keys[symbol] * RESPONSE_KEY_TAP_DEG
            self.response_angle = (self.response_angle + step) % 180.0
            self.rotation_key_starts[symbol] = stamp
            if self.first_adjustment_rt is None:
                self.first_adjustment_rt = stamp - onset

    def _on_key_release(self, symbol, modifiers):
        self.response_keys_down.discard(symbol)
        if symbol in self.rotation_key_starts:
            if self.stage == 'response' and self.pending_confirmation is None:
                self._advance_rotation(self.logging.defaultClock.getTime())
            del self.rotation_key_starts[symbol]

    def _release_response_keys(self):
        self.response_keys_down.clear()
        self.rotation_key_starts.clear()

    def _advance_rotation(self, now):
        onset = self.times['response_onset']
        now = min(now, onset + RESPONSE_LIMIT_SECONDS)
        previous = onset if self.rotation_updated_at is None else self.rotation_updated_at
        # Integrate held time between input events and display updates. This
        # gives the same speed at different refresh rates and ignores OS repeat.
        change_seconds = sum(
            self.rotation_keys[symbol] * max(0.0, now - max(previous, started + RESPONSE_KEY_HOLD_DELAY_SECONDS))
            for symbol, started in self.rotation_key_starts.items()
        )
        self.response_angle = (self.response_angle + change_seconds * RESPONSE_KEY_SPEED_DEG_PER_SECOND) % 180.0
        self.rotation_updated_at = now

    def _draw_response(self):
        self.response_bar.draw()
        if self.response_angle != self.displayed_angle:
            self.win.callOnFlip(self._set_displayed_angle, self.response_angle)

    def _set_displayed_angle(self, angle):
        self.displayed_angle = angle

    def _prepare_next(self):
        if not self.prepared_next:
            upcoming = self.index + 1
            if upcoming < len(self.schedule):
                self.scenes[upcoming % 2].prepare(self.schedule[upcoming], upcoming)
            self.prepared_next = True

    def _feedback_frame(self):
        if self.phase_onset_pending:
            self._stamp_phase()
        elif self.win.getFutureFlipTime(clock=None) >= self.times['feedback_onset'] + self.feedback_frames * self.period - .001:
            return False
        self.message.draw()
        return True

    def _finish_response(self, timed_out, now):
        self.response_end_time = now
        self.response_timed_out = bool(timed_out)
        self.response_valid = not timed_out
        if timed_out:
            self.feedback_text = 'too slow'
        else:
            self.confirmation_time = now
            self.confirmation_rt = now - self.times['response_onset']
            error = wrap180(self.response_angle - self.trial['target_orientation'])
            if self.trial['is_practice'] and abs(error) > PRACTICE_ERROR_LIMIT_DEG + 1e-9:
                self.feedback_text = 'wrong'
        if self.tracking_trial:
            event = 'TIMEOUT' if timed_out else 'CONFIRMATION'
            self._queue_marker(f'{event} {self.trial["trial_number"]}', now)
        if self.feedback_text:
            self.message.text = self.feedback_text
            self.message.color = 'red'
            self._start_phase('feedback')
            return self._feedback_frame()
        return False

    def _response_frame(self, first_frame):
        if first_frame:
            self._draw_response()
            return True
        self.win.winHandle.dispatch_events()
        if self.pending_confirmation is not None:
            stamp, self.response_angle = self.pending_confirmation
            return self._finish_response(False, stamp)

        now = self.logging.defaultClock.getTime()
        if now >= self.times['response_onset'] + RESPONSE_LIMIT_SECONDS:
            return self._finish_response(True, now)
        self._advance_rotation(now)
        self.response_bar.setOri(self.response_angle, log=False)
        self._draw_response()
        return True

    def trial_frame(self):
        if self.tracker and self.tracker.recording:
            self.tracker.flush()
        if self.stage == 'initial_calibration_recovery':
            if self._message_key(['r']) != 'r' or not self._try_calibration():
                return True
            self._start_main_instructions()
        if self.stage == 'fixation_recovery' and not self._resume_fixation():
            return True
        if self.stage in ('break', 'practice_instructions', 'main_instructions'):
            if self._trial_message_frame():
                return True
            continued = self.logging.defaultClock.getTime()
            if self.stage == 'break':
                self.break_ended = continued
            if self.tracker and self.tracker.recording:
                self._queue_marker(f'{self.stage.upper()}_CONTINUE {self.trial["trial_number"]}', continued)
            self._start_phase('fixation')

        if self.stage == 'feedback':
            return self._feedback_frame()
        future_flip = self.win.getFutureFlipTime(clock=None)
        if self.stage in self.phase_frames and not self.phase_onset_pending:
            onset = self.times[self.stage + '_onset']
            duration = self.phase_frames[self.stage] * self.period
            if future_flip >= onset + duration - .001:
                if self.stage == 'fixation' and self.tracking_trial:
                    self._start_phase('fixation_gate')
                else:
                    self._start_phase({'fixation': 'search', 'search': 'blank', 'blank': 'response'}[self.stage])
        if self.stage == 'fixation_gate' and not self.phase_onset_pending:
            self._advance_fixation_gate()
            if self.stage == 'fixation_recovery':
                self._resume_fixation()
                return True

        first_frame = self.phase_onset_pending
        if first_frame:
            self._stamp_phase()
        elif self.stage == 'fixation':
            self._prepare_next()
        if self.stage in ('fixation', 'fixation_gate'):
            self.fixation.draw()
        elif self.stage == 'search':
            self.scene.draw()
        elif self.stage == 'response':
            return self._response_frame(first_frame)
        return True

    def _trial_message_frame(self):
        if self.break_started is None:
            key = 'break_onset' if self.stage == 'break' else 'instruction_onset'
            self.win.timeOnFlip(self.times, key)
            if self.tracker and self.tracker.recording:
                self.win.callOnFlip(self._mark_message, key)
            self.break_started = True
        return self._message_frame()

    def _mark_message(self, key):
        self._queue_marker(f'{self.stage.upper()}_ONSET {self.trial["trial_number"]}', self.times[key])

    def end_trial(self):
        # Builder's pilot settings can restore the cursor between routines.
        self.win.mouseVisible = False
        self.win.recordFrameIntervals = False
        trial = dict(self.trial)
        trial.update(self.times)
        reported_angle = self.response_angle if self.response_valid else None
        trial.update({
            'response_angle': reported_angle,
            'final_displayed_response_angle': self.displayed_angle,
            'signed_error': wrap180(reported_angle - self.trial['target_orientation']) if reported_angle is not None else None,
            'response_valid': self.response_valid,
            'response_timed_out': self.response_timed_out,
            'response_end_time': self.response_end_time,
            'response_limit_seconds': RESPONSE_LIMIT_SECONDS,
            'response_control_mode': 'arrow_keys',
            'response_pointer_visible': False,
            'feedback_text': self.feedback_text,
            'feedback_scheduled_seconds': self.feedback_frames * self.period if self.feedback_text else 0.0,
            'practice_error_limit_deg': PRACTICE_ERROR_LIMIT_DEG,
            'confirmation_time': self.confirmation_time,
            'confirmation_rt': self.confirmation_rt,
            'adjustment_onset_rt': self.first_adjustment_rt,
            'fixation_duration_actual': self.times['search_onset'] - self.times['fixation_onset'],
            'fixation_gate_duration_seconds': (
                self.times['search_onset'] - self.times['fixation_gate_onset'] if self.tracking_trial else None
            ),
            'fixation_gate_hold_seconds': self.fixation_gate_hold,
            'fixation_gate_retries': self.fixation_gate_retries,
            'fixation_gate_recalibrations': self.fixation_gate_recalibrations,
            'search_duration_actual': self.times['blank_onset'] - self.times['search_onset'],
            'blank_duration_actual': self.times['response_onset'] - self.times['blank_onset'],
            'frame_period_seconds': self.period,
            'dropped_frames': self.win.nDroppedFrames - self.dropped_start,
            'search_requested_seconds': SEARCH_SECONDS,
            'blank_requested_seconds': BLANK_SECONDS,
            'break_before_trial': 'break_onset' in self.times,
            'break_continue_time': self.break_ended,
            'bar_rgb': BAR_RGB, 'bar_stroke_width_px': self.textures['visible_bar_stroke_px'],
            'bar_length_deg': BAR_LENGTH_DEG, 'outline_size_deg': OUTLINE_HEIGHT_DEG,
            'outline_height_deg': OUTLINE_HEIGHT_DEG,
            'response_bar_length_deg': RESPONSE_BAR_LENGTH_DEG,
            'outline_width_px': self.textures['visible_bar_stroke_px'],
            'stroke_width_deg': self.textures['visible_stroke_deg'],
            'previous_trial_number': self.previous['trial_number'] if self.previous else None,
            'previous_condition': self.previous['condition'] if self.previous else None,
            'previous_distractor_present': self.previous['distractor_present'] if self.previous else None,
            'previous_block_context': self.previous['block_context'] if self.previous else None,
            'previous_target_orientation': self.previous['target_orientation'] if self.previous else None,
            'previous_distractor_orientation': self.previous['distractor_orientation'] if self.previous else None,
            'previous_response_angle': self.previous['response_angle'] if self.previous else None,
            'previous_response_valid': self.previous['response_valid'] if self.previous else None,
            'previous_response_timed_out': self.previous['response_timed_out'] if self.previous else None,
            'previous_target_index': self.previous['target_index'] if self.previous else None,
            'previous_distractor_index': self.previous['distractor_index'] if self.previous else None,
            'previous_confirmation_time': self.previous['confirmation_time'] if self.previous else None,
            'previous_confirmation_to_fixation_seconds': self.times['fixation_onset'] - self.previous['confirmation_time'] if self.previous and self.previous['confirmation_time'] is not None else None,
            'previous_response_end_to_fixation_seconds': self.times['fixation_onset'] - self.previous['response_end_time'] if self.previous else None,
            'lag1_valid': bool(self.previous and self.previous['block'] == self.trial['block'] and self.previous['session_phase'] == self.trial['session_phase']),
        })
        valid = trial['lag1_valid']
        trial['lag1_presence_transition'] = presence_transition(
            trial['previous_distractor_present'] if valid else None, trial['distractor_present'],
        )
        previous_distractor_index = trial['previous_distractor_index'] if valid else None
        lag_steps, lag_deg = spatial_distance(trial['target_index'], previous_distractor_index)
        trial['lag1_distractor_target_distance_steps'] = lag_steps
        trial['lag1_distractor_target_distance_deg'] = lag_deg
        trial['lag1_target_difference'] = wrap180(trial['previous_target_orientation'] - trial['target_orientation']) if valid else None
        trial['lag1_distractor_difference'] = wrap180(trial['previous_distractor_orientation'] - trial['target_orientation']) if valid and trial['previous_distractor_orientation'] is not None else None
        trial['lag1_target_bin'] = int((trial['lag1_target_difference'] + 90) // 30) if trial['lag1_target_difference'] is not None else None
        trial['lag1_distractor_bin'] = int((trial['lag1_distractor_difference'] + 90) // 30) if trial['lag1_distractor_difference'] is not None else None
        for key, value in trial.items():
            self.experiment.addData(key, trial_data_cell(value))
        self.previous = dict(self.trial, response_angle=reported_angle,
                             confirmation_time=self.confirmation_time,
                             response_end_time=self.response_end_time,
                             response_valid=self.response_valid,
                             response_timed_out=self.response_timed_out)
        if self.tracking_trial:
            self.tracker.flush()
            self.tracker.send(f'TRIAL_RESULT {int(self.response_timed_out)}')
        self.trial_active = False
        self.completed_trials += 1

    def close(self):
        if self.closed:
            return
        self.closed = True
        atexit.unregister(self.close)
        try:
            if self.tracker:
                try:
                    if self.trial_active:
                        self.tracker.flush()
                        self.tracker.send('TRIAL_RESULT 2')
                finally:
                    self.tracker.close(self.completed_trials)
        finally:
            self.win.recordFrameIntervals = False
            try:
                if self.win.frameIntervals:
                    self.win.saveFrameIntervals(
                        fileName=str(self.experiment.dataFileName) + '_frame_intervals.csv', clear=False,
                    )
            finally:
                if not getattr(self.win, '_closed', False):
                    self.win.winHandle.remove_handlers(
                        on_key_press=self._on_key_press, on_key_release=self._on_key_release,
                        on_deactivate=self._release_response_keys,
                    )
                    self.win.mouseVisible = True
