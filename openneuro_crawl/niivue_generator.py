"""Niivue document generator pipeline."""

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed

from jinja2 import Template

from .template_analyzer import TemplateAnalyzer, TemplateRequirements
from .openneuro_client import OpenNeuroClient, FileInfo
from .utils import (
    load_json_file,
    save_json_file,
    normalize_path,
    parse_subject_id,
    parse_session_id
)


class NiivueGenerator:
    """Generator for creating Niivue documents from OpenNeuro datasets."""

    def __init__(
        self,
        template_path: Path,
        output_dir: Path,
        cache_dir: Optional[Path] = None,
        verbose: bool = False
    ):
        """Initialize the generator.

        Args:
            template_path: Path to the Jinja2 template file
            output_dir: Directory for output documents
            cache_dir: Directory for caching API responses
            verbose: Enable verbose output
        """
        self.template_path = template_path
        self.output_dir = output_dir
        self.cache_dir = cache_dir
        self.verbose = verbose

        # Initialize components
        self.analyzer = TemplateAnalyzer()
        self.client = OpenNeuroClient(cache_dir=cache_dir, verbose=verbose)

        # Analyze template
        self.requirements = self.analyzer.analyze(template_path)

        # File cache for efficient subject-specific queries
        self._files_cache = None

        # Load template as raw text (to handle Jinja2 control structures)
        with open(template_path, 'r', encoding='utf-8') as f:
            self.template_content = f.read()

        # Try to extract and remove _config section if it's valid JSON
        try:
            template_data = json.loads(self.template_content)
            if '_config' in template_data:
                template_data.pop('_config')
                self.template_content = json.dumps(template_data, indent=2)
        except json.JSONDecodeError:
            # Template has Jinja2 control structures, remove _config manually
            # Remove _config section using regex
            self.template_content = re.sub(
                r'"_config"\s*:\s*\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}\s*,?\s*',
                '',
                self.template_content
            )

        # Create output directory
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def log(self, message: str) -> None:
        """Log a message if verbose mode is enabled."""
        if self.verbose:
            print(f"[INFO] {message}")

    def generate(
        self,
        dataset_id: str,
        subjects: Optional[List[str]] = None,
        skip_missing: bool = False,
        parallel: int = 1
    ) -> List[Path]:
        """Generate Niivue documents for the latest snapshot of the dataset.

        Args:
            dataset_id: OpenNeuro dataset identifier
            subjects: List of specific subjects to process (None for all)
            skip_missing: Skip subjects with missing required files
            parallel: Number of parallel workers

        Returns:
            List of paths to generated documents

        Raises:
            ValueError: If template or data requirements cannot be met
        """
        self.log(f"Generating documents for dataset {dataset_id}")

        # Get dataset metadata
        self.log("Fetching dataset metadata...")
        dataset_info = self.client.get_dataset_metadata(dataset_id)

        # Track if we specified subjects
        subjects_specified = subjects is not None

        # Discover subjects if not specified
        if subjects is None:
            self.log("Discovering subjects...")
            subjects = self.client.discover_subjects(
                dataset_id,
                base_path=self.requirements.base_path or '',
                subject_pattern=self.requirements.subject_pattern
            )
            self.log(f"Found {len(subjects)} subjects")
        else:
            self.log(f"Processing {len(subjects)} specified subjects")

        if not subjects:
            raise ValueError("No subjects found")

        # Pre-fetch files efficiently for all subjects
        if self.requirements.needs_files:
            self.log("Pre-fetching files for subjects...")

            # If we have specific file requirements, use targeted fetching
            file_patterns = (
                self.requirements.required_files +
                self.requirements.optional_files
            )

            if file_patterns:
                # Efficient: only fetch specific files
                all_files = self.client.list_specific_files_for_subjects(
                    dataset_id,
                    base_path=self.requirements.base_path or '',
                    subject_ids=subjects,
                    file_patterns=file_patterns
                )
            else:
                # No specific files requested, do full subject scan
                all_files = self.client.list_files_for_subjects(
                    dataset_id,
                    base_path=self.requirements.base_path or '',
                    subject_ids=subjects
                )

            # Add URLs to files and cache for this run
            for f in all_files:
                f['url'] = self.client.get_file_url(dataset_id, f['path'])
            self._files_cache = {f['path']: f for f in all_files}
            self.log(f"Pre-fetched {len(all_files)} files")
        else:
            self._files_cache = None

        # Process subjects
        if parallel > 1:
            output_files = self._generate_parallel(
                dataset_id,
                subjects,
                dataset_info,
                skip_missing,
                parallel
            )
        else:
            output_files = self._generate_sequential(
                dataset_id,
                subjects,
                dataset_info,
                skip_missing
            )

        # Clear cache
        self._files_cache = None

        self.log(f"Generated {len(output_files)} documents")
        return output_files

    def _generate_sequential(
        self,
        dataset_id: str,
        subjects: List[str],
        dataset_info: Any,
        skip_missing: bool
    ) -> List[Path]:
        """Generate documents sequentially."""
        output_files = []

        for i, subject_id in enumerate(subjects, 1):
            self.log(f"Processing {subject_id} ({i}/{len(subjects)})...")

            try:
                output_path = self.generate_for_subject(
                    dataset_id,
                    subject_id,
                    dataset_info,
                    skip_missing
                )
                if output_path:
                    output_files.append(output_path)
            except Exception as e:
                if skip_missing:
                    self.log(f"Skipping {subject_id}: {e}")
                else:
                    raise

        return output_files

    def _generate_parallel(
        self,
        dataset_id: str,
        subjects: List[str],
        dataset_info: Any,
        skip_missing: bool,
        num_workers: int
    ) -> List[Path]:
        """Generate documents in parallel."""
        output_files = []

        with ThreadPoolExecutor(max_workers=num_workers) as executor:
            # Submit all tasks
            futures = {
                executor.submit(
                    self.generate_for_subject,
                    dataset_id,
                    subject_id,
                    dataset_info,
                    skip_missing
                ): subject_id
                for subject_id in subjects
            }

            # Collect results as they complete
            for future in as_completed(futures):
                subject_id = futures[future]
                try:
                    output_path = future.result()
                    if output_path:
                        output_files.append(output_path)
                        self.log(f"Completed {subject_id}")
                except Exception as e:
                    if skip_missing:
                        self.log(f"Skipping {subject_id}: {e}")
                    else:
                        raise

        return output_files

    def generate_for_subject(
        self,
        dataset_id: str,
        subject_id: str,
        dataset_info: Any,
        skip_missing: bool
    ) -> Optional[Path]:
        """Generate a Niivue document for a single subject.

        Args:
            dataset_id: Dataset identifier
            subject_id: Subject identifier
            dataset_info: Dataset metadata
            skip_missing: Skip if required files are missing

        Returns:
            Path to generated document, or None if skipped

        Raises:
            ValueError: If required files are missing and skip_missing is False
        """
        # Build context for template rendering
        context = self._build_context(
            dataset_id,
            subject_id,
            dataset_info
        )

        # Check if required files are present
        if self.requirements.required_files:
            missing_files = self._check_required_files(context.get('files', []))
            if missing_files:
                if skip_missing:
                    return None
                else:
                    raise ValueError(
                        f"Missing required files for {subject_id}: {missing_files}"
                    )

        # Render template
        document = self.render_template(self.template_content, context)

        # Save document
        output_path = self.save_document(document, subject_id)

        return output_path

    def _build_context(
        self,
        dataset_id: str,
        subject_id: str,
        dataset_info: Any
    ) -> Dict[str, Any]:
        """Build the context dictionary for template rendering.

        Args:
            dataset_id: Dataset identifier
            subject_id: Subject identifier
            dataset_info: Dataset metadata

        Returns:
            Context dictionary with all template variables
        """
        context = {
            'dataset_id': dataset_id,
            'version': dataset_info.snapshot.tag if dataset_info.snapshot else 'latest',
            'subject_id': subject_id,
        }

        # Add dataset metadata if needed
        if self.requirements.needs_dataset_metadata:
            context['dataset'] = {
                'name': dataset_info.name,
                'description': dataset_info.description,
                'summary': dataset_info.summary,
            }
            if dataset_info.snapshot:
                context['dataset']['snapshot'] = {
                    'tag': dataset_info.snapshot.tag,
                    'created': dataset_info.snapshot.created,
                    'size': dataset_info.snapshot.size,
                }

        # Add readme if needed
        if self.requirements.needs_readme:
            context['readme'] = dataset_info.readme

        # Add files if needed
        if self.requirements.needs_files:
            files = self._collect_files(dataset_id, subject_id)
            context['files'] = files
            context['files_by_name'] = {f['filename']: f for f in files}

        # Parse session ID if present
        session_id = parse_session_id(subject_id)
        if session_id:
            context['session_id'] = session_id

        # Add participant data if needed (not implemented yet)
        if self.requirements.needs_participant_data:
            context['participant'] = {}

        return context

    def _collect_files(
        self,
        dataset_id: str,
        subject_id: str
    ) -> List[Dict[str, Any]]:
        """Collect file information for a subject.

        Args:
            dataset_id: Dataset identifier
            subject_id: Subject identifier

        Returns:
            List of file dictionaries
        """
        # Build file paths based on requirements
        file_patterns = (
            self.requirements.required_files +
            self.requirements.optional_files
        )

        if not file_patterns:
            # If no specific files, try to find all files for the subject
            base_path = self.requirements.base_path or ''
            if base_path:
                subject_path = f"{base_path}/{subject_id}"
            else:
                subject_path = subject_id

            # Use cached files if available
            if self._files_cache is not None:
                all_files = [
                    f for path, f in self._files_cache.items()
                    if path.startswith(subject_path)
                ]
            else:
                all_files = self.client.list_dataset_files(
                    dataset_id,
                    prefix=subject_path
                )

            # Convert to FileInfo objects
            file_infos = []
            for file_data in all_files:
                # Check if already has URL (from cache)
                if 'url' in file_data:
                    file_infos.append(file_data)
                else:
                    url = self.client.get_file_url(dataset_id, file_data['path'])
                    file_infos.append({
                        'filename': file_data['filename'],
                        'path': file_data['path'],
                        'url': url,
                        'size': file_data['size']
                    })

            return file_infos

        # Build full paths for specified files
        base_path = self.requirements.base_path or ''
        file_paths = []

        for pattern in file_patterns:
            if base_path:
                full_path = f"{base_path}/{subject_id}/{pattern}"
            else:
                full_path = f"{subject_id}/{pattern}"
            file_paths.append(full_path)

        # Get file information with URLs (use cache if available)
        file_infos = self.client.get_files_with_urls(
            dataset_id,
            file_paths,
            files_cache=self._files_cache
        )

        # Convert to dictionaries
        return [
            {
                'filename': f.filename,
                'path': f.path,
                'url': f.url,
                'size': f.size
            }
            for f in file_infos
        ]

    def _check_required_files(self, files: List[Dict[str, Any]]) -> List[str]:
        """Check if required files are present.

        Args:
            files: List of file dictionaries

        Returns:
            List of missing required file patterns
        """
        if not self.requirements.required_files:
            return []

        file_names = {f['filename'] for f in files}
        missing = []

        for required_pattern in self.requirements.required_files:
            # Extract filename from pattern
            filename = Path(required_pattern).name
            if filename not in file_names:
                missing.append(required_pattern)

        return missing

    def render_template(
        self,
        template_content: str,
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Render the Jinja2 template with the given context.

        Args:
            template_content: Template content as string
            context: Context variables

        Returns:
            Rendered document dictionary
        """
        # Render with Jinja2
        template = Template(template_content)
        rendered_str = template.render(**context)

        # Parse back to dictionary
        rendered_data = json.loads(rendered_str)

        return rendered_data

    def save_document(
        self,
        document: Dict[str, Any],
        subject_id: str
    ) -> Path:
        """Save the generated document to a file.

        Args:
            document: Document dictionary
            subject_id: Subject identifier

        Returns:
            Path to saved file
        """
        # Generate filename with .nvd extension
        filename = f"{subject_id}.nvd"
        output_path = self.output_dir / filename

        # Save to file
        save_json_file(document, output_path)

        return output_path
