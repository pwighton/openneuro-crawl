"""Template analyzer for extracting requirements from Jinja2 templates."""

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set
from dataclasses import dataclass, field

from jinja2 import Environment, meta

from .utils import load_json_file, extract_jinja2_variables


@dataclass
class TemplateRequirements:
    """Requirements extracted from a template."""

    # Variables used in the template
    variables: Set[str] = field(default_factory=set)

    # Configuration from _config section
    name: Optional[str] = None
    base_path: Optional[str] = None
    subject_pattern: str = "sub-*"
    session_pattern: Optional[str] = None

    # File requirements
    required_files: List[str] = field(default_factory=list)
    optional_files: List[str] = field(default_factory=list)

    # Data requirements (derived from variables)
    needs_dataset_metadata: bool = False
    needs_participant_data: bool = False
    needs_files: bool = False
    needs_readme: bool = False

    def __post_init__(self):
        """Derive data requirements from variables."""
        for var in self.variables:
            if var.startswith('dataset'):
                self.needs_dataset_metadata = True
            if var == 'participant':
                self.needs_participant_data = True
            if var in {'files', 'files_by_name'}:
                self.needs_files = True
            if var == 'readme':
                self.needs_readme = True


class TemplateAnalyzer:
    """Analyze Jinja2 templates to extract data requirements."""

    def __init__(self):
        """Initialize the template analyzer."""
        self.env = Environment()

    def analyze(self, template_path: Path) -> TemplateRequirements:
        """Parse template and return data requirements.

        Args:
            template_path: Path to the template file

        Returns:
            TemplateRequirements object with extracted requirements

        Raises:
            ValueError: If template is invalid
        """
        # Load template as raw text
        with open(template_path, 'r', encoding='utf-8') as f:
            template_content = f.read()

        # Try to extract _config section
        config = {}
        try:
            # Attempt to load as JSON to get _config
            template_data = json.loads(template_content)
            config = template_data.pop('_config', {})
            # Use the data without _config for variable extraction
            template_str = json.dumps(template_data)
        except json.JSONDecodeError:
            # If JSON parsing fails (due to Jinja2 control structures),
            # try to extract _config manually and use full content for variables
            # Try to find and extract the _config object
            # This regex attempts to match nested braces
            config_match = re.search(
                r'"_config"\s*:\s*\{([^{}]|\{[^{}]*\})*\}',
                template_content,
                re.DOTALL
            )
            if config_match:
                try:
                    config_str = config_match.group(0)
                    # Wrap in braces to make it valid JSON
                    config_json = '{' + config_str + '}'
                    parsed = json.loads(config_json)
                    config = parsed.get('_config', {})
                except:
                    # If extraction fails, continue with empty config
                    pass
            # Use full template for variable extraction
            template_str = template_content

        # Extract variables
        variables = self.extract_variables(template_str)

        # Build requirements from config and variables
        requirements = self.build_requirements(variables, config)

        return requirements

    def extract_variables(self, content: str) -> Set[str]:
        """Extract all Jinja2 variables used in the template.

        Args:
            content: Template content as string

        Returns:
            Set of variable names
        """
        # Use jinja2's built-in meta module for accurate parsing
        try:
            ast = self.env.parse(content)
            variables = meta.find_undeclared_variables(ast)
        except Exception:
            # Fallback to regex-based extraction
            variables = extract_jinja2_variables(content)

        return variables

    def build_requirements(
        self,
        variables: Set[str],
        config: Dict[str, Any]
    ) -> TemplateRequirements:
        """Determine what GraphQL queries are needed.

        Args:
            variables: Set of variable names used in template
            config: Configuration dictionary from _config section

        Returns:
            TemplateRequirements object
        """
        requirements = TemplateRequirements(variables=variables)

        # Extract configuration
        requirements.name = config.get('name')

        # Discovery configuration
        discovery = config.get('discovery', {})
        requirements.base_path = discovery.get('base_path', '')
        requirements.subject_pattern = discovery.get('subject_pattern', 'sub-*')
        requirements.session_pattern = discovery.get('session_pattern')

        # File requirements
        file_reqs = config.get('requirements', {})
        requirements.required_files = file_reqs.get('required_files', [])
        requirements.optional_files = file_reqs.get('optional_files', [])

        return requirements

    def validate_template(self, template_path: Path) -> List[str]:
        """Validate template syntax and structure.

        Args:
            template_path: Path to the template file

        Returns:
            List of validation errors (empty if valid)
        """
        errors = []

        # Check if file exists
        if not template_path.exists():
            return [f"Template file not found: {template_path}"]

        # Load template as raw text first
        try:
            with open(template_path, 'r', encoding='utf-8') as f:
                template_content = f.read()
        except Exception as e:
            return [f"Could not read template file: {e}"]

        # Check if template contains Jinja2 control structures
        has_jinja_control = (
            '{%' in template_content or
            '{#' in template_content
        )

        if has_jinja_control:
            # For templates with Jinja2 control structures,
            # we can only validate the Jinja2 syntax, not the JSON structure
            try:
                self.env.parse(template_content)
            except Exception as e:
                errors.append(f"Invalid Jinja2 syntax: {e}")
        else:
            # For simple templates, validate as JSON
            try:
                template_data = json.loads(template_content)

                # Check for required Niivue fields
                if '_config' in template_data:
                    # Remove config for Niivue validation
                    template_data.pop('_config')

                # Validate Jinja2 syntax for variable substitution
                template_str = json.dumps(template_data)
                try:
                    self.env.parse(template_str)
                except Exception as e:
                    errors.append(f"Invalid Jinja2 syntax: {e}")

            except json.JSONDecodeError as e:
                errors.append(f"Invalid JSON: {e}")

        return errors

    def get_template_info(self, template_path: Path) -> Dict[str, Any]:
        """Get summary information about a template.

        Args:
            template_path: Path to the template file

        Returns:
            Dictionary with template information
        """
        try:
            requirements = self.analyze(template_path)

            return {
                'name': requirements.name,
                'variables': sorted(requirements.variables),
                'base_path': requirements.base_path,
                'subject_pattern': requirements.subject_pattern,
                'session_pattern': requirements.session_pattern,
                'required_files': requirements.required_files,
                'optional_files': requirements.optional_files,
                'data_requirements': {
                    'dataset_metadata': requirements.needs_dataset_metadata,
                    'participant_data': requirements.needs_participant_data,
                    'files': requirements.needs_files,
                    'readme': requirements.needs_readme,
                }
            }
        except Exception as e:
            return {'error': str(e)}
