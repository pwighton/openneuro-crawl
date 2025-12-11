#!/usr/bin/env python
"""Test file discovery using recursive GraphQL queries.

This test verifies that the OpenNeuroClient correctly discovers all files
in a dataset using recursive tree-based queries. The GraphQL API only returns
top-level files by default, so the client must recursively query subdirectories
using git tree keys.

Example usage:
    python tests/test_file_discovery.py
    python tests/test_file_discovery.py --verbose
"""

import sys
from openneuro_crawl.openneuro_client import OpenNeuroClient


def test_file_discovery(dataset_id='ds004731', verbose=False):
    """Test that recursive file listing discovers all files in a dataset.

    Args:
        dataset_id: OpenNeuro dataset identifier
        verbose: Enable verbose logging during file discovery

    Returns:
        List of discovered files
    """
    client = OpenNeuroClient(verbose=verbose)

    print(f'Testing recursive file discovery for {dataset_id}...\n')

    # Get all files
    files = client.list_dataset_files(dataset_id)
    print(f'Total files discovered: {len(files)}')

    # Count files by top-level directory
    top_level_dirs = {}
    for f in files:
        parts = f['path'].split('/')
        if len(parts) > 1:
            top_dir = parts[0]
            top_level_dirs[top_dir] = top_level_dirs.get(top_dir, 0) + 1
        else:
            top_level_dirs['<root>'] = top_level_dirs.get('<root>', 0) + 1

    print(f'\nFiles by top-level directory:')
    for dir_name, count in sorted(top_level_dirs.items(), key=lambda x: x[1], reverse=True)[:10]:
        print(f'  {dir_name}: {count} files')

    # Check for derivative files (FreeSurfer, fMRIPrep, etc.)
    derivative_files = [f for f in files if f['path'].startswith('derivatives/')]
    print(f'\nDerivative files: {len(derivative_files)}')

    # Check for FreeSurfer files specifically
    freesurfer_files = [f for f in files if 'freesurfer' in f['path'].lower()]
    if freesurfer_files:
        print(f'FreeSurfer files: {len(freesurfer_files)}')
        print('Sample FreeSurfer files:')
        for f in freesurfer_files[:5]:
            print(f"  {f['path']}")

    # Validation
    if len(files) > 1000:
        print(f'\n✅ Success! Discovered {len(files)} files across all subdirectories')
    elif len(files) > 100:
        print(f'\n✓ Good: Discovered {len(files)} files')
    else:
        print(f'\n⚠️  Warning: Only discovered {len(files)} files - may be missing subdirectories')

    return files


if __name__ == '__main__':
    # Check for verbose flag
    verbose = '--verbose' in sys.argv or '-v' in sys.argv

    # Check for custom dataset ID
    dataset_id = 'ds004731'
    for arg in sys.argv[1:]:
        if arg.startswith('ds'):
            dataset_id = arg
            break

    test_file_discovery(dataset_id=dataset_id, verbose=verbose)
