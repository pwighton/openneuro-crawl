# OpenNeuro Niivue Document Generator

A Python command-line tool that generates [Niivue](https://github.com/niivue/niivue) visualization documents (`.nvd` files) for neuroimaging datasets hosted on [OpenNeuro](https://openneuro.org).

## Features

- **Flexible Templates**: Use Jinja2 templates to customize generated documents
- **Smart Data Fetching**: Automatically queries only required data from OpenNeuro's GraphQL API
- **Subject Discovery**: Auto-discover subjects and sessions from dataset structure
- **Parallel Processing**: Generate documents for multiple subjects in parallel
- **Caching**: Cache API responses to avoid redundant queries
- **Validation**: Validate templates before generation
- **Skip Missing Files**: Optionally skip subjects with missing required files

## Requirements

- **Python 3.8 or higher**
- Dependencies: click, jinja2, requests, pydantic (automatically installed)

## Installation

### Option 1: Using Conda (Recommended)

```bash
# Clone the repository
git clone https://github.com/yourusername/openneuro-nvd.git
cd openneuro-nvd

# Create a new conda environment with Python 3.10
conda create -n openneuro-nvd python=3.10

# Activate the environment
conda activate openneuro-nvd

# Install dependencies
pip install -r requirements.txt

# Install the package
pip install -e .
```

### Option 2: Using venv

```bash
# Clone the repository
git clone https://github.com/yourusername/openneuro-nvd.git
cd openneuro-nvd

# Create a virtual environment
python -m venv venv

# Activate the environment (Linux/macOS)
source venv/bin/activate

# Activate the environment (Windows)
# venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Install the package
pip install -e .
```

### Verify Installation

After installation, verify the tool is working:

```bash
openneuro-nvd --help
```

## Quick Start

### Basic Usage

Generate Niivue documents for all subjects in a dataset:

```bash
openneuro-nvd ds004731 \
    --template templates/freesurfer.json \
    --output ./output
```

This will generate `.nvd` (Niivue document) files, one per subject (e.g., `sub-01.nvd`, `sub-02.nvd`).

### With Specific Options

```bash
openneuro-nvd ds004731 \
    --template templates/freesurfer.json \
    --output ./output \
    --subjects sub-SM08 \
    --subjects sub-SM08 \
    --parallel 4 \
    --skip-missing \
    --verbose \
    --cache-dir ./cache
```

## Command-Line Options

```
openneuro-nvd DATASET_ID [OPTIONS]

Arguments:
  DATASET_ID          OpenNeuro dataset identifier (e.g., ds004731)

Options:
  -t, --template PATH       Path to JSON/Jinja2 template file [required]
  -o, --output PATH         Output directory for generated documents [required]
  -s, --subjects TEXT       Specific subjects to process (repeat flag for multiple subjects)
  --skip-missing           Skip subjects missing required files
  -p, --parallel INTEGER    Number of parallel workers (default: 1)
  --verbose                Enable verbose output (shows file discovery progress)
  --cache-dir PATH         Cache directory for GraphQL responses
  --validate-template      Validate template without generating
  --help                   Show this message and exit

Note: File discovery uses recursive GraphQL queries which can take several minutes
for large datasets on the first run. Results are cached for faster subsequent runs.
```

## Templates

Templates are JSON files with Jinja2 syntax that define how Niivue documents should be generated. They consist of two parts:

1. **Configuration** (`_config` section): Defines discovery rules and file requirements
2. **Document Template**: Defines the Niivue document structure

### Template Structure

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

### Template Variables

The following variables are available in templates:

| Variable | Type | Description |
|----------|------|-------------|
| `dataset_id` | string | Dataset identifier (e.g., "ds004230") |
| `version` | string | Dataset version tag (latest snapshot) |
| `subject_id` | string | Subject identifier (e.g., "sub-01") |
| `session_id` | string | Session identifier (e.g., "ses-01"), if applicable |
| `dataset` | object | Dataset metadata (name, description, summary, snapshot) |
| `participant` | object | Participant data from participants.tsv (if available) |
| `files` | array | List of file objects with filename, path, url, size |
| `files_by_name` | object | Dictionary mapping filename to file object |
| `readme` | string | Dataset README content |

### Configuration Options

#### Discovery

- `base_path`: Base directory path within the dataset (e.g., "derivatives/freesurfer")
- `subject_pattern`: Pattern for subject directories (e.g., "sub-*")
- `session_pattern`: Pattern for session directories (e.g., "ses-*")

#### Requirements

- `required_files`: List of file paths that must exist (relative to subject directory)
- `optional_files`: List of file paths that may exist

### Example Templates

#### Minimal Template

```json
{
  "_config": {
    "name": "Minimal Example",
    "discovery": {
      "subject_pattern": "sub-*"
    }
  },
  "title": "{{ dataset_id }} - {{ subject_id }}",
  "imageOptionsArray": [
    {% for file in files %}
    {
      "name": "{{ file.filename }}",
      "url": "{{ file.url }}",
      "colormap": "gray",
      "opacity": 1.0
    }{% if not loop.last %},{% endif %}
    {% endfor %}
  ]
}
```

#### FreeSurfer Template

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

## Validating Templates

Before generating documents, you can validate your template:

```bash
openneuro-nvd ds004731 \
    --template templates/freesurfer.json \
    --output ./output \
    --validate-template
```

This will show:
- Template name and configuration
- Required and optional files
- Variables used
- Data requirements
