from setuptools import find_packages
from setuptools import setup

package_name = "lucy_teleop_gamepad"

setup(
    name=package_name,
    version="0.0.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        (
            "share/ament_index/resource_index/lucy_core_nodes",
            ["resource/lucy_core_nodes/" + package_name],
        ),
        (
            "share/ament_index/resource_index/lucy_core_launches",
            ["resource/lucy_core_launches/" + package_name],
        ),
        ("share/" + package_name, ["package.xml"]),
        ("share/" + package_name + "/launch", ["launch/joy.launch.py"]),
        ("share/" + package_name + "/config", ["config/joy.yaml"]),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="Lucy Robotics Team",
    maintainer_email="contact@lucy-robotics.com",
    description="Gamepad teleoperation: controls the robot with the buttons its module describes.",
    license="GPL-3.0",
    entry_points={
        "console_scripts": ["gamepad = lucy_teleop_gamepad.gamepad_node:main"],
    },
    extras_require={
        "test": [
            "pytest",
        ],
    },
)
