"""BrainChart CSV generator for OpenNeuro datasets.

This module generates CSV files compatible with the BrainChart web application
(https://brainchart.shinyapps.io/brainchart/) by extracting volumetric brain
measurements from FreeSurfer's aseg.stats files.
"""

import csv
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

from .openneuro_client import OpenNeuroClient
from .utils import parse_subject_id, parse_session_id


# Valid FreeSurfer version options
VALID_FS_VERSIONS = ["FS6_T1", "FS6_T1T2", "Custom", "FS53", "Custom_T1T2", "FSInfant", "NA"]

# BrainChart CSV column order
CSV_COLUMNS = [
    "participant", "Age", "age_days", "sex", "study", "fs_version",
    "country", "run", "session", "dx", "GMV", "WMV", "sGMV", "Ventricles"
]

# Mapping from aseg.stats measure names to our column names
ASEG_MEASURE_MAP = {
    "Total cortical gray matter volume": "GMV",
    "Total cerebral white matter volume": "WMV",
    "Subcortical gray matter volume": "sGMV",
    "Volume of ventricles and choroid plexus": "Ventricles",
}


@dataclass
class SubjectData:
    """Data for a single subject/session combination."""
    participant_id: str
    session_id: Optional[str]
    age: float
    sex: str
    run: int
    gmv: float
    wmv: float
    sgmv: float
    ventricles: float
    dx: str


class AsegStatsParser:
    """Parser for FreeSurfer aseg.stats files."""

    @staticmethod
    def parse_measure_line(line: str) -> Optional[Tuple[str, float]]:
        """Parse a # Measure line from aseg.stats.

        Args:
            line: A line from aseg.stats file

        Returns:
            Tuple of (measure_name, value) or None if not a measure line
        """
        if not line.startswith("# Measure "):
            return None

        # Format: # Measure Name, ShortName, Description, Value, unit
        # e.g., # Measure Cortex, CortexVol, Total cortical gray matter volume, 472449.102588, mm^3
        parts = line[10:].split(",")  # Skip "# Measure "
        if len(parts) < 4:
            return None

        description = parts[2].strip()
        try:
            value = float(parts[3].strip())
        except ValueError:
            return None

        return (description, value)

    @classmethod
    def parse_file(cls, content: str) -> Dict[str, float]:
        """Parse aseg.stats file content and extract required measures.

        Args:
            content: Content of aseg.stats file

        Returns:
            Dictionary mapping column names to values

        Raises:
            ValueError: If required measures are missing
        """
        measures = {}

        for line in content.split("\n"):
            result = cls.parse_measure_line(line)
            if result:
                measure_name, value = result
                if measure_name in ASEG_MEASURE_MAP:
                    column_name = ASEG_MEASURE_MAP[measure_name]
                    measures[column_name] = value

        # Check for missing measures
        missing = set(ASEG_MEASURE_MAP.values()) - set(measures.keys())
        if missing:
            raise ValueError(f"Missing required measures: {', '.join(missing)}")

        return measures


