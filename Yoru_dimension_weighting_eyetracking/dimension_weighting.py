#!/usr/bin/env python3
"""PsychoPy Coder launcher for the Yoru dimension-weighting experiment."""

from datetime import datetime
from pathlib import Path
import sys

from dimension_weighting_display import (
    LAB_DISTANCE_CM, LAB_MONITOR, LAB_SIZE_PX, LAB_WIDTH_CM,
    apply_monitor_geometry, monitor_geometry,
)
from dimension_weighting_eyelink import CALIBRATION_WINDOW_UNITS, EYELINK_DEVICE, EYELINK_IP
from dimension_weighting_runtime import BACKGROUND_RGB, ExperimentController, participant_number

ROOT = Path(__file__).resolve().parent


def get_info(gui):
    info = {
        'participant': '001', 'seed': '', 'age': '', 'gender': '', 'handness': '',
        'eye_tracker': ['dummy', 'eyelink'],
        'fullscreen': '--pilot' not in sys.argv,
        'screen_index': 0, 'monitor_name': LAB_MONITOR,
        'screen_width_px': LAB_SIZE_PX[0], 'screen_height_px': LAB_SIZE_PX[1],
        'monitor_width_cm': LAB_WIDTH_CM, 'viewing_distance_cm': LAB_DISTANCE_CM,
        'eyelink_ip': EYELINK_IP, 'eyelink_device_path': EYELINK_DEVICE, 'edf_filename': '',
    }
    dialog = gui.DlgFromDict(info, title='Yoru dimension weighting', sortKeys=False)
    if not dialog.OK:
        return None
    info['participant'] = str(info['participant']).strip()
    participant_number(info['participant'])
    if str(info['seed']).strip():
        int(info['seed'])
    screen = int(info['screen_index'])
    if screen < 0:
        raise ValueError('Screen index starts at zero.')
    info['screen_index'] = screen
    monitor_geometry(info)
    return info


def main():
    import psychopy
    from psychopy import data, gui, logging, monitors, plugins, visual
    from psychopy.hardware import keyboard

    plugins.activatePlugins()
    info = get_info(gui)
    if info is None:
        return
    info['date'] = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    info['psychopyVersion'] = psychopy.__version__
    stem = ROOT / 'data' / f"{info['participant']}_dimension_weighting_{info['date']}"
    stem.parent.mkdir(parents=True, exist_ok=True)
    exp = data.ExperimentHandler(
        name='dimension_weighting', extraInfo=info, originPath=str(Path(__file__).resolve()),
        savePickle=True, saveWideText=True, dataFileName=str(stem),
    )
    log_file = logging.LogFile(str(stem) + '.log', level=logging.EXP)
    logging.console.setLevel(logging.WARNING)
    win = controller = None
    try:
        display_size, width, distance = monitor_geometry(info)
        monitor = monitors.Monitor(info['monitor_name'])
        apply_monitor_geometry(monitor, display_size, width, distance)
        win = visual.Window(
            size=display_size, fullscr=info['fullscreen'], screen=info['screen_index'],
            monitor=monitor, winType='pyglet', units=CALIBRATION_WINDOW_UNITS, color=BACKGROUND_RGB,
            colorSpace='rgb', allowGUI=False, waitBlanking=True, useFBO=True, checkTiming=False,
        )
        keys = keyboard.Keyboard()
        controller = ExperimentController(win, info, exp, ROOT, keyboard_device=keys)

        def show_frames(frame):
            while True:
                if keys.getKeys(keyList=['escape'], waitRelease=False):
                    raise KeyboardInterrupt
                if not frame():
                    return
                win.flip()

        controller.start_instructions()
        show_frames(controller.instructions_frame)
        for _ in controller.schedule:
            controller.begin_trial()
            show_frames(controller.trial_frame)
            controller.end_trial()
            exp.nextEntry()
        controller.start_end()
        show_frames(controller.end_frame)
    except KeyboardInterrupt:
        logging.warning('Experiment stopped by Escape.')
    finally:
        try:
            if controller is not None and controller.completed_trials:
                exp.saveAsWideText(str(stem) + '.csv', delim='auto')
                exp.saveAsPickle(str(stem))
            exp.abort()
        finally:
            try:
                if controller is not None:
                    controller.close()
            finally:
                try:
                    logging.flush()
                finally:
                    if win is not None:
                        win.close()


if __name__ == '__main__':
    main()
