"""Command-line interface for OpenNeuro FreeSurfer dataset discovery."""

import sys
from pathlib import Path

import click

from .openneuro_fs import OpenNeuroFSDiscovery


@click.command()
@click.option(
    "--output", "-o",
    required=True,
    type=click.Path(path_type=Path),
    help="Output CSV file path"
)
@click.option(
    "--error-log",
    type=click.Path(path_type=Path),
    default=None,
    help="Error log file path (default: <output>.errors.log)"
)
@click.option(
    "--derivatives-path",
    default="derivatives/freesurfer",
    help="Path to FreeSurfer derivatives within datasets (default: derivatives/freesurfer)"
)
@click.option(
    "--max-retries",
    default=3,
    type=int,
    help="Maximum number of retries for failed requests (default: 3)"
)
@click.option(
    "--retry-delay",
    default=5.0,
    type=float,
    help="Delay in seconds between retries (default: 5.0)"
)
@click.option(
    "--verbose", "-v",
    is_flag=True,
    help="Enable verbose output"
)
def main(
    output: Path,
    error_log: Path,
    derivatives_path: str,
    max_retries: int,
    retry_delay: float,
    verbose: bool
) -> None:
    """Discover OpenNeuro datasets with FreeSurfer derivatives.

    Iterates through all datasets on OpenNeuro, checking for the existence
    of FreeSurfer derivatives. Results are written incrementally to the
    output CSV file.

    \b
    Output CSV columns:
      - dataset_id: OpenNeuro dataset identifier (e.g., ds004731)
      - name: Dataset name
      - url: URL to the dataset on OpenNeuro
      - num_participants: Number of participants with FreeSurfer data
      - num_sessions: Number of sessions (1 for single-session datasets)

    \b
    Examples:
      # Basic usage
      openneuro-fs --output freesurfer_datasets.csv

      # With verbose output
      openneuro-fs --output freesurfer_datasets.csv --verbose

      # Custom derivatives path
      openneuro-fs --output freesurfer_datasets.csv \\
          --derivatives-path derivatives/freesurfer-7.3.2

      # Custom error log location
      openneuro-fs --output freesurfer_datasets.csv \\
          --error-log errors.log
    """
    # Default error log path
    if error_log is None:
        error_log = output.with_suffix('.errors.log')

    try:
        discovery = OpenNeuroFSDiscovery(
            derivatives_path=derivatives_path,
            verbose=verbose,
            max_retries=max_retries,
            retry_delay=retry_delay
        )

        def progress_callback(current: int, total: int, dataset_id: str) -> None:
            """Print progress to stderr."""
            pct = (current / total) * 100 if total > 0 else 0
            click.echo(
                f"[{current}/{total}] ({pct:.1f}%) Checking {dataset_id}...",
                err=True
            )

        click.echo(f"Output file: {output}")
        click.echo(f"Error log: {error_log}")
        click.echo(f"Derivatives path: {derivatives_path}")
        click.echo("")

        datasets_found, datasets_checked = discovery.discover(
            output_path=output,
            error_log_path=error_log,
            progress_callback=progress_callback if not verbose else None
        )

        click.echo("")
        click.echo(f"Discovery complete!")
        click.echo(f"  Datasets with FreeSurfer derivatives: {datasets_found}")
        click.echo(f"  Total datasets checked: {datasets_checked}")
        click.echo(f"  Results written to: {output}")

    except KeyboardInterrupt:
        click.echo("\nOperation cancelled by user", err=True)
        click.echo("Partial results have been saved to the output file.", err=True)
        sys.exit(130)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        if verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