class ParticipantsTsvParser:
    """Parser for BIDS participants.tsv files."""

    @staticmethod
    def normalize_sex(value: str) -> str:
        """Normalize sex value to Male/Female.

        Args:
            value: Sex value from participants.tsv

        Returns:
            "Male" or "Female"

        Raises:
            ValueError: If sex cannot be normalized
        """
        value_lower = value.strip().lower()

        if value_lower in ("m", "male"):
            return "Male"
        elif value_lower in ("f", "female"):
            return "Female"
        else:
            raise ValueError(f"Cannot normalize sex value: '{value}'")

    @classmethod
    def parse_content(cls, content: str) -> Dict[str, Dict[str, Any]]:
        """Parse participants.tsv content.

        Args:
            content: TSV file content

        Returns:
            Dictionary mapping participant_id to participant data
        """
        lines = content.strip().split("\n")
        if not lines:
            return {}

        # Parse header (case-insensitive matching)
        header = [col.strip().lower() for col in lines[0].split("\t")]

        participants = {}
        for line in lines[1:]:
            if not line.strip():
                continue

            values = line.split("\t")
            row = {header[i]: values[i].strip() if i < len(values) else ""
                   for i in range(len(header))}

            # Get participant_id from first column (typically "participant_id")
            participant_id_col = header[0]
            participant_id = row.get(participant_id_col, "")

            if participant_id:
                participants[participant_id] = row

        return participants

    @classmethod
    def get_age(cls, participant_data: Dict[str, Any]) -> float:
        """Extract age from participant data.

        Args:
            participant_data: Participant data dictionary

        Returns:
            Age in years

        Raises:
            ValueError: If age is missing or invalid
        """
        # Look for age column (case-insensitive)
        for key in participant_data:
            if key.lower() == "age":
                try:
                    return float(participant_data[key])
                except ValueError:
                    raise ValueError(f"Invalid age value: '{participant_data[key]}'")

        raise ValueError("Missing 'age' column in participants.tsv")

    @classmethod
    def get_sex(cls, participant_data: Dict[str, Any]) -> str:
        """Extract and normalize sex from participant data.

        Args:
            participant_data: Participant data dictionary

        Returns:
            "Male" or "Female"

        Raises:
            ValueError: If sex is missing or cannot be normalized
        """
        # Look for sex column (case-insensitive)
        for key in participant_data:
            if key.lower() == "sex":
                return cls.normalize_sex(participant_data[key])

        raise ValueError("Missing 'sex' column in participants.tsv")

    @classmethod
    def get_dx(cls, participant_data: Dict[str, Any], column_name: str) -> str:
        """Extract diagnosis from participant data.

        Args:
            participant_data: Participant data dictionary
            column_name: Column name to look for diagnosis

        Returns:
            Diagnosis value

        Raises:
            ValueError: If diagnosis column is missing
        """
        # Look for column (case-insensitive)
        for key in participant_data:
            if key.lower() == column_name.lower():
                return participant_data[key]

        raise ValueError(f"Missing '{column_name}' column in participants.tsv")


def extract_run_from_filename(filename: str) -> int:
    """Extract run number from a BIDS filename.

    According to BIDS specification, the run entity is formatted as run-<index>.
    See: https://bids-specification.readthedocs.io/en/stable/appendices/entities.html#run

    Args:
        filename: BIDS-compliant filename (e.g., sub-01_run-02_T1w.nii.gz)

    Returns:
        Run number (1 if not present)
    """
    match = re.search(r"_run-(\d+)", filename)
    if match:
        return int(match.group(1))
    return 1


def calculate_age_days(age_years: float) -> float:
    """Calculate age in post-conception days using BrainChart formula.

    BrainChart uses post-conception days, calculated as:
    (age in years * 365.245) + 280

    The +280 accounts for the gestational period (approximately 40 weeks).

    Args:
        age_years: Age in years

    Returns:
        Age in post-conception days
    """
    return (age_years * 365.245) + 280


