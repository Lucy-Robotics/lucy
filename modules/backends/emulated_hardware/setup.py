from setuptools import find_packages
from setuptools import setup

package_name = "lucy_emulated_hardware"

setup(
    name=package_name,
    version="0.0.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="Lucy Robotics Team",
    maintainer_email="contact@lucy-robotics.com",
    description="Emulates the servos the hardware backend drives, with MuJoCo physics.",
    license="GPL-3.0",
    entry_points={
        "console_scripts": [
            "simulated-arm = lucy_emulated_hardware.simulated_arm:main"
        ],
    },
    extras_require={
        "test": [
            "pytest",
        ],
    },
)
