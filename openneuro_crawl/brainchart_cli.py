"""Command-line interface for the BrainChart CSV generator."""

import sys
from pathlib import Path
from typing import Dict, Optional, Tuple

import click

from .brainchart import BrainChartGenerator, VALID_FS_VERSIONS


class SessionMapType(click.ParamType):
    """Custom Click parameter type for session mappings.

    Parses SESSION_ID=NUMBER format (e.g., ses-baseline=1).
    """

    name = "session_map"

    def convert(
        self,
        value: str,
        param: Optional[click.Parameter],
        ctx: Optional[click.Context]
    ) -> Tuple[str, int]:
        """Convert a session map string to a tuple.

        Args:
            value: String in format SESSION_ID=NUMBER
            param: Click parameter
            ctx: Click context

        Returns:
            Tuple of (session_id, number)

        Raises:
            click.BadParameter: If format is invalid
        """
        if "=" not in value:
            self.fail(
                f"'{value}' is not a valid session mapping. "
                "Use format SESSION_ID=NUMBER (e.g., ses-baseline=1)",
                param,
                ctx
            )

        parts = value.split("=", 1)
        session_id = parts[0].strip()
        try:
            number = int(parts[1].strip())
        except ValueError:
            self.fail(
                f"'{parts[1]}' is not a valid integer in '{value}'",
                param,
                ctx
            )

        return (session_id, number)


SESSION_MAP = SessionMapType()


def validate_dx_options(
    ctx: click.Context,
    param: click.Parameter,
    value: Optional[str]
) -> Optional[str]:
    """Validate that --dx and --dx-column are mutually exclusive.

    Args:
        ctx: Click context
        param: Click parameter
        value: Parameter value

    Returns:
        The value if valid

    Raises:
        click.BadParameter: If both --dx and --dx-column are specified
    """
    # This is called for both parameters, so we check in the command itself
    return value


@click.command()
@click.argument("dataset_id")
@click.option(
    "--output", "-o",
    required=True,
    type=click.Path(path_type=Path),
    help="Output CSV file path"
)
@click.option(
    "--fs-version",
    type=click.Choice(VALID_FS_VERSIONS, case_sensitive=True),
    default="NA",
    help="FreeSurfer version used (default: NA)"
)
@click.option(
    "--country",
    default="NA",
    help="Country code (default: NA)"
)
@click.option(
    "--dx",
    default=None,
    help='Diagnosis value for all subjects (e.g., "CN" for controls). Default: CN'
)
@click.option(
    "--dx-column",
    default=None,
    help="Column name in participants.tsv containing diagnosis (mutually exclusive with --dx)"
)
@click.option(
    "--derivatives-path",
    default="derivatives/freesurfer",
    help="Path to FreeSurfer derivatives within dataset (default: derivatives/freesurfer)"
)
@click.option(
    "--session-map",
    multiple=True,
    type=SESSION_MAP,
    help=(
        "Map BIDS session IDs to numeric values. Can be repeated "
        "(e.g., --session-map ses-baseline=1 --session-map ses-followup=2)"
    )
)
@click.option(
    "--cache-dir",
    type=click.Path(path_type=Path),
    default=None,
    help="Cache directory for GraphQL responses"
)
@click.option(
    "--verbose", "-v",
    is_flag=True,
    help="Enable verbose output"
)
def main(
    dataset_id: str,
    output: Path,
    fs_version: str,
    country: str,
    dx: Optional[str],
    dx_column: Optional[str],
    derivatives_path: str,
    session_map: Tuple[Tuple[str, int], ...],
    cache_dir: Optional[Path],
    verbose: bool
) -> None:
    """Generate BrainChart-compatible CSV from OpenNeuro FreeSurfer derivatives.

    DATASET_ID: OpenNeuro dataset identifier (e.g., ds004731)

    This tool extracts volumetric brain measurements from FreeSurfer's aseg.stats
    files and generates a CSV file compatible with the BrainChart web application
    (https://brainchart.shinyapps.io/brainchart/).

    \b
    Examples:
      # Basic usage with default settings
      openneuro-brainchart ds004731 --output brainchart.csv

      # Specify FreeSurfer version and country
      openneuro-brainchart ds004731 --output brainchart.csv --fs-version FS6_T1 --country USA

      # Use diagnosis from participants.tsv column
      openneuro-brainchart ds004731 --output brainchart.csv --dx-column group

      # Multi-session dataset with session mapping
      openneuro-brainchart ds004731 --output brainchart.csv \\
          --session-map ses-baseline=1 --session-map ses-followup=2

      # Custom derivatives path
      openneuro-brainchart ds004731 --output brainchart.csv \\
          --derivatives-path derivatives/freesurfer-7.3.2

      # With caching for faster subsequent runs
      openneuro-brainchart ds004731 --output brainchart.csv --cache-dir ./cache
    """
    # Validate mutually exclusive options
    if dx is not None and dx_column is not None:
        click.echo(
            "Error: --dx and --dx-column are mutually exclusive",
            err=True
        )
        sys.exit(1)

    # Convert session_map tuple to dictionary
    session_map_dict: Optional[Dict[str, int]] = None
    if session_map:
        session_map_dict = dict(session_map)

    try:
        generator = BrainChartGenerator(
            cache_dir=cache_dir,
            verbose=verbose
        )

        generator.generate(
            dataset_id=dataset_id,
            output_path=output,
            fs_version=fs_version,
            country=country,
            dx=dx,
            dx_column=dx_column,
            derivatives_path=derivatives_path,
            session_map=session_map_dict
        )

        click.echo(f"Successfully generated {output}")

    except KeyboardInterrupt:
        click.echo("\nOperation cancelled by user", err=True)
        sys.exit(130)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        if verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
