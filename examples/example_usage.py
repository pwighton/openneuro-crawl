#!/usr/bin/env python
"""
Example script demonstrating programmatic usage of the OpenNeuro Niivue generator.
"""

from pathlib import Path
from openneuro_crawl.niivue_generator import NiivueGenerator
from openneuro_crawl.template_analyzer import TemplateAnalyzer


def main():
    """Demonstrate programmatic usage."""

    # Setup paths
    template_path = Path("templates/freesurfer.json")
    output_dir = Path("output/example")
    cache_dir = Path("cache")

    print("OpenNeuro Niivue Document Generator - Example Usage")
    print("=" * 60)

    # Example 1: Validate a template
    print("\n1. Validating template...")
    analyzer = TemplateAnalyzer()
    errors = analyzer.validate_template(template_path)

    if errors:
        print("   Template has errors:")
        for error in errors:
            print(f"   - {error}")
        return
    else:
        print("   ✓ Template is valid")

    # Show template info
    info = analyzer.get_template_info(template_path)
    print(f"   Template: {info['name']}")
    print(f"   Base path: {info['base_path']}")
    print(f"   Required files: {len(info['required_files'])}")

    # Example 2: Generate documents
    print("\n2. Initializing generator...")
    generator = NiivueGenerator(
        template_path=template_path,
        output_dir=output_dir,
        cache_dir=cache_dir,
        verbose=True
    )

    print("\n3. Generating documents for dataset ds004230...")
    try:
        output_files = generator.generate(
            dataset_id="ds004230",
            version=None,  # Use latest
            subjects=["sub-PS19"],  # Just one subject for the example
            skip_missing=True,
            parallel=1
        )

        print(f"\n✓ Successfully generated {len(output_files)} documents:")
        for file_path in output_files:
            print(f"   - {file_path}")

    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