class BrainChartGenerator:
    """Generator for BrainChart-compatible CSV files."""

    def __init__(
        self,
        cache_dir: Optional[Path] = None,
        verbose: bool = False
    ):
        """Initialize the BrainChart generator.

        Args:
            cache_dir: Directory for caching GraphQL responses
            verbose: Enable verbose output
        """
        self.cache_dir = cache_dir
        self.verbose = verbose
        self.client = OpenNeuroClient(cache_dir=cache_dir, verbose=verbose)

    def _log(self, message: str) -> None:
        """Log a message if verbose mode is enabled."""
        if self.verbose:
            print(message)

    def _fetch_participants_tsv(self, dataset_id: str) -> str:
        """Fetch participants.tsv content from OpenNeuro.

        Args:
            dataset_id: OpenNeuro dataset ID

        Returns:
            Content of participants.tsv

        Raises:
            ValueError: If participants.tsv not found
        """
        url = self.client.get_file_url(dataset_id, "participants.tsv")
        self._log(f"Fetching participants.tsv from {url}")

        response = requests.get(url, timeout=30)
        response.raise_for_status()
        return response.text

    def _fetch_aseg_stats(
        self,
        dataset_id: str,
        derivatives_path: str,
        subject_id: str,
        session_id: Optional[str] = None
    ) -> str:
        """Fetch aseg.stats content from OpenNeuro.

        Args:
            dataset_id: OpenNeuro dataset ID
            derivatives_path: Path to FreeSurfer derivatives
            subject_id: Subject ID (e.g., "sub-01")
            session_id: Session ID (e.g., "ses-01") or None

        Returns:
            Content of aseg.stats

        Raises:
            ValueError: If aseg.stats not found
        """
        if session_id:
            aseg_path = f"{derivatives_path}/{subject_id}/{session_id}/stats/aseg.stats"
        else:
            aseg_path = f"{derivatives_path}/{subject_id}/stats/aseg.stats"

        url = self.client.get_file_url(dataset_id, aseg_path)
        self._log(f"Fetching aseg.stats from {url}")

        response = requests.get(url, timeout=30)
        if response.status_code == 404:
            raise ValueError(f"aseg.stats not found at {aseg_path}")
        response.raise_for_status()
        return response.text

    def _discover_sessions(
        self,
        dataset_id: str,
        derivatives_path: str,
        subject_id: str
    ) -> List[str]:
        """Discover sessions for a subject in the derivatives.

        Args:
            dataset_id: OpenNeuro dataset ID
            derivatives_path: Path to FreeSurfer derivatives
            subject_id: Subject ID

        Returns:
            List of session IDs, or empty list if no sessions
        """
        # Query the subject directory to find session subdirectories
        subject_path = f"{derivatives_path}/{subject_id}"

        # Navigate to subject directory and list contents
        tree_key = self.client._navigate_to_path(dataset_id, subject_path)
        if tree_key is None:
            return []

        # Query the subject directory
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

        variables = {'datasetId': dataset_id, 'tree': tree_key}
        data = self.client._query(query, variables)

        if not data.get('dataset'):
            return []

        snapshot_data = data['dataset'].get('latestSnapshot')
        if not snapshot_data:
            return []

        files_data = snapshot_data.get('files', [])

        # Find session directories
        sessions = []
        for file_info in files_data:
            filename = file_info.get('filename', '')
            is_directory = file_info.get('directory', False)

            if is_directory and filename.startswith('ses-'):
                sessions.append(filename)

        return sorted(sessions)

    def _discover_runs(
        self,
        dataset_id: str,
        subject_id: str,
        session_id: Optional[str] = None
    ) -> List[int]:
        """Discover run numbers for a subject/session from raw data.

        Args:
            dataset_id: OpenNeuro dataset ID
            subject_id: Subject ID
            session_id: Session ID or None

        Returns:
            List of run numbers (defaults to [1] if no runs found)
        """
        # Build path to subject's anat directory
        if session_id:
            anat_path = f"{subject_id}/{session_id}/anat"
        else:
            anat_path = f"{subject_id}/anat"

        tree_key = self.client._navigate_to_path(dataset_id, anat_path)
        if tree_key is None:
            return [1]

        # Query the anat directory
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

        variables = {'datasetId': dataset_id, 'tree': tree_key}
        data = self.client._query(query, variables)

        if not data.get('dataset'):
            return [1]

        snapshot_data = data['dataset'].get('latestSnapshot')
        if not snapshot_data:
            return [1]

        files_data = snapshot_data.get('files', [])

        # Find T1w files and extract run numbers
        runs = set()
        for file_info in files_data:
            filename = file_info.get('filename', '')
            if 'T1w' in filename and not file_info.get('directory', False):
                run = extract_run_from_filename(filename)
                runs.add(run)

        return sorted(runs) if runs else [1]

    def generate(
        self,
        dataset_id: str,
        output_path: Path,
        fs_version: str = "NA",
        country: str = "NA",
        dx: Optional[str] = None,
        dx_column: Optional[str] = None,
        derivatives_path: str = "derivatives/freesurfer",
        session_map: Optional[Dict[str, int]] = None
    ) -> None:
        """Generate BrainChart-compatible CSV file.

        Args:
            dataset_id: OpenNeuro dataset ID
            output_path: Output CSV file path
            fs_version: FreeSurfer version
            country: Country code
            dx: Diagnosis value for all subjects
            dx_column: Column name in participants.tsv for diagnosis
            derivatives_path: Path to FreeSurfer derivatives
            session_map: Mapping of session IDs to numeric values

        Raises:
            ValueError: If required data is missing or invalid
        """
        # Default dx to "CN" if neither dx nor dx_column specified
        if dx is None and dx_column is None:
            dx = "CN"

        # Validate fs_version
        if fs_version not in VALID_FS_VERSIONS:
            raise ValueError(
                f"Invalid fs_version '{fs_version}'. "
                f"Valid options: {', '.join(VALID_FS_VERSIONS)}"
            )

        self._log(f"Generating BrainChart CSV for dataset {dataset_id}")

        # Fetch and parse participants.tsv
        self._log("Fetching participants.tsv...")
        participants_content = self._fetch_participants_tsv(dataset_id)
        participants = ParticipantsTsvParser.parse_content(participants_content)
        self._log(f"Found {len(participants)} participants")

        # Discover subjects in derivatives
        self._log(f"Discovering subjects in {derivatives_path}...")
        derivative_subjects = self.client.discover_subjects(
            dataset_id, base_path=derivatives_path
        )
        self._log(f"Found {len(derivative_subjects)} subjects in derivatives")

        # Check for multi-session dataset
        has_sessions = False
        first_subject = derivative_subjects[0] if derivative_subjects else None
        if first_subject:
            sessions = self._discover_sessions(
                dataset_id, derivatives_path, first_subject
            )
            has_sessions = len(sessions) > 0

        if has_sessions:
            self._log("Multi-session dataset detected")
            if session_map is None:
                raise ValueError(
                    "Multi-session dataset requires --session-map argument"
                )

        # Process each subject
        rows: List[Dict[str, Any]] = []

        for subject_id in derivative_subjects:
            self._log(f"Processing {subject_id}...")

            # Get participant data
            if subject_id not in participants:
                raise ValueError(
                    f"Subject {subject_id} not found in participants.tsv"
                )
            participant_data = participants[subject_id]

            # Extract age and sex
            try:
                age = ParticipantsTsvParser.get_age(participant_data)
            except ValueError as e:
                raise ValueError(f"Subject {subject_id}: {e}")

            try:
                sex = ParticipantsTsvParser.get_sex(participant_data)
            except ValueError as e:
                raise ValueError(f"Subject {subject_id}: {e}")

            # Get diagnosis
            if dx_column:
                try:
                    subject_dx = ParticipantsTsvParser.get_dx(
                        participant_data, dx_column
                    )
                except ValueError as e:
                    raise ValueError(f"Subject {subject_id}: {e}")
            else:
                subject_dx = dx

            # Discover sessions for this subject
            if has_sessions:
                sessions = self._discover_sessions(
                    dataset_id, derivatives_path, subject_id
                )

                if not sessions:
                    raise ValueError(
                        f"Subject {subject_id} has no session directories"
                    )

                # Check session_map completeness
                missing_sessions = [s for s in sessions if s not in session_map]
                if missing_sessions:
                    raise ValueError(
                        f"Session map missing entries for: {', '.join(missing_sessions)}"
                    )

                for session_id in sessions:
                    session_num = session_map[session_id]

                    # Discover runs
                    runs = self._discover_runs(dataset_id, subject_id, session_id)

                    for run in runs:
                        # Fetch and parse aseg.stats
                        try:
                            aseg_content = self._fetch_aseg_stats(
                                dataset_id, derivatives_path, subject_id, session_id
                            )
                        except ValueError as e:
                            raise ValueError(f"Subject {subject_id}, {session_id}: {e}")

                        try:
                            measures = AsegStatsParser.parse_file(aseg_content)
                        except ValueError as e:
                            raise ValueError(
                                f"Subject {subject_id}, {session_id}: {e}"
                            )

                        rows.append({
                            "participant": subject_id,
                            "Age": age,
                            "age_days": calculate_age_days(age),
                            "sex": sex,
                            "study": dataset_id,
                            "fs_version": fs_version,
                            "country": country,
                            "run": run,
                            "session": session_num,
                            "dx": subject_dx,
                            "GMV": measures["GMV"],
                            "WMV": measures["WMV"],
                            "sGMV": measures["sGMV"],
                            "Ventricles": measures["Ventricles"],
                        })
            else:
                # Single-session dataset
                session_num = 1

                # Discover runs
                runs = self._discover_runs(dataset_id, subject_id)

                for run in runs:
                    # Fetch and parse aseg.stats
                    try:
                        aseg_content = self._fetch_aseg_stats(
                            dataset_id, derivatives_path, subject_id
                        )
                    except ValueError as e:
                        raise ValueError(f"Subject {subject_id}: {e}")

                    try:
                        measures = AsegStatsParser.parse_file(aseg_content)
                    except ValueError as e:
                        raise ValueError(f"Subject {subject_id}: {e}")

                    rows.append({
                        "participant": subject_id,
                        "Age": age,
                        "age_days": calculate_age_days(age),
                        "sex": sex,
                        "study": dataset_id,
                        "fs_version": fs_version,
                        "country": country,
                        "run": run,
                        "session": session_num,
                        "dx": subject_dx,
                        "GMV": measures["GMV"],
                        "WMV": measures["WMV"],
                        "sGMV": measures["sGMV"],
                        "Ventricles": measures["Ventricles"],
                    })

        # Write CSV
        self._log(f"Writing {len(rows)} rows to {output_path}")
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
            writer.writeheader()
            writer.writerows(rows)

        self._log(f"Successfully generated {output_path}")
