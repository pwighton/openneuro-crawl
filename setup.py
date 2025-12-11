from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

setup(
    name="openneuro-crawl",
    version="0.1.0",
    author="Your Name",
    author_email="your.email@example.com",
    description="A collection of tools to crawl neuroimaging datasets on OpenNeuro",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/yourusername/openneuro-crawl",
    packages=find_packages(),
    classifiers=[
        "Development Status :: 3 - Alpha",
        "Intended Audience :: Science/Research",
        "Topic :: Scientific/Engineering :: Medical Science Apps.",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
    ],
    python_requires=">=3.8",
    install_requires=[
        "click>=8.0",
        "jinja2>=3.0",
        "requests>=2.28",
        "pydantic>=2.0",
    ],
    entry_points={
        "console_scripts": [
            "openneuro-nvd=openneuro_crawl.cli:main",
            "openneuro-brainchart=openneuro_crawl.brainchart_cli:main",
            "openneuro-fs=openneuro_crawl.openneuro_fs_cli:main",
        ],
    },
)
