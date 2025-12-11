"""Tests for the OpenNeuro client."""

import pytest
from pathlib import Path
import tempfile
from unittest.mock import Mock, patch

from openneuro_crawl.openneuro_client import (
    OpenNeuroClient,
    DatasetInfo,
    DatasetSnapshot,
    FileInfo
)


class TestOpenNeuroClient:
    """Test the OpenNeuroClient class."""

    @pytest.fixture
    def client(self):
        """Create an OpenNeuroClient instance without caching."""
        return OpenNeuroClient(cache_dir=None)

    @pytest.fixture
    def client_with_cache(self):
        """Create an OpenNeuroClient instance with caching."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield OpenNeuroClient(cache_dir=Path(tmpdir))

    @pytest.fixture
    def mock_dataset_response(self):
        """Mock dataset metadata response."""
        return {
            "dataset": {
                "id": "ds004230",
                "latestSnapshot": {
                    "tag": "2.3.1",
                    "created": "2023-01-01",
                    "size": 1000000,
                    "description": {
                        "Name": "Test Dataset",
                        "Authors": ["Author 1", "Author 2"],
                        "License": "CC0"
                    },
                    "readme": "This is a test dataset",
                    "summary": {
                        "modalities": ["T1w"],
                        "subjects": 10,
                        "totalFiles": 100,
                        "size": 1000000
                    }
                }
            }
        }

    @pytest.fixture
    def mock_files_response(self):
        """Mock files listing response."""
        return {
            "dataset": {
                "latestSnapshot": {
                    "files": [
                        {
                            "filename": "orig.mgz",
                            "directory": "derivatives/freesurfer/sub-01/mri",
                            "size": 12345
                        },
                        {
                            "filename": "aseg.mgz",
                            "directory": "derivatives/freesurfer/sub-01/mri",
                            "size": 23456
                        }
                    ]
                }
            }
        }

    def test_get_dataset_metadata(self, client, mock_dataset_response):
        """Test getting dataset metadata."""
        with patch.object(client, '_query', return_value=mock_dataset_response):
            metadata = client.get_dataset_metadata("ds004230")

            assert metadata.id == "ds004230"
            assert metadata.name == "Test Dataset"
            assert metadata.snapshot.tag == "2.3.1"
            assert metadata.readme == "This is a test dataset"

    def test_get_dataset_metadata_not_found(self, client):
        """Test getting metadata for nonexistent dataset."""
        with patch.object(client, '_query', return_value={}):
            with pytest.raises(ValueError, match="not found"):
                client.get_dataset_metadata("ds999999")

    def test_list_dataset_files(self, client, mock_files_response):
        """Test listing dataset files."""
        with patch.object(client, '_query', return_value=mock_files_response):
            files = client.list_dataset_files("ds004230")

            assert len(files) == 2
            assert files[0]['filename'] == "orig.mgz"
            assert files[0]['path'] == "derivatives/freesurfer/sub-01/mri/orig.mgz"
            assert files[0]['size'] == 12345

    def test_list_dataset_files_with_prefix(self, client, mock_files_response):
        """Test listing files with prefix filter."""
        with patch.object(client, '_query', return_value=mock_files_response):
            files = client.list_dataset_files("ds004230", prefix="derivatives/freesurfer/sub-01")

            assert len(files) == 2

    def test_list_dataset_files_with_non_matching_prefix(self, client, mock_files_response):
        """Test listing files with non-matching prefix."""
        with patch.object(client, '_query', return_value=mock_files_response):
            files = client.list_dataset_files("ds004230", prefix="derivatives/fmriprep")

            assert len(files) == 0

    def test_get_file_url(self, client, mock_dataset_response):
        """Test getting file URL."""
        with patch.object(client, 'get_dataset_metadata') as mock_metadata:
            mock_metadata.return_value = DatasetInfo(
                id="ds004230",
                name="Test",
                description={},
                summary={},
                snapshot=DatasetSnapshot(tag="2.3.1", created="", size=0)
            )

            url = client.get_file_url("ds004230", "sub-01/anat/T1w.nii.gz")

            assert "s3.amazonaws.com" in url
            assert "ds004230" in url
            assert "2.3.1" in url
            assert "sub-01/anat/T1w.nii.gz" in url

    def test_discover_subjects(self, client):
        """Test discovering subjects."""
        mock_files = [
            {"path": "derivatives/freesurfer/sub-01/mri/orig.mgz", "filename": "orig.mgz", "size": 100},
            {"path": "derivatives/freesurfer/sub-02/mri/orig.mgz", "filename": "orig.mgz", "size": 100},
            {"path": "derivatives/freesurfer/sub-03/mri/aseg.mgz", "filename": "aseg.mgz", "size": 100}
        ]

        with patch.object(client, 'list_dataset_files', return_value=mock_files):
            subjects = client.discover_subjects(
                "ds004230",
                base_path="derivatives/freesurfer",
                subject_pattern="sub-*"
            )

            assert len(subjects) == 3
            assert "sub-01" in subjects
            assert "sub-02" in subjects
            assert "sub-03" in subjects

    def test_caching(self, client_with_cache, mock_dataset_response):
        """Test that caching works."""
        with patch.object(client_with_cache, '_query', return_value=mock_dataset_response) as mock_query:
            # First call should hit the API
            metadata1 = client_with_cache.get_dataset_metadata("ds004230")

            # Second call should use cache
            metadata2 = client_with_cache.get_dataset_metadata("ds004230")

            # Query should only be called once
            assert mock_query.call_count == 1

            # Results should be the same
            assert metadata1.id == metadata2.id
            assert metadata1.name == metadata2.name

    def test_normalize_path_in_file_operations(self, client):
        """Test that paths are normalized in file operations."""
        url1 = client.get_file_url("ds001", "/path/to/file", version="1.0.0")
        url2 = client.get_file_url("ds001", "path/to/file/", version="1.0.0")

        # Both should produce the same URL (paths are normalized)
        assert url1 == url2
