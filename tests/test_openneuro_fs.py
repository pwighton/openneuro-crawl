"""Tests for the OpenNeuro FreeSurfer discovery module."""

import pytest

from openneuro_crawl.openneuro_fs import DatasetResult, DatasetError


class TestDatasetResult:
    """Tests for DatasetResult dataclass."""

    def test_creation(self):
        """Test creating a DatasetResult."""
        result = DatasetResult(
            dataset_id="ds004731",
            name="Test Dataset",
            url="https://openneuro.org/datasets/ds004731",
            num_participants=10,
            num_sessions=2
        )
        assert result.dataset_id == "ds004731"
        assert result.name == "Test Dataset"
        assert result.url == "https://openneuro.org/datasets/ds004731"
        assert result.num_participants == 10
        assert result.num_sessions == 2

    def test_single_session(self):
        """Test DatasetResult with single session."""
        result = DatasetResult(
            dataset_id="ds001234",
            name="Single Session Dataset",
            url="https://openneuro.org/datasets/ds001234",
            num_participants=5,
            num_sessions=1
        )
        assert result.num_sessions == 1


class TestDatasetError:
    """Tests for DatasetError dataclass."""

    def test_creation(self):
        """Test creating a DatasetError."""
        error = DatasetError(
            dataset_id="ds004731",
            error="Connection timeout",
            timestamp="2024-01-15T10:30:00"
        )
        assert error.dataset_id == "ds004731"
        assert error.error == "Connection timeout"
        assert error.timestamp == "2024-01-15T10:30:00"


class TestOpenNeuroFSDiscovery:
    """Tests for OpenNeuroFSDiscovery class."""

    def test_default_derivatives_path(self):
        """Test default derivatives path."""
        from openneuro_crawl.openneuro_fs import OpenNeuroFSDiscovery
        discovery = OpenNeuroFSDiscovery()
        assert discovery.derivatives_path == "derivatives/freesurfer"

    def test_custom_derivatives_path(self):
        """Test custom derivatives path."""
        from openneuro_crawl.openneuro_fs import OpenNeuroFSDiscovery
        discovery = OpenNeuroFSDiscovery(derivatives_path="derivatives/freesurfer-7.3.2")
        assert discovery.derivatives_path == "derivatives/freesurfer-7.3.2"

    def test_retry_settings(self):
        """Test retry configuration."""
        from openneuro_crawl.openneuro_fs import OpenNeuroFSDiscovery
        discovery = OpenNeuroFSDiscovery(max_retries=5, retry_delay=10.0)
        assert discovery.max_retries == 5
        assert discovery.retry_delay == 10.0

    def test_verbose_setting(self):
        """Test verbose setting."""
        from openneuro_crawl.openneuro_fs import OpenNeuroFSDiscovery
        discovery = OpenNeuroFSDiscovery(verbose=True)
        assert discovery.verbose is True

    def test_openneuro_base_url(self):
        """Test OpenNeuro base URL constant."""
        from openneuro_crawl.openneuro_fs import OpenNeuroFSDiscovery
        assert OpenNeuroFSDiscovery.OPENNEURO_BASE_URL == "https://openneuro.org/datasets"

    def test_graphql_endpoint(self):
        """Test GraphQL endpoint constant."""
        from openneuro_crawl.openneuro_fs import OpenNeuroFSDiscovery
        assert OpenNeuroFSDiscovery.GRAPHQL_ENDPOINT == "https://openneuro.org/crn/graphql"
