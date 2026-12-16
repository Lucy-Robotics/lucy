import sys

from setuptools import find_packages
from setuptools import setup

package_name = "lucy_teleop"

setup(
    name=package_name,
    version="0.0.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
    ]
    + (
        []
        if sys.platform == "win32"
        else [
            (
                "share/ament_index/resource_index/lucy_core_nodes",
                ["resource/lucy_core_nodes/" + package_name],
            )
        ]
    ),
    install_requires=["setuptools", "pyserial", "PyYAML"],
    zip_safe=True,
    maintainer="Lucy Robotics Team",
    maintainer_email="contact@lucy-robotics.com",
    description="Leader-arm teleoperation: the robot follows a SO-101 leader arm.",
    license="GPL-3.0",
    entry_points={
        "console_scripts": ["leader = lucy_teleop.leader_node:main"],
    },
    extras_require={
        "test": [
            "pytest",
        ],
    },
)
