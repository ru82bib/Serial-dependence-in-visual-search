"""Headless regressions for the standalone behavioral experiment."""

from ast import literal_eval
from collections import Counter
from contextlib import ExitStack
import json
import math
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import dimension_weighting_runtime as runtime
from dimension_weighting_runtime import build_session_schedule
import dimension_weighting_behavioral as launcher
import sequence_sampling as sampling


class SimulatedWindow:
    def __init__(self, hz=120):
        self.refresh = hz
        self.monitorFramePeriod = 1 / 60
        self.size = self.frameBufferSize = (1680, 1050)
        self._isFullScr = True
        self.screen = 0
        self.monitor = Mock(name='monitor')
        self.monitor.name = 'testMonitor'
        self.now = 0.0
        self.frame_number = 0
        self.nDroppedFrames = 0
        self.frameIntervals = []
        self.after_flip = []
        self.winHandle = Mock()
        self.winHandle.push_handlers.side_effect = lambda **handlers: setattr(self, 'handlers', handlers)

    def getActualFrameRate(self, **kwargs):
        return self.refresh

    def getFutureFlipTime(self, clock=None):
        return self.now + self.monitorFramePeriod

    def callOnFlip(self, callback, *args):
        self.after_flip.append((callback, args))

    def timeOnFlip(self, target, key):
        self.callOnFlip(lambda: target.update({key: self.now}))

    def flip(self):
        self.frame_number += 1
        self.now = self.frame_number / self.refresh
        pending, self.after_flip = self.after_flip, []
        for callback, args in pending:
            callback(*args)

    def key_event(self, pressed, symbol='space'):
        self.handlers['on_key_press' if pressed else 'on_key_release'](symbol, None)


class SimulatedStimulus:
    def __init__(self, win, **kwargs):
        self.image = kwargs.get('image')

    def draw(self):
        pass

    def setOri(self, angle, **kwargs):
        self.ori = angle

    def setPos(self, position, **kwargs):
        pass

    def setColor(self, color, **kwargs):
        pass


class ControllerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from assets import stimulus_textures  # Load the PNG dependencies before patching sys.modules.

        cls.schedule = runtime.build_session_schedule('001', 123, return_validation=True)

    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        output = stack.enter_context(tempfile.TemporaryDirectory())
        self.stem = Path(output) / 'session'
        self.window = SimulatedWindow()
        self.experiment = SimpleNamespace(dataFileName=str(self.stem), row={})
        self.experiment.addData = self.experiment.row.__setitem__
        self.logging = SimpleNamespace(
            defaultClock=SimpleNamespace(getTime=lambda: self.window.now, getLastResetTime=lambda: 50),
            warning=Mock(), error=Mock(),
        )
        self.psychopy = SimpleNamespace(
            core=SimpleNamespace(monotonicClock=SimpleNamespace(getLastResetTime=lambda: 40)),
            logging=self.logging,
            visual=SimpleNamespace(ShapeStim=SimulatedStimulus, ImageStim=SimulatedStimulus,
                                   TextStim=SimulatedStimulus),
        )
        units = SimpleNamespace(
            deg2pix=lambda angle, monitor: angle * 37.138436,
            pix2deg=lambda pixels, monitor: pixels / 37.138436,
        )
        stack.enter_context(patch.dict(sys.modules, {
            'psychopy': self.psychopy, 'psychopy.hardware': SimpleNamespace(keyboard=Mock()),
            'pyglet.window': SimpleNamespace(key=SimpleNamespace(LEFT='left', RIGHT='right', SPACE='space')),
            'psychopy.tools.monitorunittools': units,
        }))
        stack.enter_context(patch.object(runtime, 'build_session_schedule', return_value=self.schedule))
        self.keys = SimpleNamespace(clearEvents=Mock(), getKeys=Mock(return_value=['space']))

    def controller(self, **info):
        controller = runtime.ExperimentController(
            self.window, {'participant': '001', 'seed': '123', **info},
            self.experiment, self.stem.parent, keyboard_device=self.keys,
        )
        self.addCleanup(controller.close)
        return controller

    def to_response(self, controller):
        controller.begin_trial()
        while 'response_onset' not in controller.times:
            self.assertTrue(controller.trial_frame())
            self.window.flip()

    def test_target_shape_counterbalance_and_triangle_instructions(self):
        expected = (
            (('SD', 'DD'), 'diamond'), (('DD', 'SD'), 'diamond'),
            (('SD', 'DD'), 'triangle'), (('DD', 'SD'), 'triangle'),
        )
        self.assertEqual(tuple(runtime.participant_assignment(f'{n:03}')
                               for n in range(1, 9)), expected * 2)

        schedule, validation = build_session_schedule('003', 123, return_validation=True)
        with patch.object(runtime, 'build_session_schedule', return_value=(schedule, validation)):
            controller = self.controller(participant='003')
        plan = json.loads(controller.plan_path.read_text())
        self.assertEqual(plan['target_shape'], 'triangle')
        self.assertEqual({trial['target_shape'] for trial in plan['trials']}, {'triangle'})
        for trial in plan['trials']:
            self.assertEqual(trial['item_shapes'][trial['target_index']], 'triangle')
            if trial['distractor_present']:
                index = trial['distractor_index']
                shape = 'diamond' if trial['block_context'] == 'SD' else 'circle'
                color = runtime.GREEN_RGB if shape == 'diamond' else runtime.RED_RGB
                self.assertEqual(trial['distractor_shape'], shape)
                self.assertEqual(trial['item_shapes'][index], shape)
                self.assertEqual(trial['item_outline_rgb'][index], list(color))
            else:
                self.assertIsNone(trial['distractor_shape'])

        controller.start_instructions()
        self.assertEqual(controller.message.text.splitlines()[0], 'Your target is the TRIANGLE.')
        self.assertEqual(controller.opening_target.image, controller.textures['triangle_path'])
        first_main = next(i for i, trial in enumerate(schedule) if not trial['is_practice'])
        controller.index = first_main - 1
        controller.scenes[first_main % 2].prepare(schedule[first_main], first_main)
        controller.begin_trial()
        self.assertEqual(controller.stage, 'main_instructions')
        self.assertEqual(controller.message.text.splitlines()[0], 'Your target is the TRIANGLE.')

    def test_search_outline_heights_match_and_leave_clearance(self):
        import math

        import numpy as np
        from PIL import Image

        controller = self.controller()
        plan = json.loads(controller.plan_path.read_text())
        self.assertEqual(plan['outline_height_deg'], 2.0)
        self.assertEqual(plan['outline_size_deg'], 2.0)
        self.assertFalse(plan['rotate_item_outlines'])
        self.assertAlmostEqual(plan['array_radius_deg'], 5.0, places=4)
        self.assertAlmostEqual(plan['adjacent_center_distance_deg'], 3.8268, places=4)
        for trial in plan['trials']:
            for field in ('item_positions_deg', 'item_orientations', 'item_shapes',
                          'item_outline_rgb', 'item_outline_orientations'):
                self.assertEqual(len(trial[field]), 8)
            for x, y in trial['item_positions_deg']:
                self.assertAlmostEqual(math.hypot(x, y), plan['array_radius_deg'])
        self.assertTrue(all(angle == 0 for trial in plan['trials']
                            for angle in trial['item_outline_orientations']))
        textures = controller.textures
        for shape in ('circle', 'diamond', 'triangle'):
            with self.subTest(shape=shape):
                with Image.open(textures[f'{shape}_path']) as texture:
                    alpha = np.asarray(texture.getchannel('A'))
                    rows = np.flatnonzero(np.any(alpha >= 128, axis=1))
                _, canvas_height = textures[f'{shape}_size_deg']
                visible_height = (rows[-1] - rows[0] + 1) * canvas_height / alpha.shape[0]
                self.assertAlmostEqual(visible_height, 2.0, delta=0.003)

        stroke = textures['visible_stroke_deg']
        bar_corner_radius = math.hypot(runtime.BAR_LENGTH_DEG, stroke) / 2
        triangle_inner_radius = plan['triangle_inradius_deg'] - stroke / 2
        self.assertGreater(triangle_inner_radius, bar_corner_radius)

    def test_schedule_and_timing_at_120_hz(self):
        controller = self.controller()
        plan = json.loads(controller.plan_path.read_text())
        self.assertEqual(plan['acquisition_mode'], 'behavioral')
        self.assertEqual(len(plan['trials']), 890)
        self.assertTrue(all(trial['acquisition_mode'] == 'behavioral' for trial in plan['trials']))
        controller.start_instructions()
        self.assertEqual(controller.message.text.splitlines()[0], 'Your target is the DIAMOND.')
        self.assertIn('Shape practice.', controller.message.text)
        self.assertEqual(controller.opening_target.image, controller.textures['diamond_path'])
        response_path = Path(controller.opening_response.image)
        self.assertEqual(response_path.name, 'response_rotation.png')
        self.assertTrue(response_path.is_file())
        with ExitStack() as stack:
            draw_target = stack.enter_context(patch.object(controller.opening_target, 'draw'))
            draw_response = stack.enter_context(patch.object(controller.opening_response, 'draw'))
            self.assertTrue(controller.instructions_frame())
            self.window.flip()
            self.assertFalse(controller.instructions_frame())
        draw_target.assert_called_once_with()
        draw_response.assert_called_once_with()
        self.assertAlmostEqual(self.window.monitorFramePeriod, 1 / 120)
        self.assertAlmostEqual(self.window.refreshThreshold, 1.2 / 120)
        self.assertAlmostEqual(controller.textures['visible_bar_stroke_px'], 5.19938104)
        stages, completed = Counter(), Counter()
        practice_starts, main_starts, break_trials = [], [], []
        practice_presence = Counter()
        for index in range(len(controller.schedule)):
            controller.begin_trial()
            stages[controller.stage] += 1
            if controller.stage == 'practice_instructions':
                self.assertIn('Color practice.', controller.message.text)
            if controller.stage == 'break':
                completed_block = controller.trial['block'] - 1
                self.assertIn(f'Block {completed_block} of 8 complete.', controller.message.text)
            for _ in range(800):
                if (index % 11 != 0 and controller.stage == 'response'
                        and 'response_onset' in controller.times):
                    self.window.key_event(True)
                    self.window.key_event(False)
                if not controller.trial_frame():
                    break
                self.window.flip()
            else:
                self.fail(f'Trial {index + 1} stalled in {controller.stage}')
            controller.end_trial()
            row = self.experiment.row
            completed[row['session_phase']] += 1
            if row['is_practice']:
                practice_presence[row['block_context'], row['distractor_present']] += 1
            if row['trial_in_block'] == 1:
                if row['is_practice']:
                    practice_starts.append((row['trial_number'], row['block_context']))
                    self.assertTrue(row['distractor_present'])
                    distractor = row['distractor_index']
                    shape = literal_eval(row['item_shapes'])[distractor]
                    color = literal_eval(row['item_outline_rgb'])[distractor]
                    if row['block_context'] == 'SD':
                        self.assertEqual(shape, 'triangle')
                        self.assertEqual(color, list(runtime.GREEN_RGB))
                    else:
                        self.assertEqual(shape, 'circle')
                        self.assertEqual(color, list(runtime.RED_RGB))
                else:
                    main_starts.append((row['trial_number'], row['block_context']))
                self.assertFalse(row['lag1_valid'])
            if row['break_before_trial']:
                break_trials.append(row['trial_number'])
            self.assertAlmostEqual(row['search_duration_actual'], 0.8)
            self.assertEqual(row['response_limit_seconds'], 4.0)
            self.assertAlmostEqual(row['blank_duration_actual'], .2)
            self.assertEqual(row['lag1_valid'], row['planned_lag1_valid'])
            self.assertEqual(row['lag1_distractor_difference'], row['planned_lag1_distractor_difference'])
            self.assertEqual(row['lag1_presence_transition'], row['planned_lag1_presence_transition'])
            self.assertEqual(row['lag1_distractor_target_distance_steps'],
                             row['planned_lag1_distractor_target_distance_steps'])
            self.assertEqual(row['response_timed_out'], index % 11 == 0)
            start, target = row['initial_response_angle'], row['target_orientation']
            offset = (start - target + 90) % 180 - 90
            self.assertGreaterEqual(abs(offset), 20.0)
            self.assertAlmostEqual(row['initial_response_target_offset_deg'], offset)
            self.assertAlmostEqual(row['initial_response_target_separation_deg'], abs(offset))
            self.assertEqual(row['acquisition_mode'], 'behavioral')
            self.assertNotIn('fixation_gate_required', row)
            self.assertAlmostEqual(row['fixation_duration_actual'], row['fixation_scheduled_seconds'])
            if row['response_valid']:
                self.assertEqual(row['response_angle'], row['final_displayed_response_angle'])
        self.assertEqual(completed, {'main': 864, 'practice': 26})
        self.assertEqual(stages['practice_instructions'], 1)
        self.assertEqual(stages['main_instructions'], 1)
        self.assertEqual(stages['break'], 7)
        self.assertEqual(practice_starts, [(1, 'SD'), (17, 'DD')])
        self.assertEqual(practice_presence, {
            ('SD', True): 8, ('SD', False): 8, ('DD', True): 5, ('DD', False): 5,
        })
        self.assertEqual(main_starts, list(zip(range(27, 890, 108), ('SD', 'DD') * 4)))
        self.assertEqual(break_trials, list(range(135, 890, 108)))
        controller.start_end()
        self.assertIn('Block 8 of 8 complete.', controller.message.text)
        self.assertEqual(controller.completed_trials, 890)

    def test_spatial_quotas_and_distances_are_realized(self):
        schedule, audit = self.schedule
        by_context = {}
        for context in ('SD', 'DD'):
            main = [trial for trial in schedule
                    if trial['block_context'] == context and not trial['is_practice']]
            for presence in (True, False):
                positions = Counter(trial['target_index'] for trial in main
                                    if trial['distractor_present'] == presence)
                self.assertEqual(positions, dict.fromkeys(range(8), 27))
            present = [trial for trial in main if trial['distractor_present']]
            self.assertEqual(Counter(trial['distractor_index'] for trial in present),
                             dict.fromkeys(range(8), 27))
            same_distances, lag_distances = Counter(), Counter()
            previous = None
            for trial in main:
                target = trial['item_positions_deg'][trial['target_index']]
                if trial['distractor_present']:
                    distractor = trial['item_positions_deg'][trial['distractor_index']]
                    distance = math.hypot(target[0] - distractor[0], target[1] - distractor[1])
                    self.assertGreater(distance, 0)
                    self.assertAlmostEqual(distance, trial['target_distractor_distance_deg'])
                    same_distances[trial['target_distractor_distance_steps']] += 1
                if trial['trial_in_block'] > 1 and previous['distractor_present']:
                    distractor = previous['item_positions_deg'][previous['distractor_index']]
                    distance = math.hypot(target[0] - distractor[0], target[1] - distractor[1])
                    self.assertAlmostEqual(distance, trial['planned_lag1_distractor_target_distance_deg'])
                    lag_distances[trial['planned_lag1_distractor_target_distance_steps']] += 1
                else:
                    self.assertIsNone(trial['planned_lag1_distractor_target_distance_steps'])
                previous = trial
            spatial = audit['spatial']['contexts'][context]
            self.assertEqual([same_distances[i] for i in range(5)], [0, 62, 61, 62, 31])
            self.assertEqual([lag_distances[i] for i in range(5)], spatial['lag1_quotas'])
            by_context[context] = lag_distances
        shape, color = by_context['SD'], by_context['DD']
        gap = max(abs(shape[i] / sum(shape.values()) - color[i] / sum(color.values())) for i in range(5))
        self.assertAlmostEqual(gap, audit['spatial']['max_lag1_proportion_gap'])
        self.assertLessEqual(gap, .005)

    def test_orientation_checks_match_the_scheduled_trials(self):
        schedule, audit = self.schedule
        expected = dict.fromkeys(range(0, 180, 5), 6)
        for context in ('SD', 'DD'):
            main = [trial for trial in schedule
                    if trial['block_context'] == context and not trial['is_practice']]
            report = audit['contexts'][context]
            for presence in (True, False):
                counts = Counter(t['target_orientation'] for t in main if t['distractor_present'] == presence)
                self.assertEqual(counts, expected)
            self.assertEqual(Counter(t['distractor_orientation'] for t in main if t['distractor_present']),
                             expected)
            pa_target, pa_distractor, same_trial = [], [], []
            pp_trials = 0
            for previous, trial in zip([None, *main], main):
                if trial['distractor_present']:
                    delta = (trial['distractor_orientation'] - trial['target_orientation'] + 90) % 180 - 90
                    self.assertEqual(trial['same_trial_distractor_difference'], delta)
                    same_trial.append(delta)
                else:
                    self.assertIsNone(trial['same_trial_distractor_difference'])
                if trial['trial_in_block'] == 1:
                    self.assertIsNone(trial['planned_lag1_presence_transition'])
                elif previous['distractor_present']:
                    if trial['distractor_present']:
                        self.assertEqual(trial['planned_lag1_presence_transition'], 'PP')
                        pp_trials += 1
                    else:
                        self.assertEqual(trial['planned_lag1_presence_transition'], 'PA')
                        pa_target.append((previous['target_orientation'] - trial['target_orientation'] + 90) % 180 - 90)
                        pa_distractor.append((previous['distractor_orientation'] - trial['target_orientation'] + 90) % 180 - 90)
            bins = lambda values: [sum(low <= value < low + 30 for value in values)
                                  for low in range(-90, 90, 30)]
            self.assertEqual(report['present_to_absent']['histograms'], {
                'target_history': bins(pa_target), 'distractor_history': bins(pa_distractor),
            })
            self.assertEqual(report['present_to_absent']['eligible'], len(pa_distractor))
            self.assertEqual(report['present_to_present']['eligible'], pp_trials)
            self.assertEqual(report['same_trial']['signed_difference_histogram'], bins(same_trial))
            self.assertTrue(all(report['checks'].values()))
        self.assertTrue(all(audit['context_comparison']['checks'].values()))

    def test_confirmation_saves_last_flipped_angle(self):
        controller = self.controller()
        self.to_response(controller)
        original = controller.displayed_angle
        self.assertEqual(original, controller.trial['initial_response_angle'])
        self.window.key_event(True, 'right')
        self.window.key_event(False, 'right')
        self.assertTrue(controller.trial_frame())
        self.assertNotEqual(controller.response_angle, original)
        self.assertEqual(controller.displayed_angle, original)
        self.window.key_event(True)
        self.window.key_event(False)
        controller.trial_frame()
        self.assertTrue(controller.response_valid)
        self.assertEqual(controller.response_angle, original)
        self.assertEqual(controller.displayed_angle, original)
        self.assertEqual(controller.confirmation_rt, 0.0)

    def test_arrow_taps_and_held_rotation(self):
        controller = self.controller()
        self.to_response(controller)
        onset = controller.times['response_onset']
        original = controller.displayed_angle
        self.window.key_event(True, 'left')
        self.window.key_event(False, 'left')
        self.assertAlmostEqual(controller.response_angle, (original - 1) % 180)
        self.window.key_event(True, 'right')
        self.window.key_event(True, 'right')  # OS repeat is not an extra tap.
        self.assertAlmostEqual(controller.response_angle, original)
        self.window.now = onset + .17
        self.assertTrue(controller.trial_frame())
        self.assertAlmostEqual(controller.response_angle, original)
        self.window.now = onset + .43
        self.assertTrue(controller.trial_frame())
        self.assertAlmostEqual(controller.response_angle, (original + 27.5) % 180)
        self.window.now = onset + .68
        self.window.key_event(False, 'right')
        self.assertAlmostEqual(controller.response_angle, (original + 55) % 180)
        self.window.now = onset + 1
        self.assertTrue(controller.trial_frame())
        self.assertAlmostEqual(controller.response_angle, (original + 55) % 180)

    def test_held_space_requires_fresh_press_and_deadline_uses_event_time(self):
        for press_rt, valid in ((3.0, True), (3.999, True), (4.0, False), (4.001, False)):
            with self.subTest(press_rt=press_rt):
                controller = self.controller()
                self.window.key_event(True)
                self.to_response(controller)
                self.window.key_event(True)
                self.assertIsNone(controller.pending_confirmation)
                self.window.key_event(False)
                onset = controller.times['response_onset']
                self.window.now = onset + press_rt
                self.window.key_event(True)
                self.window.key_event(False)
                self.window.now = onset + 4.01
                controller.trial_frame()
                self.assertEqual(controller.response_valid, valid)
                self.assertEqual(controller.response_timed_out, not valid)
                if valid:
                    self.assertAlmostEqual(controller.confirmation_rt, press_rt)
                else:
                    self.assertIsNone(controller.confirmation_rt)
                controller.close()

    def test_missing_refresh_measurement_uses_window_estimate(self):
        self.window.getActualFrameRate = lambda **kwargs: None
        controller = self.controller()
        self.assertEqual(controller.display['refresh_source'], 'window_estimate')
        self.assertEqual(controller.period, 1 / 60)


