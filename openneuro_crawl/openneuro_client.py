"""GraphQL client for interacting with the OpenNeuro API."""

import json
import pickle
from pathlib import Path
from typing import Any, Dict, List, Optional
from dataclasses import dataclass

import requests

from .utils import get_cache_key, normalize_path


@dataclass
class DatasetSnapshot:
    """Dataset snapshot information."""
    tag: str
    created: str
    size: int


@dataclass
class DatasetInfo:
    """Dataset metadata."""
    id: str
    name: str
    description: Dict[str, Any]
    summary: Dict[str, Any]
    readme: Optional[str] = None
    snapshot: Optional[DatasetSnapshot] = None


@dataclass
class FileInfo:
    """File information."""
    filename: str
    path: str
    url: str
    size: int


class OpenNeuroClient:
    """Client for querying the OpenNeuro GraphQL API."""

    GRAPHQL_ENDPOINT = "https://openneuro.org/crn/graphql"

    def __init__(self, cache_dir: Optional[Path] = None, verbose: bool = False):
        """Initialize the OpenNeuro client.

        Args:
            cache_dir: Directory for caching responses (None to disable caching)
            verbose: Enable verbose logging for file discovery
        """
        self.cache_dir = cache_dir
        self.verbose = verbose
        if cache_dir:
            cache_dir.mkdir(parents=True, exist_ok=True)

    def _get_cache_path(self, cache_key: str) -> Path:
        """Get the cache file path for a given key."""
        if not self.cache_dir:
            raise ValueError("Cache directory not set")
        return self.cache_dir / f"{cache_key}.pkl"

    def _load_from_cache(self, cache_key: str) -> Optional[Any]:
        """Load data from cache if available."""
        if not self.cache_dir:
            return None

        cache_path = self._get_cache_path(cache_key)
        if cache_path.exists():
            try:
                with open(cache_path, 'rb') as f:
                    return pickle.load(f)
            except Exception:
                # Cache corrupted or outdated
                return None
        return None

    def _save_to_cache(self, cache_key: str, data: Any) -> None:
        """Save data to cache."""
        if not self.cache_dir:
            return

        cache_path = self._get_cache_path(cache_key)
        with open(cache_path, 'wb') as f:
            pickle.dump(data, f)

    def _query(self, query: str, variables: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Execute a GraphQL query.

        Args:
            query: GraphQL query string
            variables: Query variables

        Returns:
            Query response data

        Raises:
            requests.RequestException: If the request fails
            ValueError: If the response contains errors
        """
        response = requests.post(
            self.GRAPHQL_ENDPOINT,
            json={'query': query, 'variables': variables or {}},
            headers={'Content-Type': 'application/json'},
            timeout=30
        )

        # Try to parse JSON even if status code indicates error
        try:
            result = response.json()
            if 'errors' in result:
                errors = result['errors']
                error_messages = [e.get('message', str(e)) for e in errors]
                raise ValueError(f"GraphQL errors: {', '.join(error_messages)}")
        except ValueError as e:
            # If we can parse the error, raise it
            if 'GraphQL errors' in str(e):
                raise
            # Otherwise raise HTTP error with response text
            response.raise_for_status()
            raise ValueError(f"Invalid response: {response.text}")

        response.raise_for_status()
        return result.get('data', {})

    def get_dataset_metadata(
        self,
        dataset_id: str
    ) -> DatasetInfo:
        """Get dataset metadata for the latest snapshot.

        Args:
            dataset_id: Dataset identifier (e.g., 'ds004230')

        Returns:
            DatasetInfo object

        Raises:
            ValueError: If dataset not found or query fails
        """
        cache_key = get_cache_key(dataset_id, None, 'metadata')
        cached = self._load_from_cache(cache_key)
        if cached:
            return cached

        query = """
        query GetDataset($datasetId: ID!) {
          dataset(id: $datasetId) {
            id
            latestSnapshot {
              tag
              created
              size
              description {
                Name
                Authors
                License
                DatasetDOI
                Acknowledgements
                HowToAcknowledge
                Funding
                ReferencesAndLinks
              }
              readme
              summary {
                modalities
                subjects
                tasks
                totalFiles
                size
              }
            }
          }
        }
        """

        data = self._query(query, {'datasetId': dataset_id})

        if not data.get('dataset'):
            raise ValueError(f"Dataset {dataset_id} not found")

        dataset = data['dataset']
        snapshot = dataset.get('latestSnapshot', {})

        if not snapshot:
            raise ValueError(f"No snapshots found for dataset {dataset_id}")

        dataset_info = DatasetInfo(
            id=dataset['id'],
            name=snapshot.get('description', {}).get('Name', dataset_id),
            description=snapshot.get('description', {}),
            summary=snapshot.get('summary', {}),
            readme=snapshot.get('readme'),
            snapshot=DatasetSnapshot(
                tag=snapshot.get('tag', 'latest'),
                created=snapshot.get('created', ''),
                size=snapshot.get('size', 0)
            )
        )

        self._save_to_cache(cache_key, dataset_info)
        return dataset_info

    def list_dataset_files(
        self,
        dataset_id: str,
        prefix: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """List all files in the latest snapshot of a dataset.

        Note: OpenNeuro's GraphQL API only returns files at the top level by default.
        This method recursively queries subdirectories using git tree keys to get all files.

        Args:
            dataset_id: Dataset identifier
            prefix: Filter files by path prefix (applied after fetching all files)

        Returns:
            List of file dictionaries with 'filename', 'path', and 'size'
        """
        cache_key = get_cache_key(dataset_id, None, f'files:{prefix or "all"}')
        cached = self._load_from_cache(cache_key)
        if cached:
            return cached

        # Recursively get all files starting from root
        all_files = self._list_files_recursive(dataset_id)

        # Filter by prefix if specified
        if prefix:
            prefix_normalized = prefix.strip('/')
            all_files = [
                f for f in all_files
                if f['path'].startswith(prefix_normalized)
            ]

        self._save_to_cache(cache_key, all_files)
        return all_files

    def _list_files_recursive(
        self,
        dataset_id: str,
        tree_key: str = '',
        current_path: str = '',
        _depth: int = 0
    ) -> List[Dict[str, Any]]:
        """Recursively list files in a directory and all subdirectories.

        Args:
            dataset_id: Dataset identifier
            tree_key: Git tree key for the directory to query (empty for root)
            current_path: Current directory path for building full file paths
            _depth: Internal recursion depth counter for logging

        Returns:
            List of file dictionaries with 'filename', 'path', and 'size'
        """
        indent = "  " * _depth
        if self.verbose:
            print(f"{indent}Querying: {current_path or '<root>'} (depth={_depth})")

        query = """
        query GetFiles($datasetId: ID!, $tree: String) {
          dataset(id: $datasetId) {
            latestSnapshot {
              files(tree: $tree) {
                key
                filename
                size
                directory
              }
            }
          }
        }
        """

        # Use the tree key (git hash) to navigate to specific directory
        variables = {'datasetId': dataset_id}
        if tree_key:
            variables['tree'] = tree_key

        data = self._query(query, variables)

        if not data.get('dataset'):
            raise ValueError(f"Dataset {dataset_id} not found")

        snapshot_data = data['dataset'].get('latestSnapshot')
        if not snapshot_data:
            raise ValueError(f"No snapshots found for dataset {dataset_id}")

        files_data = snapshot_data.get('files', [])
        all_files = []
        subdirs = []
        file_count = 0

        for file_info in files_data:
            filename = file_info.get('filename', '')
            is_directory = file_info.get('directory', False)

            # Skip hidden files/directories
            if filename.startswith('.'):
                continue

            # Build full path
            if current_path:
                path = f"{current_path}/{filename}"
            else:
                path = filename

            if is_directory:
                subdirs.append((filename, file_info.get('key', ''), path))
            else:
                # This is a file
                all_files.append({
                    'filename': filename,
                    'path': path,
                    'size': file_info.get('size', 0)
                })
                file_count += 1

        if self.verbose:
            print(f"{indent}  Found: {file_count} files, {len(subdirs)} subdirectories")

        # Process subdirectories
        for i, (dirname, tree_key, path) in enumerate(subdirs, 1):
            if tree_key:
                try:
                    subdir_files = self._list_files_recursive(
                        dataset_id,
                        tree_key=tree_key,
                        current_path=path,
                        _depth=_depth + 1
                    )
                    all_files.extend(subdir_files)
                except Exception as e:
                    if self.verbose:
                        print(f"{indent}  ⚠️  Failed to query {dirname}: {e}")

        if self.verbose:
            print(f"{indent}  Total from {current_path or '<root>'}: {len(all_files)} files")
        return all_files

    def _navigate_to_path(
        self,
        dataset_id: str,
        target_path: str
    ) -> Optional[str]:
        """Navigate to a specific path and return its tree key.

        Args:
            dataset_id: Dataset identifier
            target_path: Path to navigate to (e.g., "derivatives/freesurfer")

        Returns:
            Tree key for the target path, or None if not found
        """
        parts = [p for p in target_path.strip('/').split('/') if p]

        # Start at root
        current_key = ''
        current_path = ''

        for part in parts:
            # Query current level
            query = """
            query GetFiles($datasetId: ID!, $tree: String) {
              dataset(id: $datasetId) {
                latestSnapshot {
                  files(tree: $tree) {
                    key
                    filename
                    directory
                  }
                }
              }
            }
            """

            variables = {'datasetId': dataset_id}
            if current_key:
                variables['tree'] = current_key

            data = self._query(query, variables)

            if not data.get('dataset'):
                return None

            snapshot_data = data['dataset'].get('latestSnapshot')
            if not snapshot_data:
                return None

            files_data = snapshot_data.get('files', [])

            # Find the directory we're looking for
            found = False
            for file_info in files_data:
                if file_info.get('filename') == part and file_info.get('directory'):
                    current_key = file_info.get('key', '')
                    current_path = f"{current_path}/{part}" if current_path else part
                    if self.verbose:
                        print(f"  Navigated to: {current_path}")
                    found = True
                    break

            if not found:
                if self.verbose:
                    print(f"  Path not found: {current_path}/{part}")
                return None

        return current_key

    def list_specific_files_for_subjects(
        self,
        dataset_id: str,
        base_path: str,
        subject_ids: List[str],
        file_patterns: List[str]
    ) -> List[Dict[str, Any]]:
        """List only specific files for subjects (most efficient - no recursion needed).

        Args:
            dataset_id: Dataset identifier
            base_path: Base path to start from (e.g., "derivatives/freesurfer")
            subject_ids: List of subject IDs (e.g., ["sub-SM07", "sub-SM08"])
            file_patterns: List of file paths relative to subject (e.g., ["mri/orig.mgz", "mri/aseg.mgz"])

        Returns:
            List of file dictionaries with 'filename', 'path', and 'size'
        """
        if self.verbose:
            print(f"Fetching {len(file_patterns)} specific files for {len(subject_ids)} subjects...")

        all_files = []

        for subject_id in subject_ids:
            if self.verbose:
                print(f"  Processing {subject_id}...")

            for file_pattern in file_patterns:
                # Build full path: base_path/subject_id/file_pattern
                if base_path:
                    full_path = f"{base_path}/{subject_id}/{file_pattern}"
                else:
                    full_path = f"{subject_id}/{file_pattern}"

                # Navigate to the directory containing the file
                parts = full_path.split('/')
                file_name = parts[-1]
                dir_path = '/'.join(parts[:-1]) if len(parts) > 1 else ''

                # Navigate to the directory
                if dir_path:
                    dir_key = self._navigate_to_path(dataset_id, dir_path)
                    if dir_key is None:
                        if self.verbose:
                            print(f"    Directory not found: {dir_path}")
                        continue
                else:
                    dir_key = ''

                # Query files in that directory
                query = """
                query GetFiles($datasetId: ID!, $tree: String) {
                  dataset(id: $datasetId) {
                    latestSnapshot {
                      files(tree: $tree) {
                        filename
                        size
                        directory
                      }
                    }
                  }
                }
                """

                variables = {'datasetId': dataset_id}
                if dir_key:
                    variables['tree'] = dir_key

                try:
                    data = self._query(query, variables)
                    files_data = data.get('dataset', {}).get('latestSnapshot', {}).get('files', [])

                    # Find the specific file
                    for file_info in files_data:
                        if file_info.get('filename') == file_name and not file_info.get('directory'):
                            all_files.append({
                                'filename': file_name,
                                'path': full_path,
                                'size': file_info.get('size', 0)
                            })
                            if self.verbose:
                                print(f"    Found: {file_name}")
                            break
                except Exception as e:
                    if self.verbose:
                        print(f"    Error querying {full_path}: {e}")

        if self.verbose:
            print(f"Total files fetched: {len(all_files)}")

        return all_files

    def list_files_for_subjects(
        self,
        dataset_id: str,
        base_path: str,
        subject_ids: List[str]
    ) -> List[Dict[str, Any]]:
        """List files for specific subjects only (much faster than full scan).

        Args:
            dataset_id: Dataset identifier
            base_path: Base path to start from (e.g., "derivatives/freesurfer")
            subject_ids: List of subject IDs to query (e.g., ["sub-SM07", "sub-SM08"])

        Returns:
            List of file dictionaries with 'filename', 'path', and 'size'
        """
        if self.verbose:
            print(f"Discovering files for {len(subject_ids)} subjects in {base_path or 'root'}...")

        # Navigate to base path
        base_key = ''
        if base_path:
            base_key = self._navigate_to_path(dataset_id, base_path)
            if base_key is None:
                if self.verbose:
                    print(f"  Base path not found: {base_path}")
                return []

        # Query the base path to find subject directories
        query = """
        query GetFiles($datasetId: ID!, $tree: String) {
          dataset(id: $datasetId) {
            latestSnapshot {
              files(tree: $tree) {
                key
                filename
                directory
              }
            }
          }
        }
        """

        variables = {'datasetId': dataset_id}
        if base_key:
            variables['tree'] = base_key

        data = self._query(query, variables)

        if not data.get('dataset'):
            return []

        snapshot_data = data['dataset'].get('latestSnapshot')
        if not snapshot_data:
            return []

        files_data = snapshot_data.get('files', [])

        # Find only the requested subject directories
        all_files = []
        for file_info in files_data:
            filename = file_info.get('filename', '')

            # Check if this is one of our requested subjects
            if filename in subject_ids and file_info.get('directory'):
                subject_key = file_info.get('key', '')
                subject_path = f"{base_path}/{filename}" if base_path else filename

                if self.verbose:
                    print(f"  Querying subject: {filename}")

                # Recursively get all files for this subject
                subject_files = self._list_files_recursive(
                    dataset_id,
                    tree_key=subject_key,
                    current_path=subject_path,
                    _depth=0
                )
                all_files.extend(subject_files)

        if self.verbose:
            print(f"Total files for {len(subject_ids)} subjects: {len(all_files)}")

        return all_files

    def get_file_url(
        self,
        dataset_id: str,
        file_path: str
    ) -> str:
        """Get the download URL for a specific file in the latest snapshot.

        Args:
            dataset_id: Dataset identifier
            file_path: Path to the file within the dataset

        Returns:
            S3 URL for the file
        """
        # Normalize the file path
        file_path = normalize_path(file_path)

        # OpenNeuro S3 URLs don't include the version in the path
        # The version is handled via S3 versioning (versionId query parameter)
        # Format: https://s3.amazonaws.com/openneuro.org/{dataset_id}/{file_path}
        base_url = f"https://s3.amazonaws.com/openneuro.org/{dataset_id}"
        url = f"{base_url}/{file_path}"
        return url

    def get_files_with_urls(
        self,
        dataset_id: str,
        file_paths: List[str],
        files_cache: Optional[Dict[str, Dict[str, Any]]] = None
    ) -> List[FileInfo]:
        """Get file information with URLs for multiple files in the latest snapshot.

        Args:
            dataset_id: Dataset identifier
            file_paths: List of file paths
            files_cache: Optional pre-fetched files cache

        Returns:
            List of FileInfo objects
        """
        # Get all files to get size information (use cache if available)
        if files_cache is not None:
            files_dict = files_cache
        else:
            all_files = self.list_dataset_files(dataset_id)
            files_dict = {normalize_path(f['path']): f for f in all_files}

        file_infos = []
        for file_path in file_paths:
            normalized_path = normalize_path(file_path)
            file_data = files_dict.get(normalized_path)

            if file_data:
                # Use cached URL if available, otherwise generate it
                url = file_data.get('url') or self.get_file_url(dataset_id, file_path)
                file_infos.append(FileInfo(
                    filename=file_data['filename'],
                    path=file_data['path'],
                    url=url,
                    size=file_data['size']
                ))

        return file_infos

    def discover_subjects(
        self,
        dataset_id: str,
        base_path: str = '',
        subject_pattern: str = 'sub-*'
    ) -> List[str]:
        """Discover subject IDs in the latest snapshot of a dataset.

        According to BIDS spec, subjects are directories at a predictable level,
        so we can discover them without recursively scanning all files.

        Args:
            dataset_id: Dataset identifier
            base_path: Base path to search within (e.g., "derivatives/freesurfer")
            subject_pattern: Pattern for subject directories (e.g., 'sub-*')

        Returns:
            List of subject IDs (e.g., ['sub-01', 'sub-02'])
        """
        if self.verbose:
            print(f"Discovering subjects in {base_path or 'root'}...")

        # Navigate to base path if specified
        base_key = ''
        if base_path:
            base_key = self._navigate_to_path(dataset_id, base_path)
            if base_key is None:
                if self.verbose:
                    print(f"  Base path not found: {base_path}")
                return []

        # Query the directory to find subject directories
        query = """
        query GetFiles($datasetId: ID!, $tree: String) {
          dataset(id: $datasetId) {
            latestSnapshot {
              files(tree: $tree) {
                filename
                directory
              }
            }
          }
        }
        """

        variables = {'datasetId': dataset_id}
        if base_key:
            variables['tree'] = base_key

        data = self._query(query, variables)

        if not data.get('dataset'):
            return []

        snapshot_data = data['dataset'].get('latestSnapshot')
        if not snapshot_data:
            return []

        files_data = snapshot_data.get('files', [])

        # Find directories matching the subject pattern
        import re
        pattern = subject_pattern.replace('*', r'([a-zA-Z0-9]+)')

        subjects = []
        for file_info in files_data:
            filename = file_info.get('filename', '')
            is_directory = file_info.get('directory', False)

            # Check if this is a directory matching the subject pattern
            if is_directory:
                match = re.match(pattern, filename)
                if match:
                    subjects.append(filename)

        if self.verbose:
            print(f"  Found {len(subjects)} subjects")

        return sorted(subjects)

    def get_participant_data(
        self,
        dataset_id: str
    ) -> Optional[Dict[str, Dict[str, Any]]]:
        """Get participant data from participants.tsv if available in the latest snapshot.

        Args:
            dataset_id: Dataset identifier

        Returns:
            Dictionary mapping participant_id to participant data, or None if not available
        """
        # Check if participants.tsv exists
        files = self.list_dataset_files(dataset_id)
        participants_file = None

        for file_info in files:
            if file_info['path'].endswith('participants.tsv'):
                participants_file = file_info
                break

        if not participants_file:
            return None

        # Download and parse the TSV
        # Note: This is a simplified implementation
        # In production, you'd want to actually download and parse the file
        # For now, we'll return None
        # TODO: Implement TSV parsing
        return None
