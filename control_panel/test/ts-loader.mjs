/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { globSync } from 'node:fs';
import { readFile } from 'node:fs/promises';
import { dirname, resolve as resolvePath } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { transform } from 'esbuild';

const EXTENSIONS = ['.ts', '.tsx', '.js', '/index.ts', '/index.js'];

const SOURCE = new URL('../src/', import.meta.url).href;
const TESTS = new URL('../test/', import.meta.url).href;
const ADDONS = new URL('../../modules/addons/', import.meta.url).href;

const CATALOG = { robot: ['inmoov_urdf', 'marty_urdf', 'so_arm101_urdf'], backend: ['emulator', 'gazebo', 'hardware', 'mujoco'], addon: ['poses', 'reset'] };
const NAMES = { inmoov_urdf: 'InMoov', marty_urdf: 'Built-in Marty', so_arm101_urdf: 'SO-ARM101', mujoco: 'MuJoCo' };
const MODULES = Object.entries(CATALOG).flatMap(([module_type, ids]) => ids.map((id) => ({ id, name: NAMES[id] ?? id, module_type, description: `The ${id} module.` })));
const VIRTUAL = { 'virtual:lucy-catalog': `export default ${JSON.stringify(MODULES)};` };

export async function resolve(specifier, context, next) {
    if (specifier in VIRTUAL) {
        return { url: `data:text/javascript,${encodeURIComponent(VIRTUAL[specifier])}`, shortCircuit: true };
    }
    if (specifier.startsWith('@panel/')) specifier = specifier.replace('@panel/', SOURCE);
    else if (specifier.startsWith('@panel-test/')) specifier = specifier.replace('@panel-test/', TESTS);
    // Modules have no node_modules: resolve their packages from the panel.
    else if (context.parentURL?.startsWith(ADDONS) && !specifier.startsWith('.')) context = { ...context, parentURL: SOURCE };
    try {
        return await next(specifier, context);
    } catch (error) {
        for (const extension of EXTENSIONS) {
            try {
                return await next(specifier + extension, context);
            } catch {
                // try the next extension
            }
        }
        throw error;
    }
}

// Vite's eager `import.meta.glob(..., { import: 'default' })`, the only form src/ uses.
const GLOB = /import\.meta\.glob\(\s*"([^"]+)"[^)]*\)/;

function expandGlob(code, path) {
    const pattern = code.match(GLOB)?.[1];
    if (!pattern) return code;
    const files = globSync(pattern, { cwd: dirname(path) }).sort(); // in order, as Vite does
    const imports = files.map((file, i) => `import glob${i} from ${JSON.stringify(pathToFileURL(resolvePath(dirname(path), file)).href)};`).join('');
    return imports + code.replace(GLOB, `{${files.map((file, i) => `${JSON.stringify(file.replaceAll('\\', '/'))}: glob${i}`)}}`);
}

const ASSET = /\.(md|png|jpe?g|gif|svg|webp|ico|glb|stl|dae|urdf|wasm|task)$/;

export async function load(url, context, next) {
    const [file, query = ''] = url.split('?');
    if (file.endsWith('.css')) return { format: 'module', source: '', shortCircuit: true };
    if (query === 'raw') {
        const text = await readFile(fileURLToPath(file), 'utf8');
        return { format: 'module', source: `export default ${JSON.stringify(text)};`, shortCircuit: true };
    }
    if (ASSET.test(file) || query === 'url') {
        return { format: 'module', source: `export default ${JSON.stringify(file)};`, shortCircuit: true };
    }
    if (!(url.startsWith(SOURCE) || url.startsWith(ADDONS)) || !/\.tsx?$/.test(url)) return next(url, context);
    const path = fileURLToPath(url);
    const { code } = await transform(await readFile(path, 'utf8'), {
        loader: url.endsWith('.tsx') ? 'tsx' : 'ts',
        define: { 'import.meta.env': '{}' },
        format: 'esm',
        jsx: 'automatic',
        sourcemap: 'inline',
        sourcefile: path,
    });
    return { format: 'module', source: expandGlob(code, path), shortCircuit: true };
}
