"""Shared desktop PsychoPy implementation for dimension_weighting.psyexp.

Pure scheduling/angle helpers can be imported without installing PsychoPy.
Angles are axial: 0 = vertical, 90 = horizontal, clockwise positive.
"""
import json
import math
import random
import re
import secrets
from pathlib import Path

if __package__:
    from .sequence_sampling import generate_contexts, HISTORY_BIN_EDGES
else:
    from Archive.Experiment_1201.sequence_sampling import generate_contexts, HISTORY_BIN_EDGES

TRIALS_PER_BLOCK = 108
BLOCKS_PER_CONTEXT = 4
PRESENT_PER_BLOCK = 54
TOTAL_TRIALS = 2 * BLOCKS_PER_CONTEXT * TRIALS_PER_BLOCK
PRACTICE_TRIALS_PER_BLOCK = 18
PRACTICE_PRESENT_PER_BLOCK = 9
PRACTICE_BLOCKS = 2
TOTAL_PRACTICE_TRIALS = PRACTICE_BLOCKS * PRACTICE_TRIALS_PER_BLOCK
TOTAL_SESSION_TRIALS = TOTAL_TRIALS + TOTAL_PRACTICE_TRIALS
CONTEXT_ORDER_MODE = 'alternating'
ORIENTATION_STEP_DEG = 5
ORIENTATIONS = tuple(range(0, 180, ORIENTATION_STEP_DEG))
SIGNED_DIFFERENCES = tuple(range(-90, 90, ORIENTATION_STEP_DEG))
ROTATE_ITEM_OUTLINES = True
OUTLINE_ROTATION_STEP_DEG = 5
OUTLINE_ROTATIONS = tuple(range(0, 360, OUTLINE_ROTATION_STEP_DEG))
N_ITEMS = 12
EXPERIMENT_REVISION = '2026-11-30-matched-png-outline-strokes'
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
}
FIXATION_MIN_SECONDS = 0.5
FIXATION_MAX_SECONDS = 0.8
SEARCH_SECONDS = 0.8
BLANK_SECONDS = 0.2
RESPONSE_LIMIT_SECONDS = 3.0
FEEDBACK_SECONDS = 0.5
PRACTICE_ERROR_LIMIT_DEG = 50.0
POINTER_DEADZONE_DEG = 0.10
# Preserve the old eight-item array's adjacent center-to-center distance,
# while retaining the old individual item dimensions in a twelve-item array.
RADIUS_DEG = 4.0 * math.sin(math.pi / 8.0) / math.sin(math.pi / N_ITEMS)
OUTLINE_SIZE_DEG = 2.0
STROKE_WIDTH_PX = 8.0
BAR_LENGTH_DEG = 0.9
RESPONSE_BAR_LENGTH_DEG = 1.35
DIAMOND_VERTICES_DEG = ((0.0, math.sqrt(2.0)), (math.sqrt(2.0), 0.0),
                        (0.0, -math.sqrt(2.0)), (-math.sqrt(2.0), 0.0))
# Same 2-by-2-degree triangle, translated so its inscribed-circle center is
# the shared item/bar center. This leaves clearance for every bar orientation.
TRIANGLE_INRADIUS_DEG = 2.0 / (1.0 + math.sqrt(5.0))
TRIANGLE_VERTICES_DEG = ((0.0, 2.0 - TRIANGLE_INRADIUS_DEG),
                         (-1.0, -TRIANGLE_INRADIUS_DEG),
                         (1.0, -TRIANGLE_INRADIUS_DEG))
BACKGROUND_RGB = (0.0, 0.0, 0.0)
GRAY_RGB = (0.5, 0.5, 0.5)
RED_RGB = (1.0, -1.0, -1.0)
BAR_RGB = (1.0, 1.0, 1.0)
BREAK_TEXT = (
    'feel free to take a break at this point. '
    'continue by pressing space bar'
)
INSTRUCTIONS = (
    'find the diamond shape and report its angle by adjusting the bar with the mouse. '
    'click to respond. try to react as quick and accurate as possible.'
)
PRACTICE_INSTRUCTIONS = 'this is a practice block. ' + INSTRUCTIONS
START_CUE = '\n\nPress the space bar to begin.'