class LauncherTests(unittest.TestCase):
    def test_coder_starts_and_saves_completed_trials_on_escape(self):
        experiment = Mock()
        monitor = Mock()
        win = Mock()
        keys = Mock()
        keys.getKeys.side_effect = [[], [], ['escape']]
        controller = Mock(schedule=[object(), object()], completed_trials=1)
        controller.instructions_frame.return_value = False
        controller.trial_frame.return_value = False
        dialog = Mock(return_value=SimpleNamespace(OK=True))
        psychopy = SimpleNamespace(
            __version__='test',
            data=SimpleNamespace(ExperimentHandler=Mock(return_value=experiment)),
            gui=SimpleNamespace(DlgFromDict=dialog),
            logging=Mock(),
            monitors=SimpleNamespace(Monitor=Mock(return_value=monitor)),
            visual=SimpleNamespace(Window=Mock(return_value=win)),
        )
        with tempfile.TemporaryDirectory() as output:
            with patch.dict(sys.modules, {
                'psychopy': psychopy,
                'psychopy.hardware': SimpleNamespace(keyboard=SimpleNamespace(Keyboard=lambda: keys)),
            }), patch.object(launcher, 'ROOT', Path(output)), patch.object(
                launcher, 'ExperimentController', return_value=controller,
            ):
                launcher.main()
            stem = Path(psychopy.data.ExperimentHandler.call_args.kwargs['dataFileName'])
            self.assertEqual(stem.parent, Path(output) / 'data_behavioral')
        self.assertNotIn('eye_tracker', dialog.call_args.args[0])
        self.assertEqual(psychopy.visual.Window.call_args.kwargs['size'], (1680, 1050))
        monitor.setWidth.assert_called_once_with(47.376)
        monitor.setDistance.assert_called_once_with(60.0)
        experiment.nextEntry.assert_called_once()
        experiment.saveAsWideText.assert_called_once_with(str(stem) + '.csv', delim='auto')
        experiment.saveAsPickle.assert_called_once_with(str(stem))
        controller.close.assert_called_once()
        win.close.assert_called_once()


