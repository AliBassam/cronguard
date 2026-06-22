from setuptools import setup, find_packages

setup(
    name="cronguard",
    version="0.1.0",
    description="Validate cron job business outcomes beyond exit codes",
    author="Ali Bassam",
    author_email="contact@alibassam.com",
    url="https://github.com/AliBassam/cronguard",
    license="MIT",
    packages=find_packages(),
    python_requires=">=3.10",
    install_requires=["pyyaml>=6.0"],
    extras_require={
        "postgres": ["psycopg2-binary>=2.9"],
    },
    entry_points={
        "console_scripts": [
            "cronguard=cronguard.cli:main",
        ],
    },
    classifiers=[
        "Development Status :: 3 - Alpha",
        "Intended Audience :: Developers",
        "Intended Audience :: System Administrators",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Topic :: System :: Monitoring",
        "Topic :: System :: Systems Administration",
    ],
)
