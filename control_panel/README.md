# Lucy Control Panel
<!-- Advanced web-based control interface for InMoov humanoid robots with real-time 3D visualization -->

[![Discord](https://img.shields.io/discord/1272611839775084564?label=Discord&logo=discord&logoColor=white&color=5865F2)](https://discord.com/invite/g4KNZ3eeBd)

The default web interface of Lucy. Technical docs: [docs/README.md](docs/README.md).

---

## Install and run

The panel is part of the Lucy repo (`control_panel/`, ignored by colcon). `python3 install.py` installs its dependencies with yarn and builds it; `python3 Lucy.py` serves it when you enable **Control Panel** (default port 4004). Node.js and Yarn come from the Pixi environment.

From the repo root:

| Task | Command |
|---|---|
| Install dependencies | `pixi run panel-install` |
| Dev server (hot reload) | `pixi run panel-dev` (or `pixi run control-panel`) |
| Production build | `pixi run panel-build` |
| Build and serve the production bundle | `pixi run panel-prod` |

The yarn scripts also run from `control_panel/` through Pixi: `pixi run yarn build` (tsc + Vite), `pixi run yarn quickbuild` (Vite only), `pixi run yarn lint`, `pixi run yarn test`.

The app listens on `VITE_PORT` (default 4004). Vite proxies `/api` to the lucy_api of the robot lucyd runs, else to `127.0.0.1:9180` (`PORT_API`); the panel dials `/api/ros`. It also proxies `/lucyd` to the local lucyd WebSocket, only for loopback clients: the dev server listens on the LAN and lucyd can start and stop hardware units, so open the panel on `localhost` to use the `/lucyd` relay (a LAN browser is refused). `/api` is not guarded this way.

### HTTPS (self-signed certificates)

Required when the robot's ROS Bridge runs over HTTPS / WSS:

```sh
cd certs && ./generate_certificate.sh && cd ..
```

Then set in `.env`:

```env
VITE_HTTPS=true
VITE_SSL_CERT_PATH=./certs/cert.pem
VITE_SSL_KEY_PATH=./certs/key.pem
```

---

## Configuration

### Environment Variables

Copy `control_panel/.env.example` to `control_panel/.env` to configure the application:

```env
# Authentication (both required for password protection)
VITE_LOCAL_USERNAME=admin
VITE_LOCAL_PASSWORD=5d41402abc4b2a76b9719d911017c592

VITE_PORT=4004
VITE_OVERRIDE_ROS_BRIDGE_SERVER_URL=

VITE_ENABLE_LOGS=true

# Hardware YAML editor (`/robot-configuration`): header shows `robot_name` from loaded YAML (via ROS config/get).
```

### Authentication Setup

1. **Username**: Set `VITE_LOCAL_USERNAME` to your desired username
2. **Password**: Set `VITE_LOCAL_PASSWORD` to the MD5 hash of your password
   - Generate MD5 hash: `echo -n "yourpassword" | md5sum`
   - Example: Password "lucy123" → MD5 hash "5d41402abc4b2a76b9719d911017c592"

**Note**: If either `VITE_LOCAL_USERNAME` or `VITE_LOCAL_PASSWORD` is not set, the application will run without authentication.

---

## Tests

```bash
cd control_panel && pixi run yarn test
```

CI runs the panel checks in `.github/workflows/ci.yml`.

---

## Documentation

For more details on creation processes, troubleshooting, and other guidance, visit the [Lucy Robotics documentation](https://docs.lucy-robotics.com).

---

## Contributing

See [CONTRIBUTING.md](../.github/CONTRIBUTING.md) and the [Code of Conduct](../.github/CODE_OF_CONDUCT.md).

---

## License

This project is licensed under the terms of the GNU GPL V3 License.

See the [LICENSE](LICENSE) file for details.

---

## Acknowledgments

- 🎉 [InMoov Project](https://inmoov.fr/): original design by Gael Langevin<br>
- 🎉 **All contributors** to the InMoov community<br>
- 🎉 [React Three Fiber](https://docs.pmnd.rs/react-three-fiber): 3D rendering capabilities<br>
- 🎉 [Three.js](https://threejs.org/): WebGL 3D graphics library<br>

---

## Contact

- 📧 Email: [contact@lucy-robotics.com](mailto:contact@lucy-robotics.com)<br>
- 🌍 GitHub Organization: [Lucy Robotics](https://github.com/lucy-robotics)<br>

---

Made with ❤️ by the Lucy Robotics Team !