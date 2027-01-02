const joint = (name: string, parent: string, child: string, xyz: string, axis: string) => `
  <link name="${child}"/>
  <joint name="${name}" type="revolute">
    <parent link="${parent}"/><child link="${child}"/><origin xyz="${xyz}"/><axis xyz="${axis}"/>
    <limit lower="-1.7" upper="1.7" effort="1" velocity="1"/>
  </joint>`;

export const ARM_URDF = `<robot name="arm"><link name="world"/>
  ${joint('Base', 'world', 'turret', '0 0 0.1', '0 0 1')}
  ${joint('Shoulder', 'turret', 'upper', '0 0 0', '0 1 0')}
  ${joint('Elbow', 'upper', 'lower', '0 0 0.1', '0 1 0')}
  ${joint('Wrist', 'lower', 'hand', '0.1 0 0', '0 1 0')}
  <link name="tip"/>
  <joint name="hand_to_tip" type="fixed"><parent link="hand"/><child link="tip"/><origin xyz="0.05 0 0"/></joint>
  <lucy_tcp name="hand" link="tip"/>
</robot>`;
