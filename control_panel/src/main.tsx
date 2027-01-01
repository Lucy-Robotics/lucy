/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import '@fontsource/ibm-plex-mono/latin-300.css';
import '@fontsource/ibm-plex-mono/latin-400.css';
import '@fontsource/ibm-plex-mono/latin-400-italic.css';
import '@fontsource/ibm-plex-mono/latin-600.css';
import '@fontsource/ibm-plex-mono/latin-700.css';
import '@fontsource/orbitron/latin-400.css';
import '@fontsource/orbitron/latin-700.css';
import './index.css';
import './Utils/antdOnReact19.ts';
import App from './App.tsx';
import { ThemeProvider } from './contexts/ThemeContext.tsx';
import { themeService } from './Services/theme.service.ts';

// Initialize theme engine immediately so saved theme applies before first render
themeService.init();

const rootElement = document.getElementById('root');

const root = createRoot(rootElement as HTMLElement);
root.render(
    <StrictMode>
        <ThemeProvider>
            <App />
        </ThemeProvider>
    </StrictMode>
);