def wrap180(angle):
    """Map an axial difference to [-90, 90)."""
    return (angle + 90.0) % 180.0 - 90.0


def cursor_angle(x, y, previous):
    """Convert cursor vector into the orientation of a vertical bar."""
    if math.hypot(x, y) < 1e-8:
        return previous
    return math.degrees(math.atan2(x, y)) % 180.0


def cursor_position(angle, radius=1.5):
    radians = math.radians(angle)
    return (radius * math.sin(radians), radius * math.cos(radians))


def relative_pointer_rotation(previous_xy, current_xy, angle):
    """Increment the randomized bar by circular mouse motion, not position.

    Crossing the center holds the angle and establishes a new baseline;
    the caller always stores current_xy, preventing a jump on leaving center.
    """
    if min(math.hypot(*previous_xy), math.hypot(*current_xy)) < POINTER_DEADZONE_DEG:
        return angle
    before = math.degrees(math.atan2(previous_xy[0], previous_xy[1]))
    after = math.degrees(math.atan2(current_xy[0], current_xy[1]))
    change = (after - before + 180) % 360 - 180
    return (angle + change) % 180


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
        raise ValueError('Participant must be a nonnegative integer for odd/even counterbalancing.')
    return int(value)


def build_schedule(participant, seed, order_mode=CONTEXT_ORDER_MODE,
                   return_validation=False, max_attempts=None):
    """Preplan independent pool shuffles, accepting only screened sequences.

    Absolute orientations are exactly balanced within each context, not each
    block. History differences have approximate coverage in six signed bins;
    no 5-degree difference quota or fixed block-ending presence is imposed.
    """
    number = participant_number(participant)
    contexts = ('SD', 'DD') if number % 2 else ('DD', 'SD')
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
    fixation_rng = random.Random(f'{participant}:{seed}:fixation-jitter-v2')
    outline_rng = random.Random(f'{participant}:{seed}:outline-rotations-v1')
    used_blocks = {c: 0 for c in contexts}
    trials = []
    for block_index, context in enumerate(order):
        context_block = used_blocks[context]
        block = blocks[context][context_block]
        used_blocks[context] += 1
        rng = random.Random(block['block_seed'])
        for trial_index, present in enumerate(block['flags']):
            locations = list(range(N_ITEMS))
            rng.shuffle(locations)
            target_index = locations[0]
            distractor_index = locations[1] if present else None
            orientations = [rng.choice(ORIENTATIONS) for _ in range(N_ITEMS)]
            orientations[target_index] = block['targets'][trial_index]
            if present:
                orientations[distractor_index] = block['distractors'][trial_index]
            shapes = ['circle'] * N_ITEMS
            colors = [list(GRAY_RGB) for _ in range(N_ITEMS)]
            shapes[target_index] = 'diamond'
            if present:
                if context == 'SD':
                    shapes[distractor_index] = 'triangle'
                else:
                    colors[distractor_index] = list(RED_RGB)
            positions = [
                [RADIUS_DEG * math.cos(2 * math.pi * i / N_ITEMS),
                 RADIUS_DEG * math.sin(2 * math.pi * i / N_ITEMS)]
                for i in range(N_ITEMS)
            ]
            valid = trial_index > 0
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
                'sequence_candidate_attempts': validation['candidate_attempts'][context],
                'sequence_sampling_mode': 'independent_balanced_pools',
                'block_order': '-'.join(order),
                'context_order_mode': order_mode,
                'target_index': target_index,
                'distractor_index': distractor_index,
                'target_orientation': orientations[target_index],
                'distractor_orientation': orientations[distractor_index] if present else None,
                'planned_lag1_valid': valid,
                'planned_lag1_distractor_difference': delta_d,
                'planned_lag1_target_difference': delta_t,
                'planned_lag1_distractor_bin': int((delta_d + 90) // 30) if delta_d is not None else None,
                'planned_lag1_target_bin': int((delta_t + 90) // 30) if delta_t is not None else None,
                'initial_response_angle': rng.uniform(0.0, 180.0),
                'fixation_requested_seconds': fixation_rng.uniform(FIXATION_MIN_SECONDS, FIXATION_MAX_SECONDS),
                'array_radius_deg': RADIUS_DEG,
                'item_positions_deg': positions,
                'item_orientations': orientations,
                'item_shapes': shapes,
                'item_outline_rgb': colors,
                'item_outline_orientations': [outline_rng.choice(OUTLINE_ROTATIONS) for _ in range(N_ITEMS)] if ROTATE_ITEM_OUTLINES else [0.0] * N_ITEMS,
                'outline_rotation_mode': 'random_static' if ROTATE_ITEM_OUTLINES else 'fixed',
            })
    return (trials, validation) if return_validation else trials


