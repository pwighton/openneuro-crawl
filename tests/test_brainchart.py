"""Tests for the BrainChart module."""

import pytest

from openneuro_crawl.brainchart import (
    AsegStatsParser,
    ParticipantsTsvParser,
    calculate_age_days,
    extract_run_from_filename,
    VALID_FS_VERSIONS,
    CSV_COLUMNS,
)


class TestAsegStatsParser:
    """Tests for AsegStatsParser."""

    def test_parse_measure_line_valid(self):
        """Test parsing a valid measure line."""
        line = "# Measure Cortex, CortexVol, Total cortical gray matter volume, 472449.102588, mm^3"
        result = AsegStatsParser.parse_measure_line(line)
        assert result == ("Total cortical gray matter volume", 472449.102588)

    def test_parse_measure_line_not_measure(self):
        """Test parsing a non-measure line returns None."""
        line = "# Some other comment"
        result = AsegStatsParser.parse_measure_line(line)
        assert result is None

    def test_parse_measure_line_invalid_format(self):
        """Test parsing an invalid format returns None."""
        line = "# Measure incomplete"
        result = AsegStatsParser.parse_measure_line(line)
        assert result is None

    def test_parse_file_complete(self):
        """Test parsing a complete aseg.stats file with all required measures."""
        content = """
# Title Segmentation Statistics
#
# Measure Cortex, CortexVol, Total cortical gray matter volume, 472449.102588, mm^3
# Measure CerebralWhiteMatter, CerebralWhiteMatterVol, Total cerebral white matter volume, 471582.398412, mm^3
# Measure SubCortGray, SubCortGrayVol, Subcortical gray matter volume, 59346.000000, mm^3
# Measure VentricleChoroidVol, VentricleChoroidVol, Volume of ventricles and choroid plexus, 16257.000000, mm^3
"""
        result = AsegStatsParser.parse_file(content)
        assert result["GMV"] == 472449.102588
        assert result["WMV"] == 471582.398412
        assert result["sGMV"] == 59346.0
        assert result["Ventricles"] == 16257.0

    def test_parse_file_missing_measure(self):
        """Test that parsing raises ValueError when measures are missing."""
        content = """
# Measure Cortex, CortexVol, Total cortical gray matter volume, 472449.102588, mm^3
# Measure CerebralWhiteMatter, CerebralWhiteMatterVol, Total cerebral white matter volume, 471582.398412, mm^3
"""
        with pytest.raises(ValueError) as exc_info:
            AsegStatsParser.parse_file(content)
        assert "Missing required measures" in str(exc_info.value)