class SequenceSearchTests(unittest.TestCase):
    def test_pairing_can_replace_first_sd_candidate(self):
        reports = [{'name': name} for name in ('SD1', 'DD1', 'SD2')]
        with patch.object(sampling, 'diagnose_context', side_effect=reports), patch.object(
            sampling, 'compare_contexts',
            side_effect=lambda sd, dd, criteria: {'accepted': (sd['name'], dd['name']) == ('SD2', 'DD1')},
        ):
            _, report = sampling.generate_contexts(
                '001', 123, runtime.ORIENTATIONS, 4, 108, 54, runtime.SEQUENCE_CRITERIA, 2,
            )
        self.assertEqual(report['contexts']['SD']['candidate_draw'], 2)
        self.assertEqual(report['contexts']['DD']['candidate_draw'], 1)
        self.assertEqual(report['compared_pairs'], 2)

    def test_no_matching_pair_respects_the_draw_limit(self):
        with patch.object(sampling, 'diagnose_context', side_effect=[{}, {}, {}, {}]), patch.object(
            sampling, 'compare_contexts', return_value={'accepted': False},
        ) as compare:
            with self.assertRaisesRegex(RuntimeError, 'after 2 draws per context'):
                sampling.generate_contexts(
                    '001', 123, runtime.ORIENTATIONS, 4, 108, 54, runtime.SEQUENCE_CRITERIA, 2,
                )
        self.assertEqual(compare.call_count, 4)


if __name__ == '__main__':
    unittest.main()
