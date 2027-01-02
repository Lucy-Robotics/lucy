/*
 * Copyright 2025-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

/* Layout */
import { ConfigProvider, Layout, Grid, message, notification } from 'antd';
import { BrowserRouter as Router, useLocation } from 'react-router-dom';
import { useBootRouting } from './features/hardwareConfiguration/calibration/useBootRouting.ts';
import { useTourReplayRoute } from './features/controlTour/useTourReplayRoute.ts';
import { useState, useEffect, lazy, Suspense } from 'react';
import type { ComponentType } from 'react';

/* Pages */
import { RobotControlPanel } from './Pages/RobotControlPanel';
const Configuration = lazy(() => import('./Pages/Configuration').then(module => ({ default: module.default })));
import { NotFound } from './Pages/NotFound';

/* Contexts */
import { ActiveHardwareRosProvider } from './contexts/ActiveHardwareRosContext';
import { PaginatedCategoriesProvider } from './contexts/PaginatedCategoriesContext';
import { useTheme } from './contexts/ThemeContext';
import { RobotInstancesProvider, useRobotInstancesContext } from './contexts/RobotInstancesContext';
import { SwitchHoldProvider } from './contexts/SwitchHoldContext';

/* Components */
import { AuthForm } from './Components/AuthForm';
import { LucyLoader } from './Components/LucyLoader';
import { LucyStopped } from './Components/LucyStopped';
import { Page } from './Components/Page';
import { GettingStartedModal } from './Components/GettingStartedModal';
import { RemoteControlBorder } from './Components/RemoteControlBorder';

/* Constants */
import { ROUTES } from './Constants/routes.ts';
import { CONTROL_PATHS, MODULE_PAGES } from './features/panelModules.ts';

const { useBreakpoint } = Grid;

const CONTROL_PAGE = {
    component: RobotControlPanel,
    removeScrollbars: true,
    loadingLabel: 'LOADING CONTROL PANEL',
    loadingDetail: 'Preparing the robot control panel.',
};

const PAGE_CONFIG: Record<string, {
    component: ComponentType;
    removeScrollbars: boolean;
    loadingLabel: string;
    loadingDetail: string;
}> = {
    ...Object.fromEntries([ROUTES.control, ...CONTROL_PATHS].map((path) => [path, CONTROL_PAGE])),
    [ROUTES.robotConfiguration]: {
        component: Configuration,
        removeScrollbars: false,
        loadingLabel: 'LOADING ROBOT CONFIGURATION',
        loadingDetail: 'Preparing the robot configuration page.',
    },
    ...Object.fromEntries(MODULE_PAGES.map((page) => [page.path, page])),
};

const RoutedPage = () => {
    const { pathname } = useLocation();
    useBootRouting();
    useTourReplayRoute();
    const screens = useBreakpoint();
    const { isClosed } = useRobotInstancesContext();
    const page = PAGE_CONFIG[pathname];
    const PageComponent = page?.component ?? NotFound;
    let removeScrollbars = page?.removeScrollbars ?? false;

    if (!page?.component) {
        removeScrollbars = true;
    } else if (!screens.md) {
        removeScrollbars = false;
    }

    // With its header, which dials the bridge again once Lucy is back.
    if (isClosed) return <Page showHeader title contentStyle={{ display: 'grid', placeContent: 'center' }}><LucyStopped /></Page>;

    return (
        <Page
            showHeader
            title
            removeScrollbars={removeScrollbars}
        >
            {page ? (
                <Suspense
                    fallback={
                        <LucyLoader
                            label={page.loadingLabel}
                            detail={page.loadingDetail}
                        />
                    }
                >
                    <PageComponent />
                </Suspense>
            ) : (
                <PageComponent />
            )}
        </Page>
    );
};

function redrawOpenNotices() {
    notification.config({});
    message.config({});
}

function App() {
    const { antdThemeConfig } = useTheme();
    const localPassword: string | undefined = import.meta.env.VITE_LOCAL_PASSWORD;
    const localUsername: string | undefined = import.meta.env.VITE_LOCAL_USERNAME;
    const [isAuthenticated, setIsAuthenticated] = useState<boolean>(false);
    const [authError, setAuthError] = useState<string>('');

    useEffect(() => {
        ConfigProvider.config({ holderRender: (notice) => <ConfigProvider theme={antdThemeConfig}>{notice}</ConfigProvider> });
        redrawOpenNotices();
    }, [antdThemeConfig]);

    useEffect(() => {
        const savedAuth = localStorage.getItem('lucy_auth');
        if (savedAuth) {
            try {
                const { timestamp } = JSON.parse(savedAuth);

                const now = Date.now();
                const authTime = new Date(timestamp).getTime();
                if (now - authTime < 60 * 60 * 1000) { // 1 hour validity
                    setIsAuthenticated(true);
                } else {
                    localStorage.removeItem('lucy_auth');
                }
                // eslint-disable-next-line @typescript-eslint/no-unused-vars
            } catch (error) {
                localStorage.removeItem('lucy_auth');
            }
        }
    }, []);

    const handleLogin = (user: string) => {
        setIsAuthenticated(true);
        setAuthError('');
        localStorage.setItem('lucy_auth', JSON.stringify({
            username: user,
            timestamp: new Date().toISOString()
        }));
    };

    if (localPassword && localUsername && !isAuthenticated) {
        return (
            <ConfigProvider theme={antdThemeConfig}>
                <AuthForm onLogin={handleLogin} error={authError} />
            </ConfigProvider>
        );
    }

    return (
        <ConfigProvider theme={antdThemeConfig}>
            <Router>
                <PaginatedCategoriesProvider>
                    <ActiveHardwareRosProvider>
                        <RobotInstancesProvider>
                            <SwitchHoldProvider>
                                <Layout style={{ minHeight: '100vh' }}>
                                    <RoutedPage />
                                    <GettingStartedModal />
                                    <RemoteControlBorder />
                                </Layout>
                            </SwitchHoldProvider>
                        </RobotInstancesProvider>
                    </ActiveHardwareRosProvider>
                </PaginatedCategoriesProvider>
            </Router>
        </ConfigProvider>
    );
}

export default App;
