from setuptools import setup, find_packages

setup(
    name="nycmta-station-display",
    version="0.1.0",
    description="A Python library for tracking MTA train status and real-time data.",
    author="Matthew Weisberg",
    url="https://github.com/Matthew-Weisberg/nycmta-station-display",
    license="MIT",
    packages=find_packages(where="src"),
    package_dir={"": "src"},
    include_package_data=True,
    install_requires=[
        "numpy",
        "openmeteo-requests>=1.5.0",
        "pandas>=2.3.0",
        "protobuf>=6.31.0",
        "pygame>=2.6.0",
        "requests>=2.26.0,<3.0.0",
        "toml>=0.10.2",
    ],
    classifiers=[
        "Programming Language :: Python :: 3",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
    ],
    python_requires=">=3.11",
)
