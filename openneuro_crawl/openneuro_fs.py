"""OpenNeuro FreeSurfer dataset discovery tool.

This module discovers OpenNeuro datasets that contain FreeSurfer derivatives
and reports participant/session counts.
"""

import csv
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterator, List, Optional

import requests


@dataclass
class DatasetResult:
    """Result for a single dataset with FreeSurfer derivatives."""
    dataset_id: str
    name: str
    url: str
    num_participants: int
    num_sessions: int


@dataclass
class DatasetError:
    """Error information for a failed dataset query."""
    dataset_id: str
    error: str
    timestamp: str


class OpenNeuroFSDiscovery:
    """Discovers OpenNeuro datasets with FreeSurfer derivatives."""

    GRAPHQL_ENDPOINT = "https://openneuro.org/crn/graphql"
    OPENNEURO_BASE_URL = "https://openneuro.org/datasets"

    def __init__(
        self,
        derivatives_path: str = "derivatives/freesurfer",
        verbose: bool = False,
        max_retries: int = 3,
        retry_delay: float = 5.0,
    ):
        """Initialize the discovery tool.

        Args:
            derivatives_path: Path to FreeSurfer derivatives within datasets
            verbose: Enable verbose output
            max_retries: Maximum number of retries for failed requests
            retry_delay: Delay in seconds between retries
        """
        self.derivatives_path = derivatives_path
        self.verbose = verbose
        self.max_retries = max_retries
        self.retry_delay = retry_delay

    def _log(self, message: str) -> None:
        """Log a message if verbose mode is enabled."""
        if self.verbose:
            print(message)

    def _query(
        self,
        query: str,
        variables: Optional[dict] = None
    ) -> dict:
        """Execute a GraphQL query with retry logic.

        Args:
            query: GraphQL query string
            variables: Query variables

        Returns:
            Query response data

        Raises:
            requests.RequestException: If all retries fail
            ValueError: If the response contains errors
        """
        last_error = None

        for attempt in range(self.max_retries):
            try:
                response = requests.post(
                    self.GRAPHQL_ENDPOINT,
                    json={'query': query, 'variables': variables or {}},
                    headers={'Content-Type': 'application/json'},
                    timeout=30
                )

                result = response.json()
                if 'errors' in result:
                    errors = result['errors']
                    error_messages = [e.get('message', str(e)) for e in errors]
                    raise ValueError(f"GraphQL errors: {', '.join(error_messages)}")

                response.raise_for_status()
                return result.get('data', {})

            except (requests.RequestException, ValueError) as e:
                last_error = e
                if attempt < self.max_retries - 1:
                    self._log(f"  Retry {attempt + 1}/{self.max_retries} after error: {e}")
                    time.sleep(self.retry_delay)

        raise last_error

    def list_all_datasets(self) -> Iterator[dict]:
        """List all datasets on OpenNeuro using cursor-based pagination.

        Yields:
            Dataset info dictionaries with id and name
        """
        query = """
        query GetDatasets($cursor: String) {
          datasets(first: 25, after: $cursor) {
            edges {
              node {
                id
                latestSnapshot {
                  description {
                    Name
                  }
                }
              }
            }
            pageInfo {
              hasNextPage
              endCursor
            }
          }
        }
        """

        cursor = None
        page = 1

        while True:
            self._log(f"Fetching dataset list page {page}...")

            try:
                data = self._query(query, {'cursor': cursor})
            except ValueError as e:
                # "Not Found" during pagination likely means we've reached the end
                # or the cursor became invalid - treat as end of list
                if "Not Found" in str(e):
                    self._log(f"Pagination ended (received Not Found on page {page})")
                    break
                raise

            datasets_data = data.get('datasets', {})
            edges = datasets_data.get('edges', [])

            # If we get an empty page, we've reached the end
            if not edges:
                self._log(f"Pagination ended (empty page {page})")
                break

            for edge in edges:
                node = edge.get('node', {})
                dataset_id = node.get('id')
                if dataset_id:
                    snapshot = node.get('latestSnapshot') or {}
                    description = snapshot.get('description') or {}
                    name = description.get('Name') or dataset_id
                    yield {
                        'id': dataset_id,
                        'name': name
                    }

            page_info = datasets_data.get('pageInfo', {})
            if not page_info.get('hasNextPage'):
                break

            cursor = page_info.get('endCursor')
            page += 1

    def _navigate_to_path(
        self,
        dataset_id: str,
        target_path: str
    ) -> Optional[str]:
        """Navigate to a specific path and return its tree key.

        Args:
            dataset_id: Dataset identifier
            target_path: Path to navigate to

        Returns:
            Tree key for the target path, or None if not found
        """
        parts = [p for p in target_path.strip('/').split('/') if p]

        current_key = ''

        for part in parts:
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

            found = False
            for file_info in files_data:
                if file_info.get('filename') == part and file_info.get('directory'):
                    current_key = file_info.get('key', '')
                    found = True
                    break

            if not found:
                return None

        return current_key

    def _count_subjects_and_sessions(
        self,
        dataset_id: str,
        derivatives_tree_key: str
    ) -> tuple[int, int]:
        """Count subjects and sessions in a FreeSurfer derivatives directory.

        Args:
            dataset_id: Dataset identifier
            derivatives_tree_key: Tree key for the derivatives directory

        Returns:
            Tuple of (num_participants, num_sessions)
        """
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

        variables = {'datasetId': dataset_id, 'tree': derivatives_tree_key}
        data = self._query(query, variables)

        if not data.get('dataset'):
            return (0, 0)

        snapshot_data = data['dataset'].get('latestSnapshot')
        if not snapshot_data:
            return (0, 0)

        files_data = snapshot_data.get('files', [])

        # Find subject directories
        subjects = []
        for file_info in files_data:
            filename = file_info.get('filename', '')
            is_directory = file_info.get('directory', False)

            if is_directory and filename.startswith('sub-'):
                subjects.append({
                    'id': filename,
                    'key': file_info.get('key', '')
                })

        num_participants = len(subjects)

        if num_participants == 0:
            return (0, 0)

        # Check first subject for sessions
        first_subject = subjects[0]
        if not first_subject['key']:
            return (num_participants, 1)

        # Query the first subject directory to check for sessions
        variables = {'datasetId': dataset_id, 'tree': first_subject['key']}
        data = self._query(query, variables)

        if not data.get('dataset'):
            return (num_participants, 1)

        snapshot_data = data['dataset'].get('latestSnapshot')
        if not snapshot_data:
            return (num_participants, 1)

        files_data = snapshot_data.get('files', [])

        # Count session directories
        session_count = 0
        for file_info in files_data:
            filename = file_info.get('filename', '')
            is_directory = file_info.get('directory', False)

            if is_directory and filename.startswith('ses-'):
                session_count += 1

        # If no session directories found, it's a single-session dataset
        if session_count == 0:
            session_count = 1

        return (num_participants, session_count)

    def check_dataset(self, dataset_id: str, name: str) -> Optional[DatasetResult]:
        """Check if a dataset has FreeSurfer derivatives.

        Args:
            dataset_id: Dataset identifier
            name: Dataset name

        Returns:
            DatasetResult if FreeSurfer derivatives exist, None otherwise
        """
        self._log(f"  Checking for {self.derivatives_path}...")

        # Try to navigate to the derivatives path
        tree_key = self._navigate_to_path(dataset_id, self.derivatives_path)

        if tree_key is None:
            self._log(f"  No FreeSurfer derivatives found")
            return None

        self._log(f"  FreeSurfer derivatives found! Counting subjects...")

        # Count subjects and sessions
        num_participants, num_sessions = self._count_subjects_and_sessions(
            dataset_id, tree_key
        )

        if num_participants == 0:
            self._log(f"  No subjects found in derivatives")
            return None

        self._log(f"  Found {num_participants} participants, {num_sessions} sessions")

        return DatasetResult(
            dataset_id=dataset_id,
            name=name,
            url=f"{self.OPENNEURO_BASE_URL}/{dataset_id}",
            num_participants=num_participants,
            num_sessions=num_sessions
        )

    def discover(
        self,
        output_path: Path,
        error_log_path: Path,
        progress_callback: Optional[Callable[[int, int, str], None]] = None
    ) -> tuple[int, int]:
        """Discover all datasets with FreeSurfer derivatives.

        Args:
            output_path: Path to output CSV file (written incrementally)
            error_log_path: Path to error log file
            progress_callback: Optional callback(current, total, dataset_id)

        Returns:
            Tuple of (datasets_found, datasets_checked)
        """
        # First, get all dataset IDs
        self._log("Fetching list of all OpenNeuro datasets...")
        all_datasets = list(self.list_all_datasets())
        total = len(all_datasets)
        self._log(f"Found {total} datasets to check")

        # Prepare output files
        output_path.parent.mkdir(parents=True, exist_ok=True)
        error_log_path.parent.mkdir(parents=True, exist_ok=True)

        datasets_found = 0
        errors: List[DatasetError] = []

        # Write CSV header
        with open(output_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['dataset_id', 'name', 'url', 'num_participants', 'num_sessions'])

        # Process each dataset
        for i, dataset_info in enumerate(all_datasets, 1):
            dataset_id = dataset_info['id']
            name = dataset_info['name']

            if progress_callback:
                progress_callback(i, total, dataset_id)

            self._log(f"\n[{i}/{total}] Checking {dataset_id} ({name})...")

            try:
                result = self.check_dataset(dataset_id, name)

                if result:
                    datasets_found += 1
                    # Append to CSV immediately
                    with open(output_path, 'a', newline='', encoding='utf-8') as f:
                        writer = csv.writer(f)
                        writer.writerow([
                            result.dataset_id,
                            result.name,
                            result.url,
                            result.num_participants,
                            result.num_sessions
                        ])

            except Exception as e:
                error = DatasetError(
                    dataset_id=dataset_id,
                    error=str(e),
                    timestamp=datetime.now().isoformat()
                )
                errors.append(error)
                self._log(f"  ERROR: {e}")

                # Write error to log immediately
                with open(error_log_path, 'a', encoding='utf-8') as f:
                    f.write(f"{error.timestamp}\t{error.dataset_id}\t{error.error}\n")

        self._log(f"\n\nDiscovery complete!")
        self._log(f"Datasets with FreeSurfer derivatives: {datasets_found}")
        self._log(f"Total datasets checked: {total}")
        self._log(f"Errors encountered: {len(errors)}")

        return (datasets_found, total)