def build_session_schedule(participant, seed, return_validation=False):
    """Add two independently generated practice mini-blocks to the main plan."""
    main, validation = build_schedule(participant, seed, return_validation=True)
    contexts = ('SD', 'DD') if participant_number(participant) % 2 else ('DD', 'SD')
    master = random.Random(f'{participant}:{seed}:practice-v1')
    outline_rng = random.Random(f'{participant}:{seed}:practice-outlines-v1')
    practice = []
    for block_number, context in enumerate(contexts, 1):
        block_seed = master.getrandbits(64)
        rng = random.Random(block_seed)
        template = next(t for t in main if t['block_context'] == context)
        flags = [True] * PRACTICE_PRESENT_PER_BLOCK + [False] * (PRACTICE_TRIALS_PER_BLOCK - PRACTICE_PRESENT_PER_BLOCK)
        rng.shuffle(flags)
        previous = None
        for i, present in enumerate(flags):
            locations = list(range(N_ITEMS))
            rng.shuffle(locations)
            target_index, distractor_index = locations[0], locations[1] if present else None
            angles = [rng.choice(ORIENTATIONS) for _ in range(N_ITEMS)]
            shapes = ['circle'] * N_ITEMS
            colors = [list(GRAY_RGB) for _ in range(N_ITEMS)]
            shapes[target_index] = 'diamond'
            if present:
                if context == 'SD':
                    shapes[distractor_index] = 'triangle'
                else:
                    colors[distractor_index] = list(RED_RGB)
            trial = dict(template)
            trial.update({
                'block': block_number, 'context_block': 1, 'trial_in_block': i + 1,
                'block_order': '-'.join(contexts), 'distractor_present': present,
                'condition': context if present else 'absent',
                'block_seed': block_seed, 'sequence_candidate_seed': None,
                'sequence_candidate_attempts': 0, 'sequence_sampling_mode': 'practice_uniform',
                'target_index': target_index, 'distractor_index': distractor_index,
                'target_orientation': angles[target_index],
                'distractor_orientation': angles[distractor_index] if present else None,
                'initial_response_angle': rng.uniform(0.0, 180.0),
                'fixation_requested_seconds': rng.uniform(FIXATION_MIN_SECONDS, FIXATION_MAX_SECONDS),
                'item_positions_deg': [list(p) for p in template['item_positions_deg']],
                'item_orientations': angles, 'item_shapes': shapes, 'item_outline_rgb': colors,
                'item_outline_orientations': [outline_rng.choice(OUTLINE_ROTATIONS) for _ in range(N_ITEMS)] if ROTATE_ITEM_OUTLINES else [0.0] * N_ITEMS,
                'is_practice': True, 'session_phase': 'practice',
                'practice_trial_number': len(practice) + 1, 'experimental_trial_number': None,
            })
            dt = wrap180(previous['target_orientation'] - trial['target_orientation']) if previous else None
            dd = wrap180(previous['distractor_orientation'] - trial['target_orientation']) if previous and previous['distractor_present'] else None
            trial.update({
                'planned_lag1_valid': previous is not None,
                'planned_lag1_target_difference': dt, 'planned_lag1_distractor_difference': dd,
                'planned_lag1_target_bin': int((dt + 90) // 30) if dt is not None else None,
                'planned_lag1_distractor_bin': int((dd + 90) // 30) if dd is not None else None,
            })
            practice.append(trial)
            previous = trial
    scheduled = list(practice)
    for i, original in enumerate(main, 1):
        trial = dict(original)
        trial.update(is_practice=False, session_phase='main', practice_trial_number=None,
                     experimental_trial_number=i)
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
        from Archive.Experiment_1201.assets.stimulus_textures import BAR_VISIBLE_FRACTIONS, CIRCLE_VISIBLE_DIAMETER_FRACTION, create_circle_texture, create_polygon_texture
    assets = Path(__file__).resolve().parent / 'assets'
    diameter_px = float(deg2pix(OUTLINE_SIZE_DEG, win.monitor))
    stroke_deg = float(pix2deg(STROKE_WIDTH_PX, win.monitor))
    if diameter_px <= 2 * STROKE_WIDTH_PX:
        raise ValueError('Monitor calibration makes the circle too small for its stroke.')
    path = Path(str(data_path) + '_stimuli') / 'circle_white.png'
    circle_path = create_circle_texture(path, STROKE_WIDTH_PX / diameter_px)
    diamond = create_polygon_texture(path.parent / 'diamond_white.png', DIAMOND_VERTICES_DEG, stroke_deg)
    triangle = create_polygon_texture(path.parent / 'triangle_white.png', TRIANGLE_VERTICES_DEG, stroke_deg)
    return {
        'bar_path': str(assets / 'bar_white.png'), 'circle_path': circle_path,
        'diamond_path': diamond['path'], 'triangle_path': triangle['path'],
        'diamond_size_deg': diamond['size_deg'], 'triangle_size_deg': triangle['size_deg'],
        'item_bar_size_deg': (stroke_deg / BAR_VISIBLE_FRACTIONS[0], BAR_LENGTH_DEG / BAR_VISIBLE_FRACTIONS[1]),
        'response_bar_size_deg': (stroke_deg / BAR_VISIBLE_FRACTIONS[0], RESPONSE_BAR_LENGTH_DEG / BAR_VISIBLE_FRACTIONS[1]),
        'circle_size_deg': (OUTLINE_SIZE_DEG / CIRCLE_VISIBLE_DIAMETER_FRACTION,) * 2,
        'visible_bar_stroke_px': STROKE_WIDTH_PX,
        'visible_circle_diameter_px': diameter_px,
        'visible_circle_stroke_px': STROKE_WIDTH_PX,
        'visible_diamond_stroke_px': STROKE_WIDTH_PX,
        'visible_triangle_stroke_px': STROKE_WIDTH_PX,
        'outline_stroke_reference': 'existing_circle_png',
    }


class ArrayScene:
    """Rotate each outline about its item center; bar angles stay absolute."""
    def __init__(self, win, visual, textures):
        self.circles = [visual.ImageStim(
            win, image=textures['circle_path'], size=textures['circle_size_deg'],
            ori=0, color=GRAY_RGB, colorSpace='rgb',
            interpolate=True, units='deg', autoLog=False,
        ) for _ in range(N_ITEMS)]
        self.diamond = visual.ImageStim(
            win, image=textures['diamond_path'], size=textures['diamond_size_deg'],
            ori=0, color=GRAY_RGB, colorSpace='rgb', interpolate=True,
            units='deg', autoLog=False,
        )
        self.triangle = visual.ImageStim(
            win, image=textures['triangle_path'], size=textures['triangle_size_deg'],
            ori=0, color=GRAY_RGB, colorSpace='rgb', interpolate=True,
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
        from psychopy import core, event, logging, visual
        from psychopy.hardware import keyboard
        self.core, self.event, self.logging = core, event, logging
        self.win, self.experiment = win, experiment
        self.keyboard = keyboard_device if keyboard_device is not None else keyboard.Keyboard()
        self.mouse = event.Mouse(win=win, visible=False)
        self.index = -1
        participant_number(exp_info['participant'])
        entered_seed = str(exp_info.get('seed', '')).strip()
        self.seed = int(entered_seed) if entered_seed else secrets.randbits(63)
        exp_info['seed'] = str(self.seed)
        self.schedule, self.sequence_validation = build_session_schedule(
            exp_info['participant'], self.seed, return_validation=True
        )
        exp_info['block_order'] = next(t['block_order'] for t in self.schedule if not t['is_practice'])
        exp_info['experiment_revision'] = EXPERIMENT_REVISION
        self.period = float(win.monitorFramePeriod)
        self.phase_frames = {
            'search': max(1, int(round(SEARCH_SECONDS / self.period))),
            'blank': max(1, int(round(BLANK_SECONDS / self.period))),
        }
        for trial in self.schedule:
            trial['fixation_frames'] = fixation_frame_count(trial['fixation_requested_seconds'], self.period)
            trial['fixation_scheduled_seconds'] = trial['fixation_frames'] * self.period
        self.feedback_frames = max(1, int(round(FEEDBACK_SECONDS / self.period)))
        self.plan_path = Path(str(experiment.dataFileName) + '_trial_plan.json')
        self.plan_path.parent.mkdir(parents=True, exist_ok=True)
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
        self.message = visual.TextStim(
            win, text='', color='white', units='height', height=.032,
            wrapWidth=1.35, autoLog=False,
        )
        self.previous = None
        self.stage = None
        self.times = {}
        self.closed = False
        metadata = {
            'experiment': 'dimension_weighting',
            'experiment_revision': EXPERIMENT_REVISION,
            'participant': str(exp_info['participant']), 'seed': self.seed,
            'angle_convention': '0 vertical; 90 horizontal; clockwise positive; axial [0,180)',
            'signed_error_convention': 'wrap180(report - target) in [-90,90)',
            'total_trials': TOTAL_TRIALS, 'trials_per_block': TRIALS_PER_BLOCK,
            'total_session_trials': TOTAL_SESSION_TRIALS,
            'practice_trials_per_block': PRACTICE_TRIALS_PER_BLOCK,
            'practice_blocks': PRACTICE_BLOCKS,
            'blocks_per_context': BLOCKS_PER_CONTEXT,
            'context_order_mode': self.schedule[0]['context_order_mode'],
            'stimulus_orientation_grid_deg': list(ORIENTATIONS),
            'orientation_sampling': 'independently shuffled balanced context-level pools; target: twelve copies per orientation per context; salient distractor: six copies; ordinary bars: independent random grid samples',
            'sequence_validation': self.sequence_validation,
            'history_bin_edges_deg': list(HISTORY_BIN_EDGES),
            'max_sequence_attempts_per_context': MAX_SEQUENCE_ATTEMPTS,
            'present_per_block': PRESENT_PER_BLOCK,
            'background_rgb': BACKGROUND_RGB, 'bar_rgb': BAR_RGB,
            'array_radius_deg': RADIUS_DEG, 'array_diameter_deg': 2 * RADIUS_DEG,
            'adjacent_center_distance_deg': 2 * RADIUS_DEG * math.sin(math.pi / N_ITEMS),
            'outline_size_deg': OUTLINE_SIZE_DEG, 'outline_width_px': STROKE_WIDTH_PX,
            'bar_stroke_width_px': STROKE_WIDTH_PX, 'bar_length_deg': BAR_LENGTH_DEG,
            'response_bar_length_deg': RESPONSE_BAR_LENGTH_DEG,
            'stimulus_textures': self.textures,
            'diamond_vertices_deg': DIAMOND_VERTICES_DEG,
            'outline_rotation_policy': ('independent random static outline rotations about each item center; inner-bar orientations are independent absolute screen angles' if ROTATE_ITEM_OUTLINES else 'fixed outer outlines; independent absolute inner-bar screen angles'),
            'rotate_item_outlines': ROTATE_ITEM_OUTLINES,
            'outline_rotation_grid_deg': list(OUTLINE_ROTATIONS),
            'triangle_vertices_deg': TRIANGLE_VERTICES_DEG,
            'triangle_inradius_deg': TRIANGLE_INRADIUS_DEG,
            'nominal_seconds': {'fixation_range': [FIXATION_MIN_SECONDS, FIXATION_MAX_SECONDS], 'search': SEARCH_SECONDS, 'blank': BLANK_SECONDS, 'response_limit': RESPONSE_LIMIT_SECONDS, 'feedback': FEEDBACK_SECONDS},
            'fixation_sampling': 'independent uniform seconds, rounded to the nearest refresh within the range',
            'response_pointer_policy': 'hidden cursor; random initial bar angle plus incremental circular pointer displacement; no pointer warping; center deadzone resets baseline',
            'pointer_deadzone_deg': POINTER_DEADZONE_DEG,
            'frame_period_seconds': self.period, 'fixed_phase_frames': dict(self.phase_frames),
            'eyetracking': False, 'feedback': 'red too slow for all timeouts; red wrong for practice axial errors greater than 50 degrees',
            'practice_trials': TOTAL_PRACTICE_TRIALS,
            'practice_error_limit_deg': PRACTICE_ERROR_LIMIT_DEG,
            'main_instructions': INSTRUCTIONS, 'practice_instructions': PRACTICE_INSTRUCTIONS,
            'trials': self.schedule,
        }
        self.plan_path.write_text(json.dumps(metadata, indent=2), encoding='utf-8')
        self.win.recordFrameIntervals = True

    def _message_start(self, text):
        self.message.text = text
        self.message.color = 'white'
        self.mouse.setVisible(False)
        self.message_first_frame = True

    def _message_frame(self):
        if self.message_first_frame:
            # Clear on the first visible refresh, so earlier presses cannot skip it.
            self.win.callOnFlip(self.keyboard.clearEvents)
            self.message_first_frame = False
            self.message.draw()
            return True
        if self.keyboard.getKeys(keyList=['space'], waitRelease=False):
            return False
        self.message.draw()
        return True

    def start_instructions(self):
        self._message_start(PRACTICE_INSTRUCTIONS + START_CUE)

    def instructions_frame(self):
        return self._message_frame()

    def start_end(self):
        self._message_start('The experiment is complete. Thank you.\n\nPress the space bar to finish.')

    def end_frame(self):
        return self._message_frame()

    def begin_trial(self):
        self.mouse.setVisible(False)
        self.index += 1
        self.trial = self.schedule[self.index]
        if self.previous and (self.previous['block'] != self.trial['block']
                              or self.previous['session_phase'] != self.trial['session_phase']):
            self.previous = None
        self.phase_frames['fixation'] = self.trial['fixation_frames']
        self.scene = self.scenes[self.index % 2]
        if self.scene.prepared_index != self.index:
            raise RuntimeError('Upcoming array was not prepared before the preceding response.')
        self.times = {}
        self.row = {}
        self.first_movement_rt = None
        self.first_adjustment_rt = None
        self.confirmation_time = None
        self.confirmation_rt = None
        self.confirmation_cursor = None
        self.response_end_time = None
        self.response_valid = False
        self.response_timed_out = False
        self.feedback_text = None
        self.initial_cursor = None
        self.last_cursor = None
        self.break_started = None
        self.break_ended = None
        self.prepared_next = False
        self.dropped_start = self.win.nDroppedFrames
        if self.index and self.trial['trial_in_block'] == 1 and self.trial['is_practice']:
            self.stage = 'practice_instructions'
            self._message_start(PRACTICE_INSTRUCTIONS + START_CUE)
        elif not self.trial['is_practice'] and self.trial['experimental_trial_number'] == 1:
            self.stage = 'main_instructions'
            self._message_start(INSTRUCTIONS + START_CUE)
        elif self.index and self.trial['trial_in_block'] == 1:
            self.stage = 'break'
            self._message_start(BREAK_TEXT)
        else:
            self._start_phase('fixation')

    def _start_phase(self, phase):
        self.stage = phase
        self.phase_onset_pending = True
        if phase == 'response':
            self.response_angle = self.trial['initial_response_angle']
            self.response_bar.setOri(self.response_angle, log=False)
            self.initial_cursor = None
            self.last_cursor = None
            self.pointer_has_moved = False
            self.previous_left = True  # require release before accepting a new click
            self.click_armed = False
            self.mouse.setVisible(False)

    def _stamp_phase(self):
        self.win.timeOnFlip(self.times, self.stage + '_onset')
        if self.stage == 'response':
            self.win.callOnFlip(self._capture_response_pointer)
        self.phase_onset_pending = False

    def _capture_response_pointer(self):
        # Pyglet's macOS cursor-warp path can fail with an NSEvent/objectForKey_
        # error. Read the real pointer instead of moving it. Until the participant
        # moves, its previous position must not overwrite the randomized bar.
        self.initial_cursor = tuple(float(value) for value in self.mouse.getPos())
        self.last_cursor = self.initial_cursor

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

    def _finish_response(self, timed_out, now, xy=None):
        self.response_end_time = now
        self.response_timed_out = bool(timed_out)
        self.response_valid = not timed_out
        if timed_out:
            self.feedback_text = 'too slow'
        else:
            self.confirmation_time = now
            self.confirmation_rt = now - self.times['response_onset']
            self.confirmation_cursor = xy
            error = wrap180(self.response_angle - self.trial['target_orientation'])
            if self.trial['is_practice'] and abs(error) > PRACTICE_ERROR_LIMIT_DEG + 1e-9:
                self.feedback_text = 'wrong'
        if self.feedback_text:
            self.message.text = self.feedback_text
            self.message.color = 'red'
            self._start_phase('feedback')
            return self._feedback_frame()
        return False

    def _response_frame(self, first_frame):
        if first_frame:
            self.response_bar.draw()
            return True
        now = self.logging.defaultClock.getTime()
        rt = now - self.times['response_onset']
        # Input at or after the deadline is never accepted, including clicks.
        if now >= self.times['response_onset'] + RESPONSE_LIMIT_SECONDS:
            return self._finish_response(True, now)
        xy = tuple(float(v) for v in self.mouse.getPos())
        moved = math.hypot(xy[0] - self.last_cursor[0], xy[1] - self.last_cursor[1]) > 1e-6
        if moved:
            self.pointer_has_moved = True
            if self.first_movement_rt is None:
                self.first_movement_rt = rt
        new_angle = relative_pointer_rotation(self.last_cursor, xy, self.response_angle)
        if abs(wrap180(new_angle - self.response_angle)) > 1e-6 and self.first_adjustment_rt is None:
            self.first_adjustment_rt = rt
        self.response_angle = new_angle
        self.last_cursor = xy
        self.response_bar.setOri(self.response_angle, log=False)
        left = bool(self.mouse.getPressed()[0])
        if not left:
            self.click_armed = True
        if self.click_armed and left and not self.previous_left:
            return self._finish_response(False, now, xy)
        self.previous_left = left
        self.response_bar.draw()
        return True

    def trial_frame(self):
        if self.stage in ('break', 'practice_instructions', 'main_instructions'):
            if self.break_started is None:
                key = 'break_onset' if self.stage == 'break' else 'instruction_onset'
                self.win.timeOnFlip(self.times, key)
                self.break_started = True
            if self._message_frame():
                return True
            self.break_ended = self.logging.defaultClock.getTime()
            self._start_phase('fixation')

        if self.stage == 'feedback':
            return self._feedback_frame()
        future_flip = self.win.getFutureFlipTime(clock=None)
        if self.stage in self.phase_frames and not self.phase_onset_pending:
            onset = self.times[self.stage + '_onset']
            duration = self.phase_frames[self.stage] * self.period
            if future_flip >= onset + duration - .001:
                self._start_phase({'fixation': 'search', 'search': 'blank', 'blank': 'response'}[self.stage])

        first_frame = self.phase_onset_pending
        if first_frame:
            self._stamp_phase()
        elif self.stage == 'fixation':
            self._prepare_next()
        if self.stage == 'fixation':
            self.fixation.draw()
        elif self.stage == 'search':
            self.scene.draw()
        elif self.stage == 'response':
            return self._response_frame(first_frame)
        return True

    def end_trial(self):
        # Builder's pilot settings can restore the cursor between routines.
        self.mouse.setVisible(False)
        trial = dict(self.trial)
        trial.update(self.times)
        reported_angle = self.response_angle if self.response_valid else None
        trial.update({
            'response_angle': reported_angle,
            'final_displayed_response_angle': self.response_angle,
            'signed_error': wrap180(reported_angle - self.trial['target_orientation']) if reported_angle is not None else None,
            'response_valid': self.response_valid,
            'response_timed_out': self.response_timed_out,
            'response_end_time': self.response_end_time,
            'response_limit_seconds': RESPONSE_LIMIT_SECONDS,
            'response_control_mode': 'hidden_circular_offset',
            'response_pointer_visible': False,
            'initial_mouse_bar_offset_deg': wrap180(self.trial['initial_response_angle'] - cursor_angle(*self.initial_cursor, self.trial['initial_response_angle'])) if self.initial_cursor and math.hypot(*self.initial_cursor) >= POINTER_DEADZONE_DEG else None,
            'feedback_text': self.feedback_text,
            'feedback_scheduled_seconds': self.feedback_frames * self.period if self.feedback_text else 0.0,
            'practice_error_limit_deg': PRACTICE_ERROR_LIMIT_DEG,
            'confirmation_time': self.confirmation_time,
            'confirmation_rt': self.confirmation_rt,
            'adjustment_onset_rt': self.first_adjustment_rt,
            'mouse_movement_onset_rt': self.first_movement_rt,
            'confirmation_cursor_deg': self.confirmation_cursor,
            'response_pointer_start_deg': self.initial_cursor,
            'response_pointer_moved': self.pointer_has_moved,
            'fixation_duration_actual': self.times['search_onset'] - self.times['fixation_onset'],
            'search_duration_actual': self.times['blank_onset'] - self.times['search_onset'],
            'blank_duration_actual': self.times['response_onset'] - self.times['blank_onset'],
            'frame_period_seconds': self.period,
            'dropped_frames': self.win.nDroppedFrames - self.dropped_start,
            'search_requested_seconds': SEARCH_SECONDS,
            'blank_requested_seconds': BLANK_SECONDS,
            'break_before_trial': bool(not self.trial['is_practice'] and self.trial['experimental_trial_number'] > 1 and self.trial['trial_in_block'] == 1),
            'break_continue_time': self.break_ended,
            'bar_rgb': BAR_RGB, 'bar_stroke_width_px': STROKE_WIDTH_PX,
            'bar_length_deg': BAR_LENGTH_DEG, 'outline_size_deg': OUTLINE_SIZE_DEG,
            'response_bar_length_deg': RESPONSE_BAR_LENGTH_DEG,
            'outline_width_px': STROKE_WIDTH_PX,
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

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.mouse.setVisible(True)
        self.win.recordFrameIntervals = False
