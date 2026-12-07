"""Lab display setup shared by the Coder and Builder entry points."""

import math

LAB_MONITOR = 'testMonitor'
# Samsung S22E450BW native mode and active panel width (excluding bezel).
LAB_SIZE_PX = (1680, 1050)
LAB_WIDTH_CM = 47.376
LAB_DISTANCE_CM = 60.0


def monitor_geometry(info):
    size = (int(info.get('screen_width_px', LAB_SIZE_PX[0])),
            int(info.get('screen_height_px', LAB_SIZE_PX[1])))
    width = float(info.get('monitor_width_cm', LAB_WIDTH_CM))
    distance = float(info.get('viewing_distance_cm', LAB_DISTANCE_CM))
    if not all(480 <= value <= 10000 for value in size):
        raise ValueError('Screen dimensions must be between 480 and 10000 pixels.')
    if not all(10 <= value <= 300 for value in (width, distance)):
        raise ValueError('Monitor width and viewing distance must be between 10 and 300 cm.')
    return size, width, distance


def apply_monitor_geometry(monitor, size, width, distance):
    # Keep session settings in memory. Other experiments may use the same profile.
    monitor.setSizePix(size)
    monitor.setWidth(width)
    monitor.setDistance(distance)


def configure_display(win, info):
    from psychopy import logging

    requested, width, distance = monitor_geometry(info)
    actual = tuple(int(value) for value in win.size)
    framebuffer = tuple(int(value) for value in win.frameBufferSize)
    fullscreen = bool(win._isFullScr)
    eyelink = info.get('eye_tracker', 'dummy') == 'eyelink'
    if eyelink and (not fullscreen or actual != requested or framebuffer != requested):
        raise RuntimeError(
            f'EyeLink requires a fullscreen {requested[0]} × {requested[1]} display. '
            f'PsychoPy reported window {actual} and framebuffer {framebuffer}. '
            'Set the operating-system display mode to the lab resolution and restart.'
        )
    if fullscreen and (actual != requested or framebuffer != requested):
        logging.warning(f'Display geometry differs from the lab setting: window {actual}, framebuffer {framebuffer}.')
    # Builder may have instantiated its window using the on-disk monitor profile.
    calibrated_size = actual if fullscreen else requested
    apply_monitor_geometry(win.monitor, calibrated_size, width, distance)
    win.scrWidthCM, win.scrDistCM, win.scrWidthPIX = width, distance, calibrated_size[0]

    measured = win.getActualFrameRate(nIdentical=20, nMaxFrames=180, nWarmUpFrames=20)
    if measured is None or not math.isfinite(measured) or measured <= 0:
        if eyelink:
            raise RuntimeError('Could not measure a stable refresh rate for EyeLink. Check the display and restart.')
        measured = None
        logging.warning('Refresh measurement unavailable. Using the window frame-period estimate.')
    fallback_period = win.monitorFramePeriod or 1 / 60
    refresh = float(measured) if measured is not None else 1 / fallback_period
    win._monitorFrameRate = float(measured) if measured is not None else None
    win.monitorFramePeriod = 1 / refresh
    win.refreshThreshold = 1.2 / refresh
    info['frameRate'] = refresh
    return {
        'monitor_name': win.monitor.name,
        'monitor_width_cm': width,
        'viewing_distance_cm': distance,
        'requested_screen_size_px': requested,
        'window_size_px': actual,
        'framebuffer_size_px': framebuffer,
        'calibrated_screen_size_px': calibrated_size,
        'fullscreen': fullscreen,
        'screen_index': int(win.screen),
        'measured_refresh_hz': float(measured) if measured is not None else None,
        'effective_refresh_hz': refresh,
        'refresh_source': 'measured' if measured is not None else 'window_estimate',
    }
