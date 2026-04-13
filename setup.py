from setuptools import setup, find_packages

setup(
    name="amz-asin-analyzer",
    version="0.1.0",
    packages=find_packages(),
    install_requires=[
        "requests>=2.31.0",
        "rich>=13.7.0",
        "click>=8.1.7",
        "python-dotenv>=1.0.0",
    ],
    entry_points={
        "console_scripts": [
            "asin-analyze=amz_asin_analyzer.cli:main",
        ],
    },
    python_requires=">=3.11",
    description="Competitive intelligence analyzer for Amazon ASINs",
    url="https://github.com/yourusername/amz-asin-analyzer",
)
