from glob import glob

from setuptools import find_packages
from setuptools import setup

package_name = "lucy_navigation"

setup(
    name=package_name,
    version="0.0.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
        ("share/" + package_name + "/launch", glob("launch/*.launch.py")),
        ("share/" + package_name + "/config", glob("config/*.yaml")),
        ("share/" + package_name + "/behavior_trees", glob("behavior_trees/*.xml")),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="Lucy Robotics Team",
    maintainer_email="contact@lucy-robotics.com",
    description="Autonomous navigation of a car-like robot through the Ackermann mux.",
    license="GPL-3.0",
    entry_points={
        "console_scripts": [
            "cmd_vel_bridge = lucy_navigation.cmd_vel_bridge_node:main",
        ],
    },
    extras_require={
        "test": [
            "pytest",
        ],
    },
)
