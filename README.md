# OpenNeuro Crawl

A collection of Python command-line tools to crawl neuroimaging datasets hosted on [OpenNeuro](https://openneuro.org).

## Tools

| Tool | Description |
|------|-------------|
| `openneuro-fs` | Discover datasets with FreeSurfer derivatives |
| `openneuro-brainchart` | Generate CSV files compatible with [BrainChart](https://brainchart.shinyapps.io/brainchart/) |
| `openneuro-nvd` | Generate [Niivue](https://github.com/niivue/niivue) visualization documents (`.nvd` files) |

## Requirements

- **Python 3.8 or higher**
- Dependencies: click, jinja2, requests, pydantic (automatically installed)

## Installation

### Using Conda (Recommended)

```bash
# Clone the repository
git clone https://github.com/yourusername/openneuro-crawl.git
cd openneuro-crawl

# Create and activate conda environment
conda create -n openneuro-crawl python=3.11
conda activate openneuro-crawl

# Install the package
pip install -e .
```

### Using venv

```bash
# Clone the repository
git clone https://github.com/yourusername/openneuro-crawl.git
cd openneuro-crawl

# Create and activate virtual environment
python -m venv venv
source venv/bin/activate  # Linux/macOS
# venv\Scripts\activate   # Windows

# Install the package
pip install -e .
```

### Verify Installation

```bash
openneuro-fs --help
openneuro-brainchart --help
openneuro-nvd --help
```

---

## openneuro-fs

Discover OpenNeuro datasets that contain FreeSurfer derivatives.

This tool iterates through all datasets on OpenNeuro, checking for the existence of a FreeSurfer derivatives directory. Results are written incrementally to a CSV file, so partial results are saved even if the tool is interrupted.

### Quick Start

```bash
# Basic usage - this will take a while (thousands of datasets)
openneuro-fs --output freesurfer_datasets.csv

# With verbose output showing detailed progress
openneuro-fs --output freesurfer_datasets.csv --verbose
```

### Command-Line Options

```
openneuro-fs [OPTIONS]

Options:
  -o, --output PATH        Output CSV file path [required]
  --error-log PATH         Error log file path (default: <output>.errors.log)
  --derivatives-path TEXT  Path to FreeSurfer derivatives within datasets
                           (default: derivatives/freesurfer)
  --max-retries INTEGER    Maximum retries for failed requests (default: 3)
  --retry-delay FLOAT      Delay in seconds between retries (default: 5.0)
  -v, --verbose            Enable verbose output
  --help                   Show this message and exit
```

### Output CSV Format

| Column | Description |
|--------|-------------|
| `dataset_id` | OpenNeuro dataset identifier (e.g., "ds004731") |
| `name` | Dataset name |
| `url` | URL to the dataset on OpenNeuro |
| `num_participants` | Number of participants with FreeSurfer data |
| `num_sessions` | Number of sessions (1 for single-session datasets) |

### Examples

```bash
# Look for a different derivatives path
openneuro-fs --output freesurfer_datasets.csv \
    --derivatives-path derivatives/freesurfer-7.3.2

# Custom error log location
openneuro-fs --output freesurfer_datasets.csv \
    --error-log my_errors.log

# Increase retries for unreliable connections
openneuro-fs --output freesurfer_datasets.csv \
    --max-retries 5 --retry-delay 10
```

### Notes

- This tool queries all datasets on OpenNeuro (thousands), so it may take several hours to complete
- Results are written incrementally to the CSV file as datasets are discovered
- Errors are logged to a separate file (default: `<output>.errors.log`)
- The tool can be safely interrupted with Ctrl+C; partial results will be preserved
- Failed requests are automatically retried before being logged as errors

---

## openneuro-brainchart

Generate CSV files compatible with the [BrainChart](https://brainchart.shinyapps.io/brainchart/) web application by extracting volumetric brain measurements from FreeSurfer's `aseg.stats` files.

### Quick Start

```bash
# Basic usage
openneuro-brainchart ds004731 --output brainchart.csv

# With FreeSurfer version and country
openneuro-brainchart ds004731 --output brainchart.csv \
    --fs-version FS6_T1 \
    --country USA

# Multi-session dataset
openneuro-brainchart ds004731 --output brainchart.csv \
    --session-map ses-baseline=1 \
    --session-map ses-followup=2
```

### Command-Line Options

```
openneuro-brainchart DATASET_ID [OPTIONS]

Arguments:
  DATASET_ID              OpenNeuro dataset identifier (e.g., ds004731)

Options:
  -o, --output PATH       Output CSV file path [required]
  --fs-version CHOICE     FreeSurfer version used (default: NA)
                          Choices: FS6_T1, FS6_T1T2, Custom, FS53,
                          Custom_T1T2, FSInfant, NA
  --country TEXT          Country code (default: NA)
  --dx TEXT               Diagnosis value for all subjects (default: CN)
  --dx-column TEXT        Column name in participants.tsv for diagnosis
                          (mutually exclusive with --dx)
  --derivatives-path TEXT Path to FreeSurfer derivatives (default:
                          derivatives/freesurfer)
  --session-map TEXT      Map session IDs to numbers (e.g., ses-baseline=1)
                          Can be repeated for multiple sessions
  --cache-dir PATH        Cache directory for GraphQL responses
  -v, --verbose           Enable verbose output
  --help                  Show this message and exit
```

### Output CSV Format

The generated CSV has these columns (required by BrainChart):

| Column | Description |
|--------|-------------|
| `participant` | Subject ID from BIDS (e.g., "sub-01") |
| `Age` | Age in years from participants.tsv |
| `age_days` | Post-conception days: `(Age * 365.245) + 280` |
| `sex` | "Male" or "Female" (normalized from participants.tsv) |
| `study` | Dataset ID (e.g., "ds004731") |
| `fs_version` | FreeSurfer version from `--fs-version` |
| `country` | Country code from `--country` |
| `run` | Run number from BIDS filename (default: 1) |
| `session` | Numeric session from `--session-map` (default: 1) |
| `dx` | Diagnosis from `--dx` or `--dx-column` |
| `GMV` | Total cortical gray matter volume |
| `WMV` | Total cerebral white matter volume |
| `sGMV` | Subcortical gray matter volume |
| `Ventricles` | Volume of ventricles and choroid plexus |

### Data Sources

- **participants.tsv**: Age, sex, and optionally diagnosis
- **aseg.stats**: Volumetric measurements (located at `{derivatives-path}/{subject}/stats/aseg.stats`)

### Examples

```bash
# Use diagnosis from participants.tsv column named "group"
openneuro-brainchart ds004731 --output brainchart.csv --dx-column group

# Custom derivatives path
openneuro-brainchart ds004731 --output brainchart.csv \
    --derivatives-path derivatives/freesurfer-7.3.2

# With caching for faster subsequent runs
openneuro-brainchart ds004731 --output brainchart.csv \
    --cache-dir ./cache --verbose
```

### Error Handling

The tool will **fail** (not skip) if:
- A subject in participants.tsv is missing an `aseg.stats` file
- A subject is missing required fields (age, sex) in participants.tsv
- Sex value cannot be normalized to Male/Female
- Multi-session datasets are missing `--session-map` entries

---

## openneuro-nvd

Generate [Niivue](https://github.com/niivue/niivue) visualization documents (`.nvd` files) for neuroimaging datasets.

### Features

- **Flexible Templates**: Use Jinja2 templates to customize generated documents
- **Smart Data Fetching**: Automatically queries only required data from OpenNeuro's GraphQL API
- **Subject Discovery**: Auto-discover subjects and sessions from dataset structure
- **Parallel Processing**: Generate documents for multiple subjects in parallel
- **Caching**: Cache API responses to avoid redundant queries
- **Validation**: Validate templates before generation

### Quick Start

```bash
# Generate documents for all subjects
openneuro-nvd ds004731 \
    --template templates/freesurfer.json \
    --output ./output

# With specific options
openneuro-nvd ds004731 \
    --template templates/freesurfer.json \
    --output ./output \
    --subjects sub-01 \
    --subjects sub-02 \
    --parallel 4 \
    --skip-missing \
    --verbose \
    --cache-dir ./cache
```

### Command-Line Options

```
openneuro-nvd DATASET_ID [OPTIONS]

Arguments:
  DATASET_ID              OpenNeuro dataset identifier (e.g., ds004731)

Options:
  -t, --template PATH     Path to JSON/Jinja2 template file [required]
  -o, --output PATH       Output directory for generated documents [required]
  -s, --subjects TEXT     Specific subjects to process (repeat for multiple)
  --skip-missing          Skip subjects missing required files
  -p, --parallel INTEGER  Number of parallel workers (default: 1)
  --verbose               Enable verbose output
  --cache-dir PATH        Cache directory for GraphQL responses
  --validate-template     Validate template without generating
  --help                  Show this message and exit
```

### Templates

Templates are JSON files with Jinja2 syntax that define how Niivue documents should be generated.

#### Template Structure

```json
{
  "_config": {
    "name": "Template Name",
    "discovery": {
      "base_path": "derivatives/freesurfer",
      "subject_pattern": "sub-*",
      "session_pattern": "ses-*"
    },
    "requirements": {
      "required_files": ["mri/orig.mgz"],
      "optional_files": ["mri/aseg.mgz"]
    }
  },

  "title": "{{ dataset.name }} - {{ subject_id }}",
  "imageOptionsArray": [
    {
      "name": "{{ file.filename }}",
      "url": "{{ file.url }}",
      "colormap": "gray",
      "opacity": 1.0
    }
  ]
}
```

#### Template Variables

| Variable | Type | Description |
|----------|------|-------------|
| `dataset_id` | string | Dataset identifier (e.g., "ds004731") |
| `version` | string | Dataset version tag (latest snapshot) |
| `subject_id` | string | Subject identifier (e.g., "sub-01") |
| `session_id` | string | Session identifier (e.g., "ses-01"), if applicable |
| `dataset` | object | Dataset metadata (name, description, summary, snapshot) |
| `participant` | object | Participant data from participants.tsv (if available) |
| `files` | array | List of file objects with filename, path, url, size |
| `files_by_name` | object | Dictionary mapping filename to file object |
| `readme` | string | Dataset README content |

#### Example: FreeSurfer Template

```json
{
  "_config": {
    "name": "FreeSurfer Derivatives",
    "discovery": {
      "base_path": "derivatives/freesurfer",
      "subject_pattern": "sub-*"
    },
    "requirements": {
      "required_files": ["mri/orig.mgz"],
      "optional_files": ["mri/aseg.mgz", "mri/brainmask.mgz"]
    }
  },
  "title": "{{ dataset.name }} - {{ subject_id }} (FreeSurfer)",
  "imageOptionsArray": [
    {
      "name": "Original T1",
      "url": "{{ files_by_name['orig.mgz'].url }}",
      "colormap": "gray",
      "opacity": 1.0
    },
    {% if files_by_name.get('aseg.mgz') %}
    {
      "name": "Segmentation",
      "url": "{{ files_by_name['aseg.mgz'].url }}",
      "colormap": "freesurfer",
      "opacity": 0.5
    }
    {% endif %}
  ]
}
```

### Validating Templates

```bash
openneuro-nvd ds004731 \
    --template templates/freesurfer.json \
    --output ./output \
    --validate-template
```

---

## Development

### Running Tests

```bash
conda activate openneuro-crawl
pip install pytest
python -m pytest tests/ -v
```

### Project Structure

```
openneuro-crawl/
├── openneuro_crawl/
│   ├── __init__.py
│   ├── openneuro_fs.py      # FreeSurfer dataset discovery
│   ├── openneuro_fs_cli.py  # FreeSurfer discovery CLI
│   ├── brainchart.py        # BrainChart CSV generator
│   ├── brainchart_cli.py    # BrainChart CLI
│   ├── cli.py               # Niivue CLI
│   ├── niivue_generator.py  # Niivue document generator
│   ├── openneuro_client.py  # GraphQL API client
│   ├── template_analyzer.py # Template validation
│   └── utils.py             # Utility functions
├── tests/
│   ├── test_openneuro_fs.py
│   ├── test_brainchart.py
│   ├── test_utils.py
│   └── ...
├── templates/               # Example templates
├── setup.py
└── README.md
```

## License

MIT License
