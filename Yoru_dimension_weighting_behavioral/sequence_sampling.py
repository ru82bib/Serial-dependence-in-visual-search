"""Presample independent balanced orientation pools and screen sequences.

No orientation is derived from an intertrial difference. Complete candidates
are rejected on stimulus-only criteria before a participant sees any trials.
Acceptance limits quantify approximate coverage, not proof of independence.
"""
from collections import Counter
from functools import lru_cache
import math
import random

HISTORY_BIN_EDGES = (-90, -60, -30, 0, 30, 60, 90)
ABSOLUTE_CHANGE_GROUPS = ('0-25', '30-55', '60-90')
ABSOLUTE_CHANGE_WEIGHTS = (11 / 36, 12 / 36, 13 / 36)


def wrap180(angle):
    return (angle + 90) % 180 - 90


def histogram(values):
    counts = [0] * 6
    for value in values:
        counts[int((value + 90) // 30)] += 1
    return counts


def absolute_change_metrics(values):
    """Shortest physical changes; account for the unique 0/90 endpoints.

    Grouped absolute magnitudes have 11, 12 and 13 signed grid levels, so
    their uniform-sampling expectations are not exactly one third each.
    """
    magnitudes = Counter(abs(value) for value in values)
    counts = [sum(count for angle, count in magnitudes.items() if low <= angle < high)
              for low, high in ((0, 30), (30, 60), (60, math.inf))]
    expected = [len(values) * weight for weight in ABSOLUTE_CHANGE_WEIGHTS]
    deviations = [abs(n - e) / e if e else 1.0 for n, e in zip(counts, expected)]
    return {
        'groups_deg': list(ABSOLUTE_CHANGE_GROUPS),
        'counts': counts, 'uniform_signed_grid_expected_counts': expected,
        'uniform_signed_grid_weights': list(ABSOLUTE_CHANGE_WEIGHTS),
        'max_relative_deviation': max(deviations),
        'magnitude_counts': {str(a): magnitudes[a] for a in range(0, 95, 5)},
    }


def correlation(x, y):
    n = len(x)
    if n < 2:
        return 1.0
    sx, sy = sum(x), sum(y)
    vx = sum(a * a for a in x) - sx * sx / n
    vy = sum(a * a for a in y) - sy * sy / n
    if vx <= 1e-12 or vy <= 1e-12:
        return 1.0
    return (sum(a * b for a, b in zip(x, y)) - sx * sy / n) / math.sqrt(vx * vy)


@lru_cache(maxsize=180)
def angle_features(angle):
    return tuple(fn(math.radians(multiplier * angle))
                 for multiplier in (2, 4) for fn in (math.sin, math.cos))


def dependence_metrics(target, distractor):
    # Raw correlation plus circular features avoids relying on the -90/90 seam.
    target_features = zip(*(angle_features(value) for value in target))
    distractor_features = tuple(zip(*(angle_features(value) for value in distractor)))
    circular = max((abs(correlation(x, y))
                    for x in target_features for y in distractor_features), default=1.0)
    joint = [[0] * 6 for _ in range(6)]
    for x, y in zip(target, distractor):
        joint[int((x + 90) // 30)][int((y + 90) // 30)] += 1
    rows = [sum(row) for row in joint]
    columns = [sum(joint[i][j] for i in range(6)) for j in range(6)]
    n = len(target)
    chi2 = 0.0
    for i in range(6):
        for j in range(6):
            expected = rows[i] * columns[j] / n if n else 0
            if expected:
                chi2 += (joint[i][j] - expected) ** 2 / expected
    v = math.sqrt(chi2 / (n * 5)) if n else 1.0
    return {
        'pearson_r': correlation(target, distractor),
        'max_abs_circular_feature_r': circular,
        'six_bin_cramers_v': v,
        'joint_six_bin_counts': joint,
    }


def coverage_deviation(counts):
    expected = sum(counts) / len(counts)
    return max(abs(count - expected) / expected for count in counts) if expected else 1.0


def passes_dependence(metrics, criteria, prefix='max_'):
    return (
        abs(metrics['pearson_r']) <= criteria[prefix + 'abs_pearson_r']
        and metrics['max_abs_circular_feature_r'] <= criteria[prefix + 'abs_circular_feature_r']
        and metrics['six_bin_cramers_v'] <= criteria[prefix + 'cramers_v']
    )


def diagnose_context(blocks, orientations, criteria, *, accepted_only=False):
    target_by_presence = {True: [], False: []}
    distractors = []
    history_t, history_d, paired_t, absent_t = [], [], [], []
    pa_t, pa_d, pp_t, pp_d, pp_current = [], [], [], [], []
    same_differences = []
    transitions = dict.fromkeys(('PP', 'PA', 'AP', 'AA'), 0)
    block_counts_ok = True
    for block in blocks:
        t, d, flags = block['targets'], block['distractors'], block['flags']
        block_counts_ok &= len(t) == block['trials_per_block'] == len(d) == len(flags)
        block_counts_ok &= sum(flags) == block['present_per_block']
        block_counts_ok &= all((value is not None) == flag for value, flag in zip(d, flags))
        if accepted_only and not block_counts_ok:
            return None
        for target, distractor, present in zip(t, d, flags):
            target_by_presence[present].append(target)
            if distractor is not None:
                distractors.append(distractor)
                same_differences.append(wrap180(distractor - target))
        for i in range(1, len(t)):
            delta_t = wrap180(t[i - 1] - t[i])
            history_t.append(delta_t)
            transitions[('P' if flags[i - 1] else 'A') + ('P' if flags[i] else 'A')] += 1
            if flags[i - 1]:
                delta_d = wrap180(d[i - 1] - t[i])
                history_d.append(delta_d)
                paired_t.append(delta_t)
                if flags[i]:
                    pp_t.append(delta_t)
                    pp_d.append(delta_d)
                    pp_current.append(wrap180(d[i] - t[i]))
                else:
                    pa_t.append(delta_t)
                    pa_d.append(delta_d)
            else:
                absent_t.append(delta_t)

    histograms = {
        'target_history': histogram(history_t),
        'distractor_history': histogram(history_d),
        'target_history_previous_present': histogram(paired_t),
        'target_history_previous_absent': histogram(absent_t),
    }
    deviations = {name: coverage_deviation(counts) for name, counts in histograms.items()}
    pa_histograms = {'target_history': histogram(pa_t), 'distractor_history': histogram(pa_d)}
    pa_deviations = {name: coverage_deviation(counts) for name, counts in pa_histograms.items()}
    same_histogram = histogram(same_differences)
    same_deviation = coverage_deviation(same_histogram)
    transition_deviation = coverage_deviation(list(transitions.values()))
    present_targets = Counter(target_by_presence[True])
    absent_targets = Counter(target_by_presence[False])
    target_counts, distractor_counts = present_targets + absent_targets, Counter(distractors)
    expected_angles = set(orientations)
    checks = {
        'block_counts': bool(block_counts_ok),
        'absolute_orientations_exact': all(
            set(pool) == expected_angles and len(set(pool.values())) == 1
            for pool in (target_counts, distractor_counts)
        ),
        'target_orientations_by_presence_exact': all(
            set(pool) == expected_angles and len(set(pool.values())) == 1
            for pool in (present_targets, absent_targets)
        ),
        'six_bin_coverage': max(deviations.values()) <= criteria['max_history_bin_relative_deviation'],
        'presence_transitions': transition_deviation <= criteria['max_transition_relative_deviation'],
        'pa_six_bin_coverage': max(pa_deviations.values()) <= criteria['max_pa_bin_relative_deviation'],
        'same_trial_six_bin_coverage': same_deviation <= criteria['max_same_trial_bin_relative_deviation'],
    }
    if accepted_only and not all(checks.values()):
        return None
    absolute_change = absolute_change_metrics(history_d)
    checks['small_medium_large_changes'] = (
        absolute_change['max_relative_deviation'] <= criteria['max_absolute_change_relative_deviation']
    )
    if accepted_only and not checks['small_medium_large_changes']:
        return None

    dependence = dependence_metrics(paired_t, history_d)
    checks.update({
        'raw_history_correlation': abs(dependence['pearson_r']) <= criteria['max_abs_pearson_r'],
        'circular_history_correlations': dependence['max_abs_circular_feature_r'] <= criteria['max_abs_circular_feature_r'],
        'joint_history_distribution': dependence['six_bin_cramers_v'] <= criteria['max_cramers_v'],
    })
    if accepted_only and not all(checks.values()):
        return None
    same_dependence = dependence_metrics(
        [wrap180(angle) for angle in target_by_presence[True]],
        [wrap180(angle) for angle in distractors],
    )
    checks['same_trial_orientation_dependence'] = passes_dependence(same_dependence, criteria)
    if accepted_only and not checks['same_trial_orientation_dependence']:
        return None
    pa_dependence = dependence_metrics(pa_t, pa_d)
    checks['pa_history_dependence'] = passes_dependence(pa_dependence, criteria, 'max_stratum_')
    if accepted_only and not checks['pa_history_dependence']:
        return None
    pp_dependence = {
        'same_trial_vs_target_history': dependence_metrics(pp_current, pp_t),
        'same_trial_vs_distractor_history': dependence_metrics(pp_current, pp_d),
    }
    checks['pp_same_trial_vs_history_dependence'] = all(
        passes_dependence(metrics, criteria, 'max_stratum_') for metrics in pp_dependence.values()
    )
    if accepted_only and not checks['pp_same_trial_vs_history_dependence']:
        return None
    return {
        'accepted': all(checks.values()), 'checks': checks,
        'target_orientation_counts': {str(a): target_counts[a] for a in orientations},
        'target_orientation_counts_by_presence': {
            'present': {str(a): present_targets[a] for a in orientations},
            'absent': {str(a): absent_targets[a] for a in orientations},
        },
        'distractor_orientation_counts': {str(a): distractor_counts[a] for a in orientations},
        'eligible_transitions': len(history_t),
        'eligible_previous_present': len(history_d),
        'eligible_previous_absent': len(absent_t),
        'histograms': histograms, 'max_bin_relative_deviations': deviations,
        'absolute_distractor_history_changes': absolute_change,
        'presence_transition_counts': transitions,
        'transition_max_relative_deviation': transition_deviation,
        'dependence': dependence,
        'present_to_absent': {
            'eligible': len(pa_d), 'histograms': pa_histograms,
            'max_bin_relative_deviations': pa_deviations, 'dependence': pa_dependence,
        },
        'same_trial': {
            'eligible': len(same_differences), 'signed_difference_histogram': same_histogram,
            'max_bin_relative_deviation': same_deviation,
            'absolute_orientation_dependence': same_dependence,
        },
        'present_to_present': {'eligible': len(pp_d), 'dependence': pp_dependence},
        'signed_5_degree_counts': {
            'target_history': {str(a): history_t.count(a) for a in range(-90, 90, 5)},
            'distractor_history': {str(a): history_d.count(a) for a in range(-90, 90, 5)},
        },
    }


def relative_bin_gap(first, second, weights):
    total_first, total_second = sum(first), sum(second)
    if not total_first or not total_second:
        return 1.0
    return max(abs(a / total_first - b / total_second) / weight
               for a, b, weight in zip(first, second, weights))


def compare_contexts(first, second, criteria):
    uniform = (1 / 6,) * 6
    distances = {
        key: relative_bin_gap(first['histograms'][key], second['histograms'][key], uniform)
        for key in first['histograms']
    }
    distances['presence_transitions'] = relative_bin_gap(
        list(first['presence_transition_counts'].values()),
        list(second['presence_transition_counts'].values()), (1 / 4,) * 4,
    )
    distances['absolute_distractor_history_changes'] = relative_bin_gap(
        first['absolute_distractor_history_changes']['counts'],
        second['absolute_distractor_history_changes']['counts'], ABSOLUTE_CHANGE_WEIGHTS,
    )
    original_match = max(distances.values()) <= criteria['max_context_difference_relative']
    for key in ('target_history', 'distractor_history'):
        distances['pa_' + key] = relative_bin_gap(
            first['present_to_absent']['histograms'][key], second['present_to_absent']['histograms'][key], uniform,
        )
    distances['same_trial_signed_difference'] = relative_bin_gap(
        first['same_trial']['signed_difference_histogram'],
        second['same_trial']['signed_difference_histogram'], uniform,
    )
    checks = {
        'pooled_coverage_and_presence_transitions': original_match,
        'pa_history_coverage': max(distances['pa_target_history'], distances['pa_distractor_history'])
        <= criteria['max_pa_context_difference_relative'],
        'same_trial_coverage': distances['same_trial_signed_difference']
        <= criteria['max_same_trial_context_difference_relative'],
    }
    return {
        'accepted': all(checks.values()), 'checks': checks, 'relative_bin_differences': distances,
    }


def _candidate_context(master_targets, master_distractors, blocks_per_context,
                       trials_per_block, present_per_block, seed):
    rng = random.Random(seed)
    targets = {presence: list(pool) for presence, pool in master_targets.items()}
    distractors = list(master_distractors)
    for pool in targets.values():
        rng.shuffle(pool)
    rng.shuffle(distractors)
    blocks = []
    for _ in range(blocks_per_context):
        flags = [True] * present_per_block + [False] * (trials_per_block - present_per_block)
        rng.shuffle(flags)
        blocks.append({
            'targets': [targets[present].pop() for present in flags],
            'distractors': [distractors.pop() if present else None for present in flags],
            'flags': flags,
            'block_seed': rng.getrandbits(64),
            'trials_per_block': trials_per_block, 'present_per_block': present_per_block,
        })
    return blocks


def generate_contexts(participant, seed, orientations, blocks_per_context,
                      trials_per_block, present_per_block, criteria, max_attempts):
    present = blocks_per_context * present_per_block
    absent = blocks_per_context * (trials_per_block - present_per_block)
    if present % len(orientations) or absent % len(orientations):
        raise ValueError('Present and absent context counts must each be divisible by the number of orientations.')
    if max_attempts < 1:
        raise ValueError('max_attempts must be positive.')
    master_targets = {
        True: list(orientations) * (present // len(orientations)),
        False: list(orientations) * (absent // len(orientations)),
    }
    master_distractors = list(orientations) * (present // len(orientations))
    streams = {context: random.Random(f'{participant}:{seed}:{context}:stratified-pools-v1')
               for context in ('SD', 'DD')}
    banks = {'SD': [], 'DD': []}
    draws = {'SD': 0, 'DD': 0}
    compared_pairs = 0
    for draw in range(1, max_attempts + 1):
        for context, other in (('SD', 'DD'), ('DD', 'SD')):
            draws[context] = draw
            candidate_seed = streams[context].getrandbits(64)
            blocks = _candidate_context(master_targets, master_distractors, blocks_per_context,
                                        trials_per_block, present_per_block, candidate_seed)
            report = diagnose_context(blocks, orientations, criteria, accepted_only=True)
            if report is None:
                continue
            report.update(candidate_seed=candidate_seed, candidate_draw=draw)
            banks[context].append((blocks, report))
            for other_blocks, other_report in banks[other]:
                pair = {context: (blocks, report), other: (other_blocks, other_report)}
                comparison = compare_contexts(pair['SD'][1], pair['DD'][1], criteria)
                compared_pairs += 1
                if comparison['accepted']:
                    return {c: pair[c][0] for c in ('SD', 'DD')}, {
                        'accepted': True,
                        'sampling': 'independently shuffled presence-stratified target pools with paired SD/DD screening',
                        'history_bin_edges_deg': list(HISTORY_BIN_EDGES),
                        'bin_edge_rule': 'left-inclusive, right-exclusive; +90 wraps to -90',
                        'criteria': dict(criteria),
                        'candidate_attempts': draws,
                        'locally_accepted_candidate_counts': {c: len(banks[c]) for c in ('SD', 'DD')},
                        'compared_pairs': compared_pairs,
                        'contexts': {c: pair[c][1] for c in ('SD', 'DD')},
                        'context_comparison': comparison,
                        'interpretation': 'Accepted stimulus-only coverage and dependence checks; not a proof of statistical independence. No response data used.',
                    }
    found = {c: len(banks[c]) for c in ('SD', 'DD')}
    raise RuntimeError(
        f'No compatible SD/DD sequence after {max_attempts} draws per context '
        f'(participant={participant}, seed={seed}, valid candidates={found}, '
        f'pairs compared={compared_pairs}). No trials started. No acceptance limit was relaxed.'
    )