class TestParticipantsTsvParser:
    """Tests for ParticipantsTsvParser."""

    def test_normalize_sex_male(self):
        """Test normalizing male values."""
        assert ParticipantsTsvParser.normalize_sex("M") == "Male"
        assert ParticipantsTsvParser.normalize_sex("m") == "Male"
        assert ParticipantsTsvParser.normalize_sex("male") == "Male"
        assert ParticipantsTsvParser.normalize_sex("Male") == "Male"
        assert ParticipantsTsvParser.normalize_sex("MALE") == "Male"

    def test_normalize_sex_female(self):
        """Test normalizing female values."""
        assert ParticipantsTsvParser.normalize_sex("F") == "Female"
        assert ParticipantsTsvParser.normalize_sex("f") == "Female"
        assert ParticipantsTsvParser.normalize_sex("female") == "Female"
        assert ParticipantsTsvParser.normalize_sex("Female") == "Female"
        assert ParticipantsTsvParser.normalize_sex("FEMALE") == "Female"

    def test_normalize_sex_invalid(self):
        """Test that invalid sex values raise ValueError."""
        with pytest.raises(ValueError) as exc_info:
            ParticipantsTsvParser.normalize_sex("unknown")
        assert "Cannot normalize sex value" in str(exc_info.value)

    def test_parse_content(self):
        """Test parsing participants.tsv content."""
        content = """participant_id\tage\tsex\tgroup
sub-01\t25\tM\tcontrol
sub-02\t30\tF\tpatient
"""
        result = ParticipantsTsvParser.parse_content(content)
        assert "sub-01" in result
        assert "sub-02" in result
        assert result["sub-01"]["age"] == "25"
        assert result["sub-01"]["sex"] == "M"
        assert result["sub-02"]["age"] == "30"
        assert result["sub-02"]["sex"] == "F"

    def test_parse_content_case_insensitive_headers(self):
        """Test that header matching is case-insensitive."""
        content = """participant_id\tAge\tSex
sub-01\t25\tM
"""
        result = ParticipantsTsvParser.parse_content(content)
        # Headers are lowercased internally
        assert result["sub-01"]["age"] == "25"
        assert result["sub-01"]["sex"] == "M"

    def test_get_age_valid(self):
        """Test extracting age from participant data."""
        data = {"age": "25.5"}
        assert ParticipantsTsvParser.get_age(data) == 25.5

    def test_get_age_missing(self):
        """Test that missing age raises ValueError."""
        data = {"sex": "M"}
        with pytest.raises(ValueError) as exc_info:
            ParticipantsTsvParser.get_age(data)
        assert "Missing 'age' column" in str(exc_info.value)

    def test_get_age_invalid(self):
        """Test that invalid age value raises ValueError."""
        data = {"age": "not_a_number"}
        with pytest.raises(ValueError) as exc_info:
            ParticipantsTsvParser.get_age(data)
        assert "Invalid age value" in str(exc_info.value)

    def test_get_sex_valid(self):
        """Test extracting and normalizing sex."""
        data = {"sex": "M"}
        assert ParticipantsTsvParser.get_sex(data) == "Male"

    def test_get_sex_missing(self):
        """Test that missing sex raises ValueError."""
        data = {"age": "25"}
        with pytest.raises(ValueError) as exc_info:
            ParticipantsTsvParser.get_sex(data)
        assert "Missing 'sex' column" in str(exc_info.value)

    def test_get_dx_valid(self):
        """Test extracting diagnosis from participant data."""
        data = {"group": "control", "age": "25"}
        assert ParticipantsTsvParser.get_dx(data, "group") == "control"

    def test_get_dx_missing(self):
        """Test that missing dx column raises ValueError."""
        data = {"age": "25"}
        with pytest.raises(ValueError) as exc_info:
            ParticipantsTsvParser.get_dx(data, "diagnosis")
        assert "Missing 'diagnosis' column" in str(exc_info.value)


class TestExtractRunFromFilename:
    """Tests for extract_run_from_filename."""

    def test_with_run_entity(self):
        """Test extracting run from filename with run entity."""
        assert extract_run_from_filename("sub-01_run-01_T1w.nii.gz") == 1
        assert extract_run_from_filename("sub-01_run-02_T1w.nii.gz") == 2
        assert extract_run_from_filename("sub-01_ses-01_run-03_T1w.nii.gz") == 3

    def test_without_run_entity(self):
        """Test that files without run entity return 1."""
        assert extract_run_from_filename("sub-01_T1w.nii.gz") == 1
        assert extract_run_from_filename("sub-01_ses-01_T1w.nii.gz") == 1

    def test_run_with_leading_zeros(self):
        """Test handling of leading zeros in run numbers."""
        assert extract_run_from_filename("sub-01_run-001_T1w.nii.gz") == 1
        assert extract_run_from_filename("sub-01_run-010_T1w.nii.gz") == 10


class TestCalculateAgeDays:
    """Tests for calculate_age_days."""

    def test_zero_age(self):
        """Test age calculation for newborn (age 0)."""
        # BrainChart formula: (age * 365.245) + 280
        result = calculate_age_days(0)
        assert result == 280  # Gestational period only

    def test_one_year(self):
        """Test age calculation for 1 year old."""
        result = calculate_age_days(1)
        assert result == 365.245 + 280

    def test_adult_age(self):
        """Test age calculation for adult."""
        result = calculate_age_days(30)
        expected = (30 * 365.245) + 280
        assert result == expected


class TestConstants:
    """Tests for module constants."""

    def test_valid_fs_versions(self):
        """Test that all expected FreeSurfer versions are included."""
        expected = ["FS6_T1", "FS6_T1T2", "Custom", "FS53", "Custom_T1T2", "FSInfant", "NA"]
        assert VALID_FS_VERSIONS == expected

    def test_csv_columns(self):
        """Test that CSV columns are in the correct order."""
        expected = [
            "participant", "Age", "age_days", "sex", "study", "fs_version",
            "country", "run", "session", "dx", "GMV", "WMV", "sGMV", "Ventricles"
        ]
        assert CSV_COLUMNS == expected
