"""Tests for utility functions."""

import pytest
from pathlib import Path
import tempfile
import json

from openneuro_crawl.utils import (
    load_json_file,
    save_json_file,
    extract_jinja2_variables,
    get_cache_key,
    normalize_path,
    match_pattern,
    parse_subject_id,
    parse_session_id
)


class TestJsonOperations:
    """Test JSON file operations."""

    def test_save_and_load_json(self):
        """Test saving and loading JSON files."""
        with tempfile.TemporaryDirectory() as tmpdir:
            data = {"key": "value", "number": 42}
            file_path = Path(tmpdir) / "test.json"

            save_json_file(data, file_path)
            loaded_data = load_json_file(file_path)

            assert loaded_data == data

    def test_load_invalid_json(self):
        """Test loading invalid JSON raises ValueError."""
        with tempfile.TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "invalid.json"
            file_path.write_text("not valid json {")

            with pytest.raises(ValueError, match="Invalid JSON"):
                load_json_file(file_path)

    def test_load_nonexistent_file(self):
        """Test loading nonexistent file raises FileNotFoundError."""
        with pytest.raises(FileNotFoundError):
            load_json_file(Path("/nonexistent/file.json"))


class TestJinja2VariableExtraction:
    """Test Jinja2 variable extraction."""

    def test_simple_variables(self):
        """Test extracting simple variables."""
        template = "{{ foo }} and {{ bar }}"
        variables = extract_jinja2_variables(template)
        assert variables == {"foo", "bar"}

    def test_object_attributes(self):
        """Test extracting object attributes."""
        template = "{{ obj.attr }} and {{ obj['key'] }}"
        variables = extract_jinja2_variables(template)
        assert "obj" in variables

    def test_for_loops(self):
        """Test extracting variables from for loops."""
        template = "{% for item in items %}{{ item }}{% endfor %}"
        variables = extract_jinja2_variables(template)
        assert "items" in variables

    def test_if_statements(self):
        """Test extracting variables from if statements."""
        template = "{% if condition %}yes{% endif %}"
        variables = extract_jinja2_variables(template)
        assert "condition" in variables

    def test_excludes_keywords(self):
        """Test that Jinja2 keywords are excluded."""
        template = "{% for item in collection %}{% if item %}{{ item }}{% endif %}{% endfor %}"
        variables = extract_jinja2_variables(template)
        assert "for" not in variables
        assert "if" not in variables
        assert "in" not in variables


class TestCaching:
    """Test caching utilities."""

    def test_cache_key_generation(self):
        """Test cache key generation."""
        key1 = get_cache_key("ds001", "1.0.0", "metadata")
        key2 = get_cache_key("ds001", "1.0.0", "metadata")
        key3 = get_cache_key("ds001", "2.0.0", "metadata")

        assert key1 == key2
        assert key1 != key3

    def test_cache_key_with_none_version(self):
        """Test cache key with None version."""
        key = get_cache_key("ds001", None, "metadata")
        assert isinstance(key, str)
        assert len(key) > 0


class TestPathOperations:
    """Test path operation utilities."""

    def test_normalize_path(self):
        """Test path normalization."""
        assert normalize_path("/path/to/file") == "path/to/file"
        assert normalize_path("path/to/file/") == "path/to/file"
        assert normalize_path("path//to///file") == "path/to/file"

    def test_match_pattern(self):
        """Test pattern matching."""
        assert match_pattern("sub-01", "sub-*")
        assert match_pattern("sub-PS19", "sub-*")
        assert not match_pattern("ses-01", "sub-*")
        assert match_pattern("file.txt", "*.txt")

    def test_parse_subject_id(self):
        """Test subject ID parsing."""
        assert parse_subject_id("derivatives/freesurfer/sub-01/mri/orig.mgz") == "sub-01"
        assert parse_subject_id("sub-PS19/anat/T1w.nii.gz") == "sub-PS19"
        assert parse_subject_id("no_subject_here") is None

    def test_parse_session_id(self):
        """Test session ID parsing."""
        assert parse_session_id("sub-01/ses-01/anat/T1w.nii.gz") == "ses-01"
        assert parse_session_id("sub-01/ses-baseline/func/bold.nii.gz") == "ses-baseline"
        assert parse_session_id("sub-01/anat/T1w.nii.gz") is None
