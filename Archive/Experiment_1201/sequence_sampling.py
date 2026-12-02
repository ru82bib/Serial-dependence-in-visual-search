"""Presample independent balanced orientation pools and screen sequences.

No orientation is derived from an intertrial difference. Complete candidates
are rejected on stimulus-only criteria before a participant sees any trials.
Acceptance limits quantify approximate coverage, not proof of independence.
"""
from collections import Counter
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
    magnitudes = [abs(value) for value in values]
    counts = [sum(value < 30 for value in magnitudes),
              sum(30 <= value < 60 for value in magnitudes),
              sum(value >= 60 for value in magnitudes)]
    expected = [len(values) * weight for weight in ABSOLUTE_CHANGE_WEIGHTS]
    deviations = [abs(n - e) / e if e else 1.0 for n, e in zip(counts, expected)]
    return {
        'groups_deg': list(ABSOLUTE_CHANGE_GROUPS),
        'counts': counts, 'uniform_signed_grid_expected_counts': expected,
        'uniform_signed_grid_weights': list(ABSOLUTE_CHANGE_WEIGHTS),
        'max_relative_deviation': max(deviations),
        'magnitude_counts': {str(a): magnitudes.count(a) for a in range(0, 95, 5)},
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


def dependence_metrics(target, distractor):
    # Raw correlation plus circular features avoids relying on the -90/90 seam.
    features = lambda values: [
        [fn(math.radians(multiplier * v)) for v in values]
        for multiplier in (2, 4) for fn in (math.sin, math.cos)
    ]
    target_features, distractor_features = features(target), features(distractor)
    circular = max(abs(correlation(x, y))
                   for x in target_features for y in distractor_features)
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


def diagnose_context(blocks, orientations, criteria):
    targets, distractors = [], []
    history_t, history_d, paired_t, absent_t = [], [], [], []
    transitions = Counter()
    block_counts_ok = True
    for block in blocks:
        t, d, flags = block['targets'], block['distractors'], block['flags']
        targets.extend(t)
        distractors.extend(value for value in d if value is not None)
        block_counts_ok &= len(t) == block['trials_per_block']
        block_counts_ok &= sum(flags) == block['present_per_block']
        block_counts_ok &= len(t) == len(d) == len(flags)
        block_counts_ok &= all((value is not None) == flag for value, flag in zip(d, flags))
        for i in range(1, len(t)):
            delta_t = wrap180(t[i - 1] - t[i])
            history_t.append(delta_t)
            transitions[('P' if flags[i - 1] else 'A') + ('P' if flags[i] else 'A')] += 1
            if flags[i - 1]:
                history_d.append(wrap180(d[i - 1] - t[i]))
                paired_t.append(delta_t)
            else:
                absent_t.append(delta_t)
    histograms = {
        'target_history': histogram(history_t),
        'distractor_history': histogram(history_d),
        'target_history_previous_present': histogram(paired_t),
        'target_history_previous_absent': histogram(absent_t),
    }
    deviations = {}
    for name, counts in histograms.items():
        expected = sum(counts) / 6
        deviations[name] = max(abs(count - expected) / expected for count in counts) if expected else 1.0
    transition_counts = {key: transitions[key] for key in ('PP', 'PA', 'AP', 'AA')}
    expected = sum(transition_counts.values()) / 4
    transition_deviation = max(abs(count - expected) / expected for count in transition_counts.values()) if expected else 1.0
    target_counts, distractor_counts = Counter(targets), Counter(distractors)
    absolute_ok = (
        set(target_counts) == set(orientations) == set(distractor_counts)
        and len(set(target_counts.values())) == len(set(distractor_counts.values())) == 1
    )
    dependence = dependence_metrics(paired_t, history_d)
    absolute_change = absolute_change_metrics(history_d)
    checks = {
        'block_counts': bool(block_counts_ok),
        'absolute_orientations_exact': absolute_ok,
        'six_bin_coverage': max(deviations.values()) <= criteria['max_history_bin_relative_deviation'],
        'small_medium_large_changes': absolute_change['max_relative_deviation'] <= criteria['max_absolute_change_relative_deviation'],
        'presence_transitions': transition_deviation <= criteria['max_transition_relative_deviation'],
        'raw_history_correlation': abs(dependence['pearson_r']) <= criteria['max_abs_pearson_r'],
        'circular_history_correlations': dependence['max_abs_circular_feature_r'] <= criteria['max_abs_circular_feature_r'],
        'joint_history_distribution': dependence['six_bin_cramers_v'] <= criteria['max_cramers_v'],
    }
    return {
        'accepted': all(checks.values()), 'checks': checks,
        'target_orientation_counts': {str(a): target_counts[a] for a in orientations},
        'distractor_orientation_counts': {str(a): distractor_counts[a] for a in orientations},
        'eligible_transitions': len(history_t),
        'eligible_previous_present': len(history_d),
        'eligible_previous_absent': len(absent_t),
        'histograms': histograms, 'max_bin_relative_deviations': deviations,
        'absolute_distractor_history_changes': absolute_change,
        'presence_transition_counts': transition_counts,
        'transition_max_relative_deviation': transition_deviation,
        'dependence': dependence,
        'signed_5_degree_counts': {
            'target_history': {str(a): history_t.count(a) for a in range(-90, 90, 5)},
            'distractor_history': {str(a): history_d.count(a) for a in range(-90, 90, 5)},
        },
    }


def compare_contexts(first, second, criteria):
    distances = {}
    for key in first['histograms']:
        a, b = first['histograms'][key], second['histograms'][key]
        distances[key] = 6 * max(abs(x / sum(a) - y / sum(b)) for x, y in zip(a, b))
    a, b = first['presence_transition_counts'], second['presence_transition_counts']
    distances['presence_transitions'] = 4 * max(
        abs(a[key] / sum(a.values()) - b[key] / sum(b.values())) for key in a
    )
    a = first['absolute_distractor_history_changes']['counts']
    b = second['absolute_distractor_history_changes']['counts']
    distances['absolute_distractor_history_changes'] = max(
        abs(x / sum(a) - y / sum(b)) / weight
        for x, y, weight in zip(a, b, ABSOLUTE_CHANGE_WEIGHTS)
    )
    return {
        'accepted': max(distances.values()) <= criteria['max_context_difference_relative'],
        'relative_bin_differences': distances,
    }


def _candidate_context(master_targets, master_distractors, blocks_per_context,
                       trials_per_block, present_per_block, seed):
    rng = random.Random(seed)
    targets, distractors = list(master_targets), list(master_distractors)
    rng.shuffle(targets)
    rng.shuffle(distractors)
    blocks = []
    cursor = 0
    for i in range(blocks_per_context):
        flags = [True] * present_per_block + [False] * (trials_per_block - present_per_block)
        rng.shuffle(flags)
        d = []
        for present in flags:
            d.append(distractors[cursor] if present else None)
            cursor += int(present)
        blocks.append({
            'targets': targets[i * trials_per_block:(i + 1) * trials_per_block],
            'distractors': d, 'flags': flags,
            'block_seed': rng.getrandbits(64),
            'trials_per_block': trials_per_block, 'present_per_block': present_per_block,
        })
    return blocks


def generate_contexts(participant, seed, orientations, blocks_per_context,
                      trials_per_block, present_per_block, criteria, max_attempts):
    total = blocks_per_context * trials_per_block
    present = blocks_per_context * present_per_block
    if total % len(orientations) or present % len(orientations):
        raise ValueError('Exact context-level orientation pools require counts divisible by the orientation-grid size.')
    if max_attempts < 1:
        raise ValueError('max_attempts must be positive.')
    # The same master MULTISETS supply both contexts; their shuffles are independent.
    master_targets = list(orientations) * (total // len(orientations))
    master_distractors = list(orientations) * (present // len(orientations))
    streams = {c: random.Random(f'{participant}:{seed}:{c}:independent-pools-v1')
               for c in ('SD', 'DD')}
    accepted, reports, attempts = {}, {}, {}
    comparison = None
    for context in ('SD', 'DD'):
        for attempt in range(1, max_attempts + 1):
            candidate_seed = streams[context].getrandbits(64)
            blocks = _candidate_context(master_targets, master_distractors,
                                        blocks_per_context, trials_per_block,
                                        present_per_block, candidate_seed)
            report = diagnose_context(blocks, orientations, criteria)
            if not report['accepted']:
                continue
            if context == 'DD':
                comparison = compare_contexts(reports['SD'], report, criteria)
                if not comparison['accepted']:
                    continue
            accepted[context], reports[context], attempts[context] = blocks, report, attempt
            report['candidate_seed'] = candidate_seed
            break
        else:
            raise RuntimeError(
                f'No acceptable {context} sequence after {max_attempts} candidates '
                f'(participant={participant}, seed={seed}). No trials started. '
                'Review the configured thresholds or increase the attempt limit; '
                'no acceptance limit was relaxed.'
            )
    return accepted, {
        'accepted': True, 'sampling': 'independently shuffled balanced master orientation pools',
        'history_bin_edges_deg': list(HISTORY_BIN_EDGES),
        'bin_edge_rule': 'left-inclusive, right-exclusive; +90 wraps to -90',
        'criteria': dict(criteria), 'candidate_attempts': attempts,
        'contexts': reports, 'context_comparison': comparison,
        'interpretation': 'Accepted stimulus-only coverage and dependence checks; not a proof of statistical independence. No response data used.',
    }
