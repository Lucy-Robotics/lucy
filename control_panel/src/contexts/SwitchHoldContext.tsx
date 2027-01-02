/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { createContext, useContext, useLayoutEffect, useState, type ReactNode } from 'react';

const IsHeldContext = createContext(false);
const SetIsHeldContext = createContext<(isHeld: boolean) => void>(() => undefined);

/** Tells the parts around the control page, such as the header, that it is being held during a switch. */
export function SwitchHoldProvider({ children }: { children: ReactNode }) {
    const [isHeld, setIsHeld] = useState(false);
    return (
        <SetIsHeldContext.Provider value={setIsHeld}>
            <IsHeldContext.Provider value={isHeld}>{children}</IsHeldContext.Provider>
        </SetIsHeldContext.Provider>
    );
}

export const useIsSwitchHeld = () => useContext(IsHeldContext);

export function useShareSwitchHold(isHeld: boolean): void {
    const setIsHeld = useContext(SetIsHeldContext);
    useLayoutEffect(() => {
        setIsHeld(isHeld);
        return () => setIsHeld(false);
    }, [isHeld, setIsHeld]);
}
