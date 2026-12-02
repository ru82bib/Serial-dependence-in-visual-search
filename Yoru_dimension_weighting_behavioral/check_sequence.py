"""Inspect the current PDF-based plan and all saved acceptance metrics."""
import argparse
import json
from pathlib import Path

from dimension_weighting_runtime import (
    EXPERIMENT_REVISION, OUTLINE_HEIGHT_DEG, OUTLINE_ROTATIONS, PRACTICE_TRIALS_PER_BLOCK,
    RESPONSE_START_MIN_SEPARATION_DEG, ROTATE_ITEM_OUTLINES,
    TOTAL_PRACTICE_TRIALS, TOTAL_SESSION_TRIALS, build_schedule,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--participant', default='001')
    parser.add_argument('--seed', type=int, default=123)
    parser.add_argument('--save-audit', type=Path)
    args = parser.parse_args()
    trials, report = build_schedule(args.participant, args.seed, return_validation=True)
    print('Target shape:', trials[0]['target_shape'])
    print('Main order:', trials[0]['block_order'], '| Practice trials by condition:', PRACTICE_TRIALS_PER_BLOCK)
    print('Accepted:', report['accepted'], '| candidates tried:', report['candidate_attempts'])
    print('Locally accepted:', report['locally_accepted_candidate_counts'], '| pairs compared:', report['compared_pairs'])
    print('Bins: [-90,-60), [-60,-30), [-30,0), [0,30), [30,60), [60,90)')
    spatial = report['spatial']
    print('Spatial distance steps:', spatial['distance_steps'])
    for context, audit in report['contexts'].items():
        print('\n' + context)
        print('Target-history counts:', audit['histograms']['target_history'])
        print('Distractor-history counts:', audit['histograms']['distractor_history'])
        print('Absolute change groups (0-25, 30-55, 60-90 degrees):', audit['absolute_distractor_history_changes'])
        print('Presence transitions:', audit['presence_transition_counts'])
        print('Absolute target counts:', sorted(set(audit['target_orientation_counts'].values())))
        print('Target counts by current presence:', {
            presence: sorted(set(counts.values()))
            for presence, counts in audit['target_orientation_counts_by_presence'].items()
        })
        print('Absolute distractor counts:', sorted(set(audit['distractor_orientation_counts'].values())))
        print('History dependence:', {k: v for k, v in audit['dependence'].items() if k != 'joint_six_bin_counts'})
        print('Present to absent bins:', audit['present_to_absent']['histograms'])
        print('Same-trial signed difference bins:', audit['same_trial']['signed_difference_histogram'])
        print('Checks:', audit['checks'])
        positions = spatial['contexts'][context]
        print('Target present / absent location counts:',
              positions['target_locations_present'], positions['target_locations_absent'])
        print('Distractor location counts:', positions['distractor_locations'])
        print('Same-trial distances:', positions['same_trial_counts'])
        print('Previous distractor to current target distances:', positions['lag1_counts'])
    print('\nIndividual signed 5-degree counts (no exact quota is imposed):')
    print('Angle | Shape SD | Color DD')
    for angle in range(-90, 90, 5):
        a = report['contexts']['SD']['signed_5_degree_counts']['distractor_history'][str(angle)]
        b = report['contexts']['DD']['signed_5_degree_counts']['distractor_history'][str(angle)]
        print(f'{angle:>5} | {a:>8} | {b:>8}')
    print('\nCross-context checks:', report['context_comparison'])
    print(f"Largest cross-context lag distance gap: {100 * spatial['max_lag1_proportion_gap']:.3f} percentage points")
    if args.save_audit:
        args.save_audit.parent.mkdir(parents=True, exist_ok=True)
        args.save_audit.write_text(json.dumps({
            'participant': args.participant, 'seed': args.seed,
            'experiment_revision': EXPERIMENT_REVISION,
            'initial_response_min_separation_deg': RESPONSE_START_MIN_SEPARATION_DEG,
            'outline_height_deg': OUTLINE_HEIGHT_DEG,
            'rotate_item_outlines': ROTATE_ITEM_OUTLINES,
            'outline_rotation_grid_deg': list(OUTLINE_ROTATIONS),
            'trial_count': len(trials),
            'main_block_order': trials[0]['block_order'],
            'target_shape': trials[0]['target_shape'],
            'practice_trials_per_block': list(PRACTICE_TRIALS_PER_BLOCK), 'sequence_validation': report,
            'audit_scope': 'main experimental trials only',
            'practice_trial_count': TOTAL_PRACTICE_TRIALS,
            'session_trial_count': TOTAL_SESSION_TRIALS,
        }, indent=2))
        print('Saved audit:', args.save_audit)


if __name__ == '__main__':
    main()
