"""Balance main-trial locations and spatial separations after sequence selection."""

from collections import Counter
import math
import random

MAX_SPATIAL_ATTEMPTS = 16
SWAPS_PER_ATTEMPT = 16000
MAX_LAG1_PROPORTION_GAP = 0.005


def ring_steps(first, second, n_items):
    difference = abs(first - second)
    return min(difference, n_items - difference)


def distance_quotas(total, weights):
    """Round proportional counts using the largest remainders."""
    weight_total = sum(weights)
    counts = [total * weight // weight_total for weight in weights]
    order = sorted(range(len(weights)),
                   key=lambda step: total * weights[step] % weight_total, reverse=True)
    for step in order[:total - sum(counts)]:
        counts[step] += 1
    return counts


def balance_context_positions(blocks, n_items, participant, seed):
    """Verify SD/DD spatial comparability before the session starts."""
    layouts, audits = {}, {}
    for context, context_blocks in blocks.items():
        try:
            layouts[context], audits[context] = spatial_layout(
                context_blocks, n_items, f'{participant}:{seed}:{context}:spatial-v1',
            )
        except RuntimeError as error:
            raise RuntimeError(f'{context} spatial balance failed for participant {participant}, seed {seed}: {error}') from error
    shape, color = audits['SD'], audits['DD']
    gap = max(abs(a / shape['lag1_eligible'] - b / color['lag1_eligible'])
              for a, b in zip(shape['lag1_counts'], color['lag1_counts']))
    if shape['same_trial_counts'] != color['same_trial_counts'] or gap > MAX_LAG1_PROPORTION_GAP:
        raise RuntimeError('The SD and DD spatial separation distributions failed the matching check.')
    return layouts, {
        'accepted': True,
        'distance_steps': list(range(n_items // 2 + 1)),
        'contexts': audits,
        'max_lag1_proportion_gap': gap,
        'lag1_proportion_gap_limit': MAX_LAG1_PROPORTION_GAP,
    }


def spatial_layout(blocks, n_items, seed):
    """Assign balanced locations using seeded swaps that preserve position counts.

    With exact location counts, same-trial separation has an even number of
    odd-step pairs. The same-trial distance quotas account for this constraint.
    """
    rng = random.Random(seed)
    flags = [present for block in blocks for present in block['flags']]
    n_trials = len(flags)
    block_size = len(blocks[0]['flags'])
    present_targets = [index for index, present in enumerate(flags) if present]
    absent_targets = [index for index, present in enumerate(flags) if not present]
    present_distractors = [n_trials + index for index in present_targets]
    groups = (present_targets, absent_targets, present_distractors)
    if any(len(group) % n_items for group in groups):
        raise ValueError('Exact spatial balance requires present and absent context counts divisible by the number of locations.')

    same = [(target, n_trials + target) for target in present_targets]
    lag = [(target + 1, n_trials + target) for target in present_targets
           if (target + 1) % block_size]
    half = n_items // 2
    same_weights = [0] + [2] * (half - 1) + [1]
    lag_weights = [1] + same_weights[1:]
    same_quota = distance_quotas(len(same), same_weights)
    if sum(same_quota[1::2]) % 2:
        # Move one count between odd and even steps at the smallest cost
        # relative to the unrounded expectations. Zero remains unavailable.
        total_weight = sum(same_weights)
        errors = [count * total_weight - len(same) * weight
                  for count, weight in zip(same_quota, same_weights)]
        donor, recipient = min(
            ((a, b) for a in range(1, half + 1) for b in range(1, half + 1)
             if same_quota[a] and (a - b) % 2),
            key=lambda pair: errors[pair[1]] - errors[pair[0]],
        )
        same_quota[donor] -= 1
        same_quota[recipient] += 1
    lag_quota = distance_quotas(len(lag), lag_weights)
    quotas = (same_quota, lag_quota)
    edges = (same, lag)
    neighbors = [[] for _ in range(2 * n_trials)]
    for kind, pairs in enumerate(edges):
        for target, distractor in pairs:
            neighbors[target].append((kind, distractor))
            neighbors[distractor].append((kind, target))
    distances = [[ring_steps(a, b, n_items) for b in range(n_items)] for a in range(n_items)]

    for attempt in range(1, MAX_SPATIAL_ATTEMPTS + 1):
        positions = [None] * (2 * n_trials)
        for group in groups:
            pool = list(range(n_items)) * (len(group) // n_items)
            rng.shuffle(pool)
            for index, position in zip(group, pool):
                positions[index] = position
        deviations = [[-count for count in quota] for quota in quotas]
        for kind, pairs in enumerate(edges):
            for a, b in pairs:
                deviations[kind][distances[positions[a]][positions[b]]] += 1
        cost = sum(error * error for histogram in deviations for error in histogram)
        for step in range(SWAPS_PER_ATTEMPT):
            if cost == 0:
                break
            group = rng.choice(groups)
            left, right = rng.choice(group), rng.choice(group)
            left_pos, right_pos = positions[left], positions[right]
            if left_pos == right_pos:
                continue
            changes = []
            difference = 0
            # A swap uses one pool, so none of its edges connects the two
            # swapped nodes. Each affected histogram can be updated directly.
            for node, old, new in ((left, left_pos, right_pos), (right, right_pos, left_pos)):
                for kind, neighbor in neighbors[node]:
                    other = positions[neighbor]
                    old_bin, new_bin = distances[old][other], distances[new][other]
                    if old_bin == new_bin:
                        continue
                    histogram = deviations[kind]
                    difference += 2 * (histogram[new_bin] - histogram[old_bin] + 1)
                    histogram[old_bin] -= 1
                    histogram[new_bin] += 1
                    changes.append((histogram, old_bin, new_bin))
            temperature = 4 - 3.75 * step / SWAPS_PER_ATTEMPT
            if difference <= 0 or rng.random() < math.exp(-difference / temperature):
                positions[left], positions[right] = right_pos, left_pos
                cost += difference
            else:
                for histogram, old_bin, new_bin in changes:
                    histogram[old_bin] += 1
                    histogram[new_bin] -= 1
        if cost == 0:
            break
    else:
        raise RuntimeError(f'No balanced spatial layout after {MAX_SPATIAL_ATTEMPTS} attempts.')

    # Verify the finished layout from the assigned positions, independently
    # of the incremental swap accounting used during the search.
    location_counts = []
    for group in groups:
        counts = Counter(positions[index] for index in group)
        location_counts.append([counts[index] for index in range(n_items)])
    observed_distances = []
    for pairs in edges:
        counts = Counter(ring_steps(positions[a], positions[b], n_items) for a, b in pairs)
        observed_distances.append([counts[step] for step in range(half + 1)])
    if (observed_distances != list(quotas)
            or any(counts != [len(group) // n_items] * n_items
                   for counts, group in zip(location_counts, groups))):
        raise RuntimeError('Spatial layout failed its final verification.')
    placements = list(zip(positions[:n_trials], positions[n_trials:]))
    return [placements[i:i + block_size] for i in range(0, n_trials, block_size)], {
        'accepted': True,
        'attempts': attempt,
        'target_locations_present': location_counts[0],
        'target_locations_absent': location_counts[1],
        'distractor_locations': location_counts[2],
        'same_trial_quotas': same_quota,
        'same_trial_counts': observed_distances[0],
        'lag1_quotas': lag_quota,
        'lag1_counts': observed_distances[1],
        'lag1_eligible': len(lag),
    }
