
#!/usr/bin/env python3
"""
Setup script for Vireon-INTEL
AI-Powered Dark Web OSINT Tool Suite
"""

from setuptools import setup, find_packages
from pathlib import Path
import sys

# Check Python version
if sys.version_info < (3, 11):
    print("Error: Vireon-INTEL requires Python 3.11 or later.")
    sys.exit(1)

# Read README
this_directory = Path(__file__).parent
long_description = (this_directory / "README.md").read_text(encoding='utf-8')

# Read requirements
def read_requirements(filename):
    """Read requirements from file"""
    requirements = []
    try:
        with open(filename, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#'):
                    requirements.append(line)
    except FileNotFoundError:
        pass
    return requirements

# Core requirements
install_requires = [
    'flask>=3.0.0',
    'flask-cors>=4.0.0',
    'aiohttp>=3.9.1',
    'requests>=2.31.0',
    'beautifulsoup4>=4.12.2',
    'selenium>=4.15.2',
    'stem>=1.8.2',
    'pysocks>=1.7.1',
    'openai>=1.3.7',
    'anthropic>=0.7.8',
    'google-generativeai>=0.3.2',
    'pillow>=10.1.0',
    'pandas>=2.1.4',
    'numpy>=1.24.3',
    'reportlab>=4.0.7',
    'python-dotenv>=1.0.0',
    'cryptography>=41.0.7',
    'dnspython>=2.4.2',
    'tldextract>=5.1.1',
    'validators>=0.22.0',
    'arrow>=1.3.0',
    'nltk>=3.8.1',
]

# Optional dependencies
extras_require = {
    'dev': [
        'pytest>=7.4.3',
        'pytest-asyncio>=0.21.1',
        'pytest-cov>=4.1.0',
        'black>=23.11.0',
        'flake8>=6.1.0',
        'mypy>=1.7.1',
        'pre-commit>=3.5.0',
    ],
    'ml': [
        'scikit-learn>=1.3.2',
        'transformers>=4.35.2',
        'torch>=2.1.0',
    ],
    'analysis': [
        'yara-python>=4.3.1',
        'ssdeep>=3.4',
        'python-magic>=0.4.27',
    ],
    'docs': [
        'sphinx>=7.1.2',
        'sphinx-rtd-theme>=1.3.0',
        'myst-parser>=2.0.0',
    ]
}

# All extras
extras_require['all'] = []
for extra_deps in extras_require.values():
    extras_require['all'].extend(extra_deps)

setup(
    name="vireon-intel",
    version="1.0.0",
    description="AI-Powered Dark Web OSINT Tool Suite",
    long_description=long_description,
    long_description_content_type="text/markdown",
    author="Vireon Intel Team",
    author_email="contact@vireon-intel.com",
    url="https://github.com/vireon-intel/vireon-intel",
    project_urls={
        "Documentation": "https://vireon-intel.readthedocs.io/",
        "Source Code": "https://github.com/vireon-intel/vireon-intel",
        "Bug Tracker": "https://github.com/vireon-intel/vireon-intel/issues",
        "Funding": "https://github.com/sponsors/vireon-intel",
    },
    license="MIT",
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "Intended Audience :: Information Technology", 
        "Intended Audience :: Legal Industry",
        "Intended Audience :: Science/Research",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Topic :: Internet :: WWW/HTTP :: Indexing/Search",
        "Topic :: Scientific/Engineering :: Information Analysis",
        "Topic :: Security",
        "Topic :: Software Development :: Libraries :: Python Modules",
    ],
    keywords=[
        "osint", "dark-web", "ai", "cybersecurity", "investigation", 
        "tor", "intelligence", "analysis", "scraping", "search"
    ],
    packages=find_packages(exclude=["tests", "tests.*", "docs", "docs.*"]),
    include_package_data=True,
    package_data={
        "": ["*.html", "*.css", "*.js", "*.json", "*.yml", "*.yaml", "*.md"],
        "static": ["*"],
        "templates": ["*"],
    },
    python_requires=">=3.11",
    install_requires=install_requires,
    extras_require=extras_require,
    entry_points={
        "console_scripts": [
            "vireon-intel=main:main",
            "vireon=main:main",
        ],
    },
    zip_safe=False,
    platforms=["any"],
    
    # Additional metadata
    maintainer="Vireon Intel Team",
    maintainer_email="maintainers@vireon-intel.com",
    download_url="https://github.com/vireon-intel/vireon-intel/archive/v1.0.0.tar.gz",
    
    # Custom commands for development
    cmdclass={},
    
    # Test configuration
    test_suite="tests",
    tests_require=extras_require['dev'],
)

# Post-install message
print("""
╦  ╦╦╦═╗╔═╗╔═╗╔╗╔   ╦╔╗╔╔╦╗╔═╗╦  
╚╗╔╝║╠╦╝║╣ ║ ║║║║───║║║║ ║ ║╣ ║  
 ╚╝ ╩╩╚═╚═╝╚═╝╝╚╝   ╩╝╚╝ ╩ ╚═╝╩═╝

AI-Powered Dark Web OSINT Tool Suite v1.0.0

Installation complete! 

Quick start:
1. Set up your API keys in environment variables
2. Install Tor: https://www.torproject.org/
3. Run: python main.py

For detailed instructions, see: README.md

⚠️  EDUCATIONAL USE ONLY ⚠️
This tool is for lawful investigative purposes only.
""")
