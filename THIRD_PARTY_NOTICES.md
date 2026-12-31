# Third-Party Notices and Attribution

The AccessTwin 2.0 [MIT License](LICENSE) applies solely to project-owned source code, documentation, and original assets created for this repository. It does not override, replace, or alter the license terms of any third-party software, libraries, container images, or assets referenced or used by this project.

## 1. Embedded / Redistributed Assets in Source Code

### Inline SVG Navigation Icons (`frontend/src/components/Sidebar.tsx`)

- **Provenance Status:** Unverified exact upstream origin (`Sidebar.tsx` contains no inline attribution header). Several 24×24 stroke-based SVG icon paths (such as `inventory`, `simulator`, `recommendations`, and `settings`) match or closely resemble icon geometry from **Feather Icons** (MIT) and **Lucide** (ISC, forked from Feather Icons).
- Because both Feather and Lucide require preserving their copyright and permission notices when substantial portions of their icon sets or paths are used, both complete notices are preserved below:

#### Feather Icons (MIT License)

```text
The MIT License (MIT)

Copyright (c) 2013-2017 Cole Bemis

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

#### Lucide Icons (ISC License)

```text
ISC License

Copyright (c) for portions of Lucide are held by Cole Bemis 2013-2022 as part of Feather (MIT). All other copyright (c) for Lucide are held by Lucide Contributors 2022.

Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.
```

### Brand Mark and Fonts

- **Logo & Favicon (`frontend/src/components/BrandLogo.tsx`, `frontend/public/favicon.svg`):** Original geometric SVG mark created for AccessTwin 2.0.
- **Fonts (`frontend/src/index.css`):** References local/system font stacks (`Inter`, `Bahnschrift`, `JetBrains Mono`, `Segoe UI`, `system-ui`, `sans-serif`, `monospace`). No font binaries are bundled in the repository and no external font CDNs are loaded.

---

## 2. Referenced Python Dependencies (Not Redistributed in Source)

Python dependencies declared in `backend/requirements.txt` and `backend/requirements-dev.txt` are installed separately by the user into a local virtual environment and are not vendored in this repository. Notable license obligations include:

### `psycopg` and `psycopg-binary` (`3.3.11`) — LGPL-3.0-only
- **Upstream:** `psycopg` (<https://www.psycopg.org/>)
- **License:** GNU Lesser General Public License v3.0 only (`LGPL-3.0-only`), Copyright (C) 2007 Free Software Foundation, Inc. (<https://fsf.org/>).
- **Obligations:** Standard Python dynamic import usage is compatible with MIT-licensed application code. However, if you redistribute `psycopg` or `psycopg-binary` (for example, inside a packaged container image or bundled executable), you must preserve the LGPL-3.0 copyright and license notices and comply with LGPL-3.0 requirements (including providing source availability or relinking capability for the `psycopg` library itself).

### `certifi` (`2026.11.20`) — MPL-2.0
- **Upstream:** `certifi` (extracted from Mozilla's `certdata.txt` CA root certificate bundle)
- **License:** Mozilla Public License 2.0 (`MPL-2.0`, <http://mozilla.org/MPL/2.0/>).
- **Obligations:** Weak file-level copyleft. Any modifications to `certifi` files must remain under MPL-2.0, and the MPL-2.0 notice must be preserved if redistributed.

### Other Direct & Transitive Python Packages
- **MIT:** `fastapi`, `pydantic`, `pydantic-settings`, `pydantic_core`, `SQLAlchemy`, `alembic`, `anyio`, `PyJWT`, `pytest`, `Mako`, `annotated-doc`, `annotated-types`, `iniconfig`, `pluggy`, `typing-inspection`
- **MIT-0:** `cffi`
- **MIT AND PSF-2.0:** `greenlet`
- **PSF-2.0:** `typing_extensions`
- **BSD-3-Clause:** `uvicorn`, `httpx`, `httpcore`, `h11` (MIT), `networkx`, `numpy`, `scikit-learn`, `scipy`, `click`, `cloudpickle`, `colorama`, `idna`, `joblib`, `MarkupSafe`, `pycparser`, `python-dotenv`, `starlette`, `threadpoolctl`
- **BSD-2-Clause:** `Pygments`
- **Apache-2.0:** `tzdata`, `opentelemetry-api`
- **Dual-licensed (Apache-2.0 OR BSD):** `cryptography` (`Apache-2.0 OR BSD-3-Clause`), `packaging` (`Apache-2.0 OR BSD-2-Clause`)

---

## 3. Referenced Frontend Dependencies (Not Redistributed in Source)

Frontend packages declared in `frontend/package.json` and pinned in `frontend/package-lock.json` are installed via npm and not committed to the repository.

### `caniuse-lite` (`1.0.30001835`) — CC-BY-4.0
- **Upstream:** `browserslist/caniuse-lite` (Author: Ben Briggs)
- **License:** Creative Commons Attribution 4.0 International (`CC-BY-4.0`).
- **Scope & Obligations:** Build-time `devDependency` pulled transitively via `browserslist` / Vite tooling (not bundled into `frontend/dist/`). If `caniuse-lite` data is redistributed, appropriate CC-BY-4.0 attribution must be preserved.

### Other Direct & Transitive npm Packages
- **MIT:** `react`, `react-dom`, `@types/react`, `@types/react-dom`, `vite`, `@vitejs/plugin-react`, `@babel/*`, `@esbuild/*`, `@rollup/*`, `postcss`, `browserslist`, `nanoid`, etc.
- **Apache-2.0:** `typescript`, `baseline-browser-mapping`
- **BSD-3-Clause:** `source-map-js`
- **ISC:** `electron-to-chromium`, `lru-cache`, `picocolors`, `semver`, `yallist`

---

## 4. External Services and Container Images

The local development environment (`compose.yaml` and `scripts/risk_lab.py`) references external container images pulled from upstream registries. These images are not built or redistributed in this repository:

- **Keycloak (`quay.io/keycloak/keycloak:26.8.4`)**: Keycloak is licensed under **Apache-2.0**. Upstream container images also include base operating system packages (e.g., Red Hat UBI / Fedora components) governed by their respective licenses.
- **PostgreSQL (`postgres:17`)**: PostgreSQL is licensed under the **PostgreSQL License** (permissive). Upstream Docker Hub images also include base OS packages (Debian) governed by their respective licenses.
