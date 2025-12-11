"""Tests for the template analyzer."""

import pytest
import tempfile
from pathlib import Path
import json

from openneuro_crawl.template_analyzer import TemplateAnalyzer, TemplateRequirements


class TestTemplateAnalyzer:
    """Test the TemplateAnalyzer class."""

    @pytest.fixture
    def analyzer(self):
        """Create a TemplateAnalyzer instance."""
        return TemplateAnalyzer()

    @pytest.fixture
    def minimal_template(self):
        """Create a minimal template."""
        return {
            "_config": {
                "name": "Test Template",
                "discovery": {
                    "base_path": "derivatives/test",
                    "subject_pattern": "sub-*"
                },
                "requirements": {
                    "required_files": ["test.nii.gz"],
                    "optional_files": ["optional.nii.gz"]
                }
            },
            "title": "{{ dataset_id }} - {{ subject_id }}",
            "imageOptionsArray": [
                {
                    "name": "{{ file.filename }}",
                    "url": "{{ file.url }}"
                }
            ]
        }

    def test_extract_variables(self, analyzer):
        """Test variable extraction from template string."""
        template_str = json.dumps({
            "title": "{{ dataset_id }} - {{ subject_id }}",
            "version": "{{ version }}"
        })

        variables = analyzer.extract_variables(template_str)

        assert "dataset_id" in variables
        assert "subject_id" in variables
        assert "version" in variables

    def test_build_requirements(self, analyzer):
        """Test building requirements from config and variables."""
        variables = {"dataset_id", "subject_id", "files"}
        config = {
            "name": "Test",
            "discovery": {
                "base_path": "derivatives/test",
                "subject_pattern": "sub-*"
            },
            "requirements": {
                "required_files": ["test.nii.gz"]
            }
        }

        requirements = analyzer.build_requirements(variables, config)

        assert requirements.name == "Test"
        assert requirements.base_path == "derivatives/test"
        assert requirements.subject_pattern == "sub-*"
        assert "test.nii.gz" in requirements.required_files
        assert requirements.needs_files

    def test_analyze_template(self, analyzer, minimal_template):
        """Test analyzing a complete template."""
        with tempfile.TemporaryDirectory() as tmpdir:
            template_path = Path(tmpdir) / "template.json"
            with open(template_path, 'w') as f:
                json.dump(minimal_template, f)

            requirements = analyzer.analyze(template_path)

            assert requirements.name == "Test Template"
            assert requirements.base_path == "derivatives/test"
            assert "dataset_id" in requirements.variables
            assert "subject_id" in requirements.variables
            assert "test.nii.gz" in requirements.required_files

    def test_validate_valid_template(self, analyzer, minimal_template):
        """Test validating a valid template."""
        with tempfile.TemporaryDirectory() as tmpdir:
            template_path = Path(tmpdir) / "template.json"
            with open(template_path, 'w') as f:
                json.dump(minimal_template, f)

            errors = analyzer.validate_template(template_path)

            assert len(errors) == 0

    def test_validate_invalid_json(self, analyzer):
        """Test validating invalid JSON."""
        with tempfile.TemporaryDirectory() as tmpdir:
            template_path = Path(tmpdir) / "invalid.json"
            template_path.write_text("not valid json {")

            errors = analyzer.validate_template(template_path)

            assert len(errors) > 0
            assert any("Invalid JSON" in error for error in errors)

    def test_validate_nonexistent_file(self, analyzer):
        """Test validating nonexistent file."""
        errors = analyzer.validate_template(Path("/nonexistent/template.json"))

        assert len(errors) > 0
        assert any("not found" in error for error in errors)

    def test_get_template_info(self, analyzer, minimal_template):
        """Test getting template information."""
        with tempfile.TemporaryDirectory() as tmpdir:
            template_path = Path(tmpdir) / "template.json"
            with open(template_path, 'w') as f:
                json.dump(minimal_template, f)

            info = analyzer.get_template_info(template_path)

            assert info['name'] == "Test Template"
            assert info['base_path'] == "derivatives/test"
            assert info['subject_pattern'] == "sub-*"
            assert "test.nii.gz" in info['required_files']
            assert "optional.nii.gz" in info['optional_files']
            assert 'dataset_id' in info['variables']

    def test_data_requirements_detection(self, analyzer):
        """Test detection of data requirements from variables."""
        variables = {"dataset", "participant", "files", "readme"}
        requirements = TemplateRequirements(variables=variables)

        assert requirements.needs_dataset_metadata
        assert requirements.needs_participant_data
        assert requirements.needs_files
        assert requirements.needs_readme
