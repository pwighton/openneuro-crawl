# Tests

## Unit Tests

Core functionality tests that can be run with pytest:

- `test_utils.py` - Tests for utility functions (path normalization, cache keys, etc.)
- `test_template_analyzer.py` - Tests for template parsing and analysis
- `test_openneuro_client.py` - Tests for OpenNeuro GraphQL client

Run with:
```bash
pytest
```

## Integration Tests

### File Discovery Test

**File:** `test_file_discovery.py`

Tests the recursive file discovery mechanism that uses GraphQL tree keys to traverse the entire dataset directory structure.

**Background:**
The OpenNeuro GraphQL API only returns top-level files by default. To get all files in a dataset, we must:
1. Query the root to get files and subdirectories
2. For each subdirectory, query using its git tree `key` (a SHA hash)
3. Recursively process all subdirectories

**Usage:**
```bash
# Basic test (default dataset: ds004731)
python tests/test_file_discovery.py

# With verbose output to see directory traversal
python tests/test_file_discovery.py --verbose

# Test a different dataset
python tests/test_file_discovery.py ds004230
```

**Expected Results:**
- For ds004731 (36 subjects with FreeSurfer derivatives): ~14,711 files
- File discovery may take 2-5 minutes on first run (hundreds of API calls)
- Results show files grouped by top-level directory
- FreeSurfer derivatives should be discovered in `derivatives/freesurfer/`

## Key Findings

### GraphQL API Behavior

1. **Files query without `tree` parameter**: Returns only top-level files
2. **Files query with `tree` parameter**: Requires git tree key (SHA hash), not directory path
3. **Directory entries**: Have `directory: true` and include a `key` field
4. **No pagination support**: The `limit` and `first` parameters are not supported
5. **No REST API**: OpenNeuro does not provide a REST API for file listings

### Performance Characteristics

- **Dataset ds004731**: 14,711 total files including:
  - 12,111 FreeSurfer derivative files
  - 245 raw BIDS files across 36 subjects

- **API Calls Required**:
  - ~200-300 GraphQL queries for full traversal
  - Each subject with FreeSurfer adds ~6 directory queries (label, mri, scripts, stats, surf, touch)
  - Caching is essential for practical use

### Recommendations

1. **Always use `--cache-dir`** for production usage
2. **Use `--verbose`** for first run to monitor progress
3. **Filter by prefix** when possible to reduce queries
4. **Consider subject-specific queries** rather than full dataset scans
