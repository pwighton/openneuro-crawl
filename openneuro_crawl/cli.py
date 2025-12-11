"""Command-line interface for the OpenNeuro Niivue generator."""

import sys
from pathlib import Path
from typing import Optional

import click

from .niivue_generator import NiivueGenerator
from .template_analyzer import TemplateAnalyzer


@click.command()
@click.argument('dataset_id')
@click.option(
    '--template', '-t',
    required=True,
    type=click.Path(exists=True, path_type=Path),
    help='Path to JSON/Jinja2 template file'
)
@click.option(
    '--output', '-o',
    required=True,
    type=click.Path(path_type=Path),
    help='Output directory for generated documents'
)
@click.option(
    '--subjects', '-s',
    multiple=True,
    help='Specific subjects to process (repeat flag for multiple subjects, default: auto-discover all)'
)
@click.option(
    '--skip-missing',
    is_flag=True,
    help='Skip subjects missing required files'
)
@click.option(
    '--parallel', '-p',
    default=1,
    type=int,
    help='Number of parallel workers (default: 1)'
)
@click.option(
    '--verbose',
    is_flag=True,
    help='Enable verbose output'
)
@click.option(
    '--cache-dir',
    type=click.Path(path_type=Path),
    default=None,
    help='Cache directory for GraphQL responses'
)
@click.option(
    '--validate-template',
    is_flag=True,
    help='Validate template and show requirements without generating'
)
def main(
    dataset_id: str,
    template: Path,
    output: Path,
    subjects: tuple,
    skip_missing: bool,
    parallel: int,
    verbose: bool,
    cache_dir: Optional[Path],
    validate_template: bool
):
    """Generate Niivue documents (.nvd files) for OpenNeuro datasets.

    DATASET_ID: OpenNeuro dataset identifier (e.g., ds004230)

    Examples:

      # Generate documents for all subjects
      openneuro-nvd ds004230 -t templates/freesurfer.json -o ./output

      # Generate for specific subjects (repeat -s flag for each subject)
      openneuro-nvd ds004230 -t templates/freesurfer.json -o ./output -s sub-01 -s sub-02

      # Use parallel processing with 4 workers
      openneuro-nvd ds004230 -t templates/freesurfer.json -o ./output -p 4

      # Skip subjects with missing files
      openneuro-nvd ds004230 -t templates/freesurfer.json -o ./output --skip-missing

      # Use caching for faster subsequent runs
      openneuro-nvd ds004230 -t templates/freesurfer.json -o ./output --cache-dir ./cache

      # Validate template without generating
      openneuro-nvd ds004230 -t templates/freesurfer.json -o ./output --validate-template
    """
    try:
        # Initialize analyzer
        analyzer = TemplateAnalyzer()

        # Validate template first
        if verbose:
            click.echo(f"Validating template: {template}")

        errors = analyzer.validate_template(template)
        if errors:
            click.echo("Template validation errors:", err=True)
            for error in errors:
                click.echo(f"  - {error}", err=True)
            sys.exit(1)

        # Show template info if requested
        if validate_template:
            click.echo(f"Template: {template}")
            info = analyzer.get_template_info(template)

            if 'error' in info:
                click.echo(f"Error: {info['error']}", err=True)
                sys.exit(1)

            click.echo(f"\nTemplate Name: {info['name']}")
            click.echo(f"Base Path: {info['base_path']}")
            click.echo(f"Subject Pattern: {info['subject_pattern']}")

            if info['session_pattern']:
                click.echo(f"Session Pattern: {info['session_pattern']}")

            click.echo("\nRequired Files:")
            for file in info['required_files']:
                click.echo(f"  - {file}")

            if info['optional_files']:
                click.echo("\nOptional Files:")
                for file in info['optional_files']:
                    click.echo(f"  - {file}")

            click.echo("\nTemplate Variables:")
            for var in info['variables']:
                click.echo(f"  - {var}")

            click.echo("\nData Requirements:")
            for key, value in info['data_requirements'].items():
                if value:
                    click.echo(f"  - {key}: {value}")

            return

        # Initialize generator
        if verbose:
            click.echo(f"Initializing generator for dataset {dataset_id}")

        generator = NiivueGenerator(
            template_path=template,
            output_dir=output,
            cache_dir=cache_dir,
            verbose=verbose
        )

        # Convert subjects tuple to list
        subjects_list = list(subjects) if subjects else None

        # Generate documents
        click.echo(f"Generating Niivue documents for dataset {dataset_id}...")

        output_files = generator.generate(
            dataset_id=dataset_id,
            subjects=subjects_list,
            skip_missing=skip_missing,
            parallel=parallel
        )

        # Report results
        click.echo(f"\nSuccessfully generated {len(output_files)} documents")
        click.echo(f"Output directory: {output.absolute()}")

        if verbose:
            click.echo("\nGenerated files:")
            for file_path in output_files:
                click.echo(f"  - {file_path.name}")

    except KeyboardInterrupt:
        click.echo("\nOperation cancelled by user", err=True)
        sys.exit(130)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        if verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


@click.command()
@click.argument('template_path', type=click.Path(exists=True, path_type=Path))
def validate(template_path: Path):
    """Validate a template file.

    TEMPLATE_PATH: Path to the template file to validate
    """
    try:
        analyzer = TemplateAnalyzer()

        click.echo(f"Validating template: {template_path}")

        errors = analyzer.validate_template(template_path)

        if errors:
            click.echo("\nValidation errors:", err=True)
            for error in errors:
                click.echo(f"  - {error}", err=True)
            sys.exit(1)

        click.echo("\nTemplate is valid!")

        info = analyzer.get_template_info(template_path)
        if 'error' not in info:
            click.echo(f"\nTemplate Name: {info['name']}")
            click.echo(f"Variables used: {len(info['variables'])}")
            click.echo(f"Required files: {len(info['required_files'])}")

    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)


@click.group()
def cli():
    """OpenNeuro Niivue Document Generator

    Generate Niivue visualization documents for neuroimaging datasets
    hosted on OpenNeuro using customizable Jinja2 templates.
    """
    pass


# Add commands to group
cli.add_command(main, name='generate')
cli.add_command(validate)


if __name__ == '__main__':
    main()
