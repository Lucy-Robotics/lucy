from setuptools import find_packages
from setuptools import setup

package_name = "lucy_mujoco"

setup(
    name=package_name,
    version="0.0.0",
    packages=find_packages(exclude=["test"]),
    package_data={package_name: ["templates/*.j2"]},
    include_package_data=True,
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="Lucy Robotics Team",
    maintainer_email="contact@lucy-robotics.com",
    description="MuJoCo backend: simulates the servos of a robot with physics.",
    license="GPL-3.0",
    entry_points={
        "console_scripts": ["mujoco-bridge = lucy_mujoco.main:main"],
    },
    extras_require={
        "test": [
            "pytest",
        ],
    },
)
