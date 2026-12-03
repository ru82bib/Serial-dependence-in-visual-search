"""EyeLink/ioHub acquisition with Raiden-style native calibration."""

import json
import math
import re
import secrets
import shutil
from pathlib import Path

EYELINK_DEVICE = 'eyetracker.hw.sr_research.eyelink.EyeTracker'
EYELINK_IP = '100.1.1.1'
EYELINK_MODEL = 'EYELINK 1000 DESKTOP'
SAMPLING_RATE = 500
CALIBRATION_WINDOW_UNITS = 'height'
TRACK_EYES = 'RIGHT_EYE'
FIXATION_HOLD_SECONDS = 0.200
FIXATION_RADIUS_DEG = 3.0
FIXATION_TIMEOUT_SECONDS = 15.0
MAX_FIXATION_SAMPLE_AGE_SECONDS = 0.100
MAX_FIXATION_SAMPLE_GAP_SECONDS = 0.050


class EyeLinkSession:
    def __init__(self, win, info, data_path):
        from psychopy.tools.monitorunittools import pix2deg

        self.win = win
        self.gaze_degrees_per_height = float(pix2deg(win.frameBufferSize[1], win.monitor))
        self.participant = str(info['participant'])
        self.device_path = str(info.get('eyelink_device_path', EYELINK_DEVICE)).strip()
        if self.device_path in ('', 'eyetracker.eyelink.EyeTracker'):
            self.device_path = EYELINK_DEVICE
        info['eyelink_device_path'] = self.device_path
        self.ip = str(info.get('eyelink_ip', EYELINK_IP)).strip()
        self.directory = Path(str(data_path) + '_eyelink').resolve()
        self.source_dirs = (self.directory, Path.cwd(), Path(__file__).resolve().parent)
        name = str(info.get('edf_filename', '')).strip().upper()
        if name and not re.fullmatch(r'[A-Z0-9]{1,8}', name):
            raise ValueError('EDF name must contain 1–8 ASCII letters or numbers.')
        self.edf_name = name or 'Y' + secrets.token_hex(4).upper()[:7]
        for extension in ('.EDF', '.edf'):
            filename = self.edf_name + extension
            if (any((directory / filename).exists() for directory in self.source_dirs)
                    or any(self.directory.parent.glob(f'*_eyelink/{filename}'))):
                raise ValueError('This EDF filename already exists. Choose a new name or leave it blank.')
        self.edf_path = self.directory / (self.edf_name + '.EDF')
        self.datastore = self.directory / 'eyelink'
        self.io = None
        self.tracker = None
        self.recording = False
        self.pending = []
        info['edf_filename'] = self.edf_name

    def metadata(self):
        return {
            'mode': 'eyelink', 'model': EYELINK_MODEL, 'sampling_hz': SAMPLING_RATE,
            'eye': TRACK_EYES, 'device_path': self.device_path, 'host_ip': self.ip,
            'edf_filename': self.edf_name, 'output_directory': self.directory.name,
            'iohub_gaze_units': CALIBRATION_WINDOW_UNITS,
            'iohub_gaze_degrees_per_height': self.gaze_degrees_per_height,
            'calibration': 'nine points after both practice blocks, with operator-initiated recalibration during main',
            'recording_scope': 'main trials and main-block breaks',
            'fixation_control': {
                'scope': 'main trials, after the scheduled fixation',
                'hold_seconds': FIXATION_HOLD_SECONDS, 'radius_deg': FIXATION_RADIUS_DEG,
                'timeout_seconds': FIXATION_TIMEOUT_SECONDS,
                'recovery': 'R recalibrates and retries the same trial; Escape stops from the recovery screen',
                'max_sample_age_seconds': MAX_FIXATION_SAMPLE_AGE_SECONDS,
                'max_sample_gap_seconds': MAX_FIXATION_SAMPLE_GAP_SECONDS,
            },
            'iohub_marker_clock': 'PsychoPy core monotonic clock',
        }

    def connect(self):
        from psychopy.iohub import launchHubServer

        self.directory.mkdir(parents=True)
        config = {
            self.device_path: {
                'name': 'tracker',
                'model_name': EYELINK_MODEL,
                'simulation_mode': False,
                'enable_interface_without_connection': False,
                'network_settings': self.ip,
                'default_native_data_file_name': self.edf_name,
                'runtime_settings': {
                    'sampling_rate': str(SAMPLING_RATE),
                    'track_eyes': TRACK_EYES,
                    'sample_filtering': {
                        'FILTER_FILE': 'FILTER_LEVEL_OFF', 'FILTER_ONLINE': 'FILTER_LEVEL_OFF',
                    },
                    'vog_settings': {
                        'pupil_measure_types': 'PUPIL_AREA',
                        'tracking_mode': 'PUPIL_CR_TRACKING',
                        'pupil_center_algorithm': 'ELLIPSE_FIT',
                    },
                },
            },
            'Keyboard': {'use_keymap': 'psychopy'},
        }
        # ioHub inherits its display coordinates from the experiment window.
        self.win.units = CALIBRATION_WINDOW_UNITS
        self.io = launchHubServer(
            window=self.win, experiment_code='dimension_weighting',
            session_code=self.participant, datastore_name=str(self.datastore), **config,
        )
        self.tracker = self.io.getDevice('tracker')
        if self.tracker is None:
            raise RuntimeError('EyeLink device was not created. Check the PsychoPy SR Research ioHub plugin and device path.')
        settings = self.tracker.getConfiguration()
        if (settings.get('simulation_mode') or settings.get('enable_interface_without_connection')
                or not self.tracker.isConnected()):
            raise RuntimeError('EyeLink is disconnected or simulated. Check the host and network settings.')
        self.tracker.sendCommand('setLocalResultsDir', [str(self.directory)])
        self.send('EYELINK_IOHUB_CONNECTED')

    def calibrate(self):
        from psychopy import event, visual
        from psychopy.hardware.eyetracker import EyetrackerCalibration

        self.stop_recording()
        # Inherit the window units for both objects, as in Raiden.
        target = visual.TargetStim(
            self.win, name='calibrationTarget', radius=0.01, fillColor='',
            borderColor='black', lineWidth=2.0, innerRadius=0.0035,
            innerFillColor='green', innerBorderColor='black', innerLineWidth=2.0,
            colorSpace='rgb', units=None,
        )
        calibration = EyetrackerCalibration(
            self.win, self.tracker, target, units=None, colorSpace='rgb',
            progressMode='time', targetDur=1.5, expandScale=1.5,
            targetLayout='NINE_POINTS', randomisePos=True, textColor='white',
            movementAnimation=True, targetDelay=1.0,
        )
        self.send('CALIBRATION_START')
        try:
            result = calibration.run()
        finally:
            event.clearEvents()
            self.win.mouseVisible = False
        outcome = getattr(calibration, 'last', None)
        if outcome is None:
            outcome = result
        result_code, status_code = outcome, None
        if isinstance(outcome, dict):
            result_code = outcome.get('result')
            status = re.search(r'calibration_result:\s*(-?\d+)', str(outcome.get('message', '')))
            status_code = int(status.group(1)) if status else None
        if result_code in (27, 'ABORTED_BY_USER') or status_code == 27:
            self.send('CALIBRATION_CANCELLED')
            raise RuntimeError('EyeLink setup was cancelled.')
        # SR Research ioHub can return result=1000 alongside a successful
        # calibration_result: 0. Prefer the explicit status when present.
        success = (status_code == 0 if status_code is not None else
                   result_code is True or (result_code is not False and result_code in (0, 200, 'OK_RESULT')))
        if not success:
            self.send('CALIBRATION_FAILED')
            raise RuntimeError(f'EyeLink calibration did not complete successfully: {outcome!r}')
        self.send('CALIBRATION_END')
        self.start_recording()

    def start_recording(self):
        if self.recording:
            return
        self.tracker.setRecordingState(True)
        if not self.tracker.isRecordingEnabled():
            raise RuntimeError('EyeLink recording did not start.')
        self.recording = True
        self.send('RECORDING_START')

    def fresh_gaze(self):
        """Return a recent ioHub sample time and gaze in display degrees."""
        from psychopy import core

        sample = self.tracker.getLastSample()
        try:
            if hasattr(sample, 'time'):
                stamp = float(sample.time)
            elif isinstance(sample, dict):
                stamp = float(sample['time'])
            else:
                stamp = float(sample[7])
            if not -.010 <= core.getTime() - stamp <= MAX_FIXATION_SAMPLE_AGE_SECONDS:
                return None
            gaze = self.tracker.getLastGazePosition()
            x, y = float(gaze[0]), float(gaze[1])
        except (TypeError, ValueError, IndexError, KeyError):
            return None
        if math.isfinite(x) and math.isfinite(y):
            return stamp, x * self.gaze_degrees_per_height, y * self.gaze_degrees_per_height
        return None

    def queue(self, text, time_sec):
        self.pending.append((text, time_sec))

    def flush(self):
        pending, self.pending = self.pending, []
        for text, timestamp in pending:
            self.send(text, timestamp)

    def send(self, text, time_sec=None):
        self.io.sendMessageEvent(text=text, category='YORU', sec_time=time_sec)
        if self.recording:
            self.tracker.sendMessage(text)

    def stop_recording(self):
        if self.recording:
            try:
                self.flush()
                self.send('RECORDING_STOP')
            finally:
                self.tracker.setRecordingState(False)
                self.recording = False

    def close(self, completed_trials):
        from psychopy import logging

        if self.io is None and not self.directory.is_dir():
            return
        errors = []
        if self.io is not None:
            try:
                self.stop_recording()
            except Exception as error:
                errors.append(f'Stopping EyeLink: {error}')
            try:
                self.io.flushDataStoreFile()
            except Exception as error:
                errors.append(f'Flushing ioHub data: {error}')
            try:
                if self.tracker is not None and self.tracker.isConnected():
                    # Several ioHub releases only wait a few seconds on quit.
                    # An explicit disconnect lets the native EDF transfer finish first.
                    sock = getattr(getattr(self.io, 'udp_client', None), 'sock', None)
                    if sock is None:
                        self.tracker.setConnectionState(False)
                    else:
                        timeout = sock.gettimeout()
                        try:
                            sock.settimeout(300)
                            self.tracker.setConnectionState(False)
                        finally:
                            sock.settimeout(timeout)
            except Exception as error:
                errors.append(f'Closing the EyeLink connection: {error}')
            try:
                self.io.quit()
            except Exception as error:
                errors.append(f'Closing ioHub: {error}')
            finally:
                self.io = None
        try:
            self.collect_edf()
        except OSError as error:
            errors.append(f'Transferring EDF: {error}')
        edf_ok = self.edf_path.is_file() and self.edf_path.stat().st_size > 0
        if not edf_ok:
            errors.append('EDF missing or empty after transfer.')
        hdf5 = self.datastore.with_suffix('.hdf5')
        samples, messages = 0, 0
        try:
            import tables

            with tables.open_file(str(hdf5), 'r') as handle:
                for table in handle.walk_nodes('/', classname='Table'):
                    if 'EyeSampleEvent' in table._v_name:
                        samples += int(table.nrows)
                    elif table._v_name == 'MessageEvent':
                        messages += int(table.nrows)
        except Exception as error:
            errors.append(f'Checking ioHub HDF5: {error}')
        if not samples or not messages:
            errors.append('ioHub HDF5 lacks eye samples or event markers.')
        report = {
            'passed': not errors, 'completed_trials': completed_trials,
            'edf_file': self.edf_path.name, 'hdf5_file': hdf5.name,
            'sample_count': samples, 'message_count': messages, 'errors': errors,
        }
        path = self.directory / 'acquisition_report.json'
        path.write_text(json.dumps(report, indent=2), encoding='utf-8')
        if errors:
            logging.error(f'EyeLink acquisition needs attention. See {path}')
            print(f'EyeLink acquisition needs attention. See {path}', flush=True)

    def collect_edf(self):
        if self.edf_path.is_file() and self.edf_path.stat().st_size:
            return
        for directory in self.source_dirs:
            for extension in ('.EDF', '.edf'):
                path = directory / (self.edf_name + extension)
                if path == self.edf_path or not path.is_file() or not path.stat().st_size:
                    continue
                if directory == self.directory:
                    # Preserve the native filename, including case on case-insensitive volumes.
                    self.edf_path = path
                else:
                    shutil.move(str(path), str(self.edf_path))
                return
