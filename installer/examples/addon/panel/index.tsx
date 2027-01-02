import type { ControlPage, PanelModule } from '@panel/features/panelModules.ts';

function useWindow({ isSending, joints, moveJointFraction }: ControlPage) {
    return {
        railItem: {
            key: 'example_addon',
            icon: <span>◎</span>,
            label: 'Example Addon',
            caption: 'CENTER',
            // Does nothing while the user does not control the robot.
            onClick: () => joints.forEach(({ name }) => moveJointFraction(0.5, name)),
            disabled: !isSending,
        },
        window: null,
    };
}

const addon: PanelModule = { useWindow };
export default addon;
