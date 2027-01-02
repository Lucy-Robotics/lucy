/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { VideoCameraOutlined } from '@ant-design/icons';
import type { PanelModule } from '@panel/features/panelModules.ts';
import { useCloseOnRosDisconnect } from '@panel/hooks/useCloseOnRosDisconnect.ts';
import { usePersistentBoolean } from '@panel/hooks/usePersistentBoolean.ts';
import { StreamPlayerModal } from './StreamPlayerModal.tsx';
import { useLiveCameraSources } from './useLiveCameraSources.ts';

function useWindow() {
    const [isVisible, setIsVisible] = usePersistentBoolean('lucy_stream_visible');
    const { hasLiveCamera } = useLiveCameraSources();
    useCloseOnRosDisconnect(isVisible, () => setIsVisible(false));

    return {
        railItem: {
            key: 'stream',
            icon: <VideoCameraOutlined />,
            label: isVisible ? 'Hide stream window' : 'Show stream window',
            caption: 'STREAM',
            onClick: () => setIsVisible(v => !v),
            active: isVisible,
            disabled: !hasLiveCamera && !isVisible,
            disabledReason: 'No camera is publishing',
        },
        window: <StreamPlayerModal isVisible={isVisible} onClose={() => setIsVisible(false)} />,
    };
}

export default { useWindow } satisfies PanelModule;
