"""Headless regressions for display timing, response events and EyeLink output."""

from collections import Counter
from contextlib import ExitStack
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import dimension_weighting_runtime as runtime
from dimension_weighting_runtime import build_session_schedule
from dimension_weighting_eyelink import EyeLinkSession


class SimulatedWindow:
    def __init__(self, hz=120):
        self.refresh = hz
        self.monitorFramePeriod = 1 / 60
        self.size = self.frameBufferSize = (1024, 768)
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

    def mouse_event(self, pressed):
        self.handlers['on_mouse_press' if pressed else 'on_mouse_release'](0, 0, 1, None)


class SimulatedMouse:
    def __init__(self, **kwargs):
        self.xy = (0, 1)

    def getPos(self):
        return self.xy

    def getPressed(self):
        return [False, False, False]

    def setVisible(self, visible):
        self.visible = visible


class SimulatedStimulus:
    def __init__(self, win, **kwargs):
        pass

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
            event=SimpleNamespace(Mouse=SimulatedMouse, LEFT=1),
            logging=self.logging,
            visual=SimpleNamespace(ShapeStim=SimulatedStimulus, ImageStim=SimulatedStimulus,
                                   TextStim=SimulatedStimulus),
        )
        units = SimpleNamespace(
            deg2pix=lambda angle, monitor: angle * 20.545,
            pix2deg=lambda pixels, monitor: pixels / 20.545,
        )
        stack.enter_context(patch.dict(sys.modules, {
            'psychopy': self.psychopy, 'psychopy.hardware': SimpleNamespace(keyboard=Mock()),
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

    def confirm_trial(self, controller):
        self.window.mouse_event(True)
        self.window.mouse_event(False)
        for _ in range(100):
            if not controller.trial_frame():
                controller.end_trial()
                return
            self.window.flip()
        self.fail('Confirmed trial did not finish.')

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
                color = runtime.GRAY_RGB if shape == 'diamond' else runtime.RED_RGB
                self.assertEqual(trial['distractor_shape'], shape)
                self.assertEqual(trial['item_shapes'][index], shape)
                self.assertEqual(trial['item_outline_rgb'][index], list(color))
            else:
                self.assertIsNone(trial['distractor_shape'])

        controller.start_instructions()
        self.assertIn('find the triangle', controller.message.text)
        first_main = next(i for i, trial in enumerate(schedule) if not trial['is_practice'])
        controller.index = first_main - 1
        controller.scenes[first_main % 2].prepare(schedule[first_main], first_main)
        controller.begin_trial()
        self.assertEqual(controller.stage, 'main_instructions')
        self.assertIn('find the triangle', controller.message.text)

    def test_search_outline_heights_match_and_leave_clearance(self):
        import math

        import numpy as np
        from PIL import Image

        controller = self.controller()
        plan = json.loads(controller.plan_path.read_text())
        self.assertEqual(plan['outline_height_deg'], 2.0)
        self.assertEqual(plan['outline_size_deg'], 2.0)
        self.assertFalse(plan['rotate_item_outlines'])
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
        controller.start_instructions()
        self.assertTrue(controller.instructions_frame())
        self.window.flip()
        self.assertFalse(controller.instructions_frame())
        self.assertAlmostEqual(self.window.monitorFramePeriod, 1 / 120)
        self.assertAlmostEqual(self.window.refreshThreshold, 1.2 / 120)
        self.assertAlmostEqual(controller.textures['visible_bar_stroke_px'], 2.8763)
        stages, completed = Counter(), Counter()
        switch_trials = []
        for index in range(len(controller.schedule)):
            controller.begin_trial()
            stages[controller.stage] += 1
            for _ in range(800):
                if (index % 11 != 0 and controller.stage == 'response'
                        and 'response_onset' in controller.times):
                    self.window.mouse_event(True)
                    self.window.mouse_event(False)
                if not controller.trial_frame():
                    break
                self.window.flip()
            else:
                self.fail(f'Trial {index + 1} stalled in {controller.stage}')
            controller.end_trial()
            row = self.experiment.row
            completed[row['session_phase']] += 1
            if row['is_practice'] and row['break_before_trial']:
                switch_trials.append(row['trial_number'])
                self.assertGreater(controller.times['instruction_onset'], controller.times['break_onset'])
            self.assertAlmostEqual(row['search_duration_actual'], .8)
            self.assertAlmostEqual(row['blank_duration_actual'], .2)
            self.assertEqual(row['lag1_valid'], row['planned_lag1_valid'])
            self.assertEqual(row['lag1_distractor_difference'], row['planned_lag1_distractor_difference'])
            self.assertEqual(row['lag1_presence_transition'], row['planned_lag1_presence_transition'])
            self.assertEqual(row['lag1_distractor_target_distance_steps'],
                             row['planned_lag1_distractor_target_distance_steps'])
            self.assertEqual(row['acquisition_mode'], 'behavioral')
            self.assertEqual(row['response_timed_out'], index % 11 == 0)
            start, target = row['initial_response_angle'], row['target_orientation']
            offset = (start - target + 90) % 180 - 90
            self.assertGreaterEqual(abs(offset), 20.0)
            self.assertAlmostEqual(row['initial_response_target_offset_deg'], offset)
            self.assertAlmostEqual(row['initial_response_target_separation_deg'], abs(offset))
            self.assertFalse(row['fixation_gate_required'])
            self.assertIsNone(row['fixation_gate_duration_seconds'])
            if row['response_valid']:
                self.assertEqual(row['response_angle'], row['final_displayed_response_angle'])
        self.assertEqual(completed, {'main': 864, 'practice': 26})
        self.assertEqual(stages['main_instructions'], 2)
        self.assertEqual(stages['break'], 7)
        self.assertEqual(switch_trials, [449])
        self.assertEqual(controller.completed_trials, 890)

    def test_planned_main_trials_use_the_balanced_sampler(self):
        schedule, audit = self.schedule
        expected_angles = dict.fromkeys(range(0, 180, 5), 6)
        expected_positions = dict.fromkeys(range(12), 18)
        for context in ('SD', 'DD'):
            main = [trial for trial in schedule
                    if trial['block_context'] == context and not trial['is_practice']]
            for presence in (True, False):
                stratum = [trial for trial in main if trial['distractor_present'] == presence]
                self.assertEqual(Counter(t['target_orientation'] for t in stratum), expected_angles)
                self.assertEqual(Counter(t['target_index'] for t in stratum), expected_positions)
            present = [trial for trial in main if trial['distractor_present']]
            self.assertEqual(Counter(t['distractor_index'] for t in present), expected_positions)
            distances = Counter(t['target_distractor_distance_steps'] for t in present)
            self.assertEqual([distances[i] for i in range(1, 7)], [40, 39, 39, 39, 39, 20])
            self.assertTrue(audit['contexts'][context]['checks']['pa_history_dependence'])
            self.assertTrue(audit['contexts'][context]['checks']['same_trial_orientation_dependence'])
        self.assertTrue(audit['context_comparison']['accepted'])
        self.assertLessEqual(audit['spatial']['max_lag1_proportion_gap'], 0.005)

    def test_fresh_click_before_first_poll_confirms_last_flipped_angle(self):
        controller = self.controller()
        self.to_response(controller)
        original = controller.displayed_angle
        self.assertEqual(original, controller.trial['initial_response_angle'])
        controller.mouse.xy = (1, 0)
        self.assertTrue(controller.trial_frame())
        self.assertNotEqual(controller.response_angle, original)
        self.assertEqual(controller.displayed_angle, original)
        self.window.mouse_event(True)
        self.window.mouse_event(False)
        controller.trial_frame()
        self.assertTrue(controller.response_valid)
        self.assertEqual(controller.response_angle, original)
        self.assertEqual(controller.displayed_angle, original)
        self.assertEqual(controller.confirmation_rt, 0.0)

    def test_held_button_requires_fresh_press_and_deadline_uses_event_time(self):
        for click_rt, valid in ((2.999, True), (3.0, False), (3.001, False)):
            with self.subTest(click_rt=click_rt):
                controller = self.controller()
                self.window.mouse_event(True)
                self.to_response(controller)
                self.window.mouse_event(True)
                self.assertIsNone(controller.pending_click)
                self.window.mouse_event(False)
                onset = controller.times['response_onset']
                self.window.now = onset + click_rt
                self.window.mouse_event(True)
                self.window.mouse_event(False)
                self.window.now = onset + 3.01
                controller.trial_frame()
                self.assertEqual(controller.response_valid, valid)
                self.assertEqual(controller.response_timed_out, not valid)
                if valid:
                    self.assertAlmostEqual(controller.confirmation_rt, click_rt)
                else:
                    self.assertIsNone(controller.confirmation_rt)
                controller.close()

    def test_eyelink_requires_matching_display_pixels_and_refresh(self):
        with patch.object(self.window, 'frameBufferSize', (2048, 1536)):
            with self.assertRaisesRegex(RuntimeError, 'requires a fullscreen'):
                self.controller(eye_tracker='eyelink')
        with patch.object(self.window, 'getActualFrameRate', return_value=None):
            with self.assertRaisesRegex(RuntimeError, 'stable refresh'):
                self.controller(eye_tracker='eyelink')
            self.assertEqual(self.controller().display['refresh_source'], 'window_estimate')

    def test_tracker_hooks_use_flip_time_in_iohub_clock(self):
        tracker = Mock()
        tracker.metadata.return_value = {'mode': 'eyelink'}
        tracker.fresh_gaze.side_effect = lambda: (self.window.now + 10, 0, 0)
        tracker.recording = False
        tracker.calibrate.side_effect = lambda: setattr(tracker, 'recording', True)
        tracker.start_recording.side_effect = lambda: setattr(tracker, 'recording', True)
        tracker.stop_recording.side_effect = lambda: setattr(tracker, 'recording', False)
        with patch.object(runtime, 'EyeLinkSession', return_value=tracker):
            controller = self.controller(eye_tracker='eyelink')
        controller.start_instructions()
        for _ in range(runtime.PRACTICE_TRIALS_PER_BLOCK[0]):
            self.to_response(controller)
            self.confirm_trial(controller)
        tracker.connect.assert_not_called()
        tracker.calibrate.assert_not_called()
        tracker.fresh_gaze.assert_not_called()
        tracker.queue.assert_not_called()
        self.assertFalse(self.experiment.row['fixation_gate_required'])

        self.to_response(controller)
        self.confirm_trial(controller)
        tracker.connect.assert_called_once()
        tracker.calibrate.assert_called_once()
        tracker.queue.assert_any_call('TRIALID 17', controller.times['fixation_onset'] + 10)
        tracker.queue.assert_any_call('FIXATION_GATE_PASSED 17', controller.times['fixation_gate_passed'] + 10)
        tracker.queue.assert_any_call('SEARCH_ONSET 17', controller.times['search_onset'] + 10)
        tracker.queue.assert_any_call('CONFIRMATION 17', controller.confirmation_time + 10)
        tracker.send.assert_any_call('TRIAL_RESULT 0')
        row = self.experiment.row
        self.assertTrue(row['fixation_gate_required'])
        self.assertEqual(row['acquisition_mode'], 'eyelink')
        self.assertAlmostEqual(row['fixation_gate_hold_seconds'], .2)
        self.assertGreaterEqual(row['fixation_gate_duration_seconds'], .2)
        self.assertAlmostEqual(
            row['fixation_gate_onset'] - row['fixation_onset'],
            row['fixation_scheduled_seconds'],
        )
        switch_index = next(i for i, t in enumerate(controller.schedule)
                            if t['practice_trial_number'] == 17)
        controller.index = switch_index - 1
        controller.scenes[switch_index % 2].prepare(controller.schedule[switch_index], switch_index)
        gaze_calls = tracker.fresh_gaze.call_count
        for _ in range(runtime.PRACTICE_TRIALS_PER_BLOCK[1]):
            self.to_response(controller)
            self.assertFalse(tracker.recording)
            self.assertFalse(controller.trial['fixation_gate_required'])
            self.confirm_trial(controller)
        tracker.stop_recording.assert_called_once()
        tracker.start_recording.assert_not_called()
        self.assertEqual(tracker.fresh_gaze.call_count, gaze_calls)
        self.assertFalse(any(call.args[0] == 'TRIALID 449' for call in tracker.queue.call_args_list))

        self.to_response(controller)
        self.assertTrue(tracker.recording)
        self.confirm_trial(controller)
        self.assertEqual(self.experiment.row['experimental_trial_number'], 433)
        self.assertFalse(self.experiment.row['lag1_valid'])
        tracker.start_recording.assert_called_once()
        tracker.calibrate.assert_called_once()
        controller.close()
        tracker.close.assert_called_once_with(28)

    def test_gaze_interruption_resets_the_full_hold(self):
        tracker = Mock()
        tracker.metadata.return_value = {'mode': 'eyelink'}
        with patch.object(runtime, 'EyeLinkSession', return_value=tracker):
            controller = self.controller(eye_tracker='eyelink')
        controller.index = 15
        controller.scenes[0].prepare(controller.schedule[16], 16)
        breaks = (None, (self.window.now + 10, 3.01, 0))
        for break_sample in breaks:
            with self.subTest(break_sample=break_sample):
                controller.index = 15
                controller.begin_trial()
                controller.trial_active = False
                while 'fixation_gate_onset' not in controller.times:
                    controller.trial_frame()
                    self.window.flip()
                start = controller.times['fixation_gate_onset']

                def gaze():
                    now = self.window.now
                    if .099 <= now - start <= .11:
                        return None if break_sample is None else (now + 10, 3.01, 0)
                    return now + 10, 3.0, 0

                tracker.fresh_gaze.side_effect = gaze
                while self.window.now < start + .29:
                    controller.trial_frame()
                    self.window.flip()
                self.assertEqual(controller.stage, 'fixation_gate')
                while 'search_onset' not in controller.times:
                    controller.trial_frame()
                    self.window.flip()
                self.assertGreaterEqual(controller.times['search_onset'] - start, .3)
                self.assertAlmostEqual(controller.fixation_gate_hold, .2)

    def test_fixation_recovery_keeps_retrying_the_same_trial(self):
        tracker = Mock()
        tracker.metadata.return_value = {'mode': 'eyelink'}
        tracker.fresh_gaze.return_value = None
        with patch.object(runtime, 'EyeLinkSession', return_value=tracker):
            controller = self.controller(eye_tracker='eyelink')
        controller.index = 15
        controller.scenes[0].prepare(controller.schedule[16], 16)
        controller.begin_trial()
        first_fixation = None
        for attempt in range(4):
            while controller.stage != 'fixation_recovery':
                controller.trial_frame()
                self.window.flip()
            if first_fixation is None:
                first_fixation = controller.times['fixation_onset']
            self.assertNotIn('search_onset', controller.times)
            self.assertEqual(controller.fixation_gate_retries, attempt)
            self.keys.getKeys.return_value = ['r']
            if attempt < 3:
                controller.trial_frame()
                self.window.flip()
        tracker.fresh_gaze.side_effect = lambda: (self.window.now + 10, 0, 0)
        while 'response_onset' not in controller.times:
            controller.trial_frame()
            self.window.flip()
        self.confirm_trial(controller)
        row = self.experiment.row
        self.assertEqual(row['trial_number'], 17)
        self.assertEqual(row['fixation_gate_retries'], 4)
        self.assertEqual(row['fixation_gate_recalibrations'], 4)
        self.assertGreater(row['fixation_onset'], first_fixation + 60)
        self.assertAlmostEqual(row['fixation_gate_hold_seconds'], .2)
        self.assertEqual(tracker.calibrate.call_count, 5)
        trial_ids = [call for call in tracker.queue.call_args_list if call.args[0] == 'TRIALID 17']
        self.assertEqual(len(trial_ids), 1)

    def test_failed_recalibration_stays_at_recovery_screen(self):
        tracker = Mock()
        tracker.metadata.return_value = {'mode': 'eyelink'}
        tracker.fresh_gaze.return_value = None
        tracker.calibrate.side_effect = [True, RuntimeError('failed'), True]
        with patch.object(runtime, 'EyeLinkSession', return_value=tracker):
            controller = self.controller(eye_tracker='eyelink')
        controller.index = 15
        controller.scenes[0].prepare(controller.schedule[16], 16)
        controller.begin_trial()
        while controller.stage != 'fixation_recovery':
            controller.trial_frame()
            self.window.flip()
        self.keys.getKeys.return_value = [SimpleNamespace(name='r')]
        self.assertTrue(controller.trial_frame())
        self.window.flip()
        self.assertEqual(controller.stage, 'fixation_recovery')
        self.assertIn('Calibration could not finish', controller.message.text)
        self.assertEqual(controller.fixation_gate_retries, 0)
        self.assertTrue(controller.trial_frame())
        self.window.flip()
        self.assertTrue(controller.trial_frame())
        self.assertEqual(controller.stage, 'fixation')
        self.assertEqual(controller.fixation_gate_retries, 1)
        self.assertEqual(controller.fixation_gate_recalibrations, 1)
        tracker.connect.assert_called_once()

    def test_cancelled_recalibration_keeps_the_same_trial_paused(self):
        tracker = Mock()
        tracker.metadata.return_value = {'mode': 'eyelink'}
        tracker.calibrate.side_effect = [None, RuntimeError('EyeLink setup was cancelled.')]
        tracker.fresh_gaze.return_value = None
        with patch.object(runtime, 'EyeLinkSession', return_value=tracker):
            controller = self.controller(eye_tracker='eyelink')
        controller.index = 15
        controller.scenes[0].prepare(controller.schedule[16], 16)
        controller.begin_trial()
        while controller.stage != 'fixation_recovery':
            controller.trial_frame()
            self.window.flip()
        self.keys.getKeys.return_value = ['space']
        self.assertTrue(controller.trial_frame())
        self.assertEqual(controller.stage, 'fixation_recovery')
        tracker.calibrate.assert_called_once()
        self.keys.getKeys.return_value = [SimpleNamespace(name='r')]
        self.assertTrue(controller.trial_frame())
        self.window.flip()
        self.assertEqual(controller.stage, 'fixation_recovery')
        self.assertEqual(controller.trial['trial_number'], 17)
        self.assertEqual(controller.fixation_gate_retries, 0)
        self.assertEqual(controller.fixation_gate_recalibrations, 0)
        tracker.calibrate.assert_called_with()
        tracker.connect.assert_called_once()
        trial_ids = [call for call in tracker.queue.call_args_list if call.args[0] == 'TRIALID 17']
        self.assertEqual(len(trial_ids), 1)


class EyeLinkTests(unittest.TestCase):
    def test_native_calibration_cancellation_leaves_recording_paused(self):
        with tempfile.TemporaryDirectory() as output:
            session = EyeLinkSession(Mock(), {'participant': '001'}, Path(output) / 'session')
            session.tracker = Mock()
            session.io = Mock()
            session.recording = True
            calibration = Mock(last=None)
            psychopy = SimpleNamespace(
                event=SimpleNamespace(waitKeys=Mock(return_value=['space']), clearEvents=Mock()),
                hardware=SimpleNamespace(eyetracker=SimpleNamespace(
                    EyetrackerCalibration=Mock(return_value=calibration),
                )),
                visual=SimpleNamespace(TextStim=Mock(), TargetStim=Mock()),
            )
            with patch.dict(sys.modules, {'psychopy': psychopy}):
                for native_abort in ({'result': 27}, {'message': 'calibration_result: 27'}, 27):
                    with self.subTest(native_abort=native_abort):
                        session.recording = True
                        session.tracker.setRecordingState.reset_mock()
                        calibration.run.side_effect = [native_abort]
                        with self.assertRaisesRegex(RuntimeError, 'setup was cancelled'):
                            session.calibrate()
                        self.assertFalse(session.recording)
                        session.tracker.setRecordingState.assert_called_once_with(False)
                        psychopy.event.waitKeys.assert_called_with(keyList=['space'])
                session.io.sendMessageEvent.assert_any_call(
                    text='CALIBRATION_CANCELLED', category='YORU', sec_time=None,
                )

    def test_fresh_gaze_rejects_stale_and_missing_samples(self):
        device = Mock()
        device.getLastGazePosition.return_value = (1, -.5)
        session = EyeLinkSession.__new__(EyeLinkSession)
        session.tracker = device
        with patch.dict(sys.modules, {'psychopy': SimpleNamespace(core=SimpleNamespace(getTime=lambda: 10.))}):
            device.getLastSample.return_value = [0] * 7 + [9.95]
            self.assertEqual(session.fresh_gaze(), (9.95, 1, -.5))
            for sample in ({'time': 9.89}, None):
                device.getLastSample.return_value = sample
                self.assertIsNone(session.fresh_gaze())
            device.getLastSample.return_value = SimpleNamespace(time=9.95)
            device.getLastGazePosition.return_value = (float('nan'), 0)
            self.assertIsNone(session.fresh_gaze())

    def test_acquisition_contract_and_cleanup(self):
        with tempfile.TemporaryDirectory() as output:
            window = Mock()
            info = {'participant': '001', 'edf_filename': 'YTEST001'}
            session = EyeLinkSession(window, info, Path(output) / 'session')
            device = Mock()
            device.getConfiguration.return_value = {'simulation_mode': False}
            io = Mock()
            io.getDevice.return_value = device
            launch = Mock(return_value=io)
            calibration = Mock()
            calibration.run.return_value = None
            event = SimpleNamespace(waitKeys=Mock(return_value=['space']), clearEvents=Mock())
            hardware = SimpleNamespace(eyetracker=SimpleNamespace(EyetrackerCalibration=Mock(return_value=calibration)))
            logging = Mock()
            modules = {
                'psychopy.iohub': SimpleNamespace(launchHubServer=launch),
                'psychopy': SimpleNamespace(event=event, hardware=hardware,
                                            visual=SimpleNamespace(TextStim=Mock(), TargetStim=Mock()),
                                            logging=logging),
            }
            hdf = Mock()
            hdf.__enter__ = Mock(return_value=hdf)
            hdf.__exit__ = Mock(return_value=False)
            hdf.walk_nodes.return_value = [SimpleNamespace(_v_name='MonocularEyeSampleEvent', nrows=1000),
                                          SimpleNamespace(_v_name='MessageEvent', nrows=10)]
            modules['tables'] = SimpleNamespace(open_file=Mock(return_value=hdf))
            with patch.dict(sys.modules, modules):
                session.connect()
                settings = launch.call_args.kwargs['eyetracker.eyelink.EyeTracker']
                self.assertEqual(settings['network_settings'], '100.1.1.1')
                self.assertFalse(settings['simulation_mode'])
                self.assertEqual(settings['runtime_settings']['sampling_rate'], 1000)
                self.assertEqual(settings['runtime_settings']['track_eyes'], 'RIGHT_EYE')
                device.sendCommand.assert_called_once_with('setLocalResultsDir', [str(session.directory)])
                session.calibrate()
                self.assertEqual(hardware.eyetracker.EyetrackerCalibration.call_args.kwargs['targetLayout'],
                                 'NINE_POINTS')
                session.queue('SEARCH_ONSET 42', 123.45)
                session.flush()
                io.sendMessageEvent.assert_any_call(text='SEARCH_ONSET 42', category='YORU', sec_time=123.45)
                device.sendMessage.assert_any_call('SEARCH_ONSET 42')
                device.setConnectionState.side_effect = lambda enabled: session.edf_path.write_bytes(b'fake EDF')
                io.quit.side_effect = lambda: device.setConnectionState.assert_called_once_with(False)
                session.close(42)
                io.quit.assert_called_once()
                device.setRecordingState.assert_called_with(False)
                device.setConnectionState.assert_called_once_with(False)
                report = json.loads((session.directory / 'acquisition_report.json').read_text())
                self.assertTrue(report['passed'])
                self.assertEqual(report['completed_trials'], 42)


if __name__ == '__main__':
    unittest.main()
