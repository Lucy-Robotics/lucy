from setuptools import find_packages
from setuptools import setup

package_name = "lucy_gazebo"

setup(
    name=package_name,
    version="0.0.0",
    packages=find_packages(exclude=["test"]),
    package_data={package_name: ["templates/*.j2"]},
    include_package_data=True,
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
        ("share/" + package_name + "/launch", ["launch/cameras.launch.py"]),
    ],
    install_requires=["setuptools", "Jinja2", "PyYAML"],
    zip_safe=True,
    maintainer="Lucy Robotics Team",
    maintainer_email="contact@lucy-robotics.com",
    description="Gazebo backend: what its lucyd units run.",
    license="GPL-3.0",
    extras_require={
        "test": [
            "pytest",
        ],
    },
)
