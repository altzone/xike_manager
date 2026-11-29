# CLAUDE.md - SwitchPilot Project Guide

## Project Overview
SwitchPilot is a web management proxy for Xikestor SKS3200-8E2X network switches. It wraps the switch's chaotic HTTP API into a clean Vue 3 + FastAPI interface with real-time monitoring, VLAN management, and multi-switch support.

## Architecture
```
frontend/ (Vue 3 + Vite + Tailwind CSS 4)
├── src/main.css        # Design tokens (light/dark via CSS variables + @theme inline), base styles, .card/.input/.table primitives
├── src/views/          # Layout (shell: sidebar, top bar, toasts), SwitchView (switch context + ping), Dashboard, SwitchDashboard
│                       # (overview), Ports, Vlans, Lag, Monitoring (MAC + static entries), System, Users, Login, Setup
├── src/components/     # Faceplate (front panel), Tip, AuthShell, ui/ (Icon, Btn, Badge, Toggle, Modal, ConfirmDialog, EmptyState, Stat)
├── src/composables/    # useApi (ApiError, 401 redirect), useSSE (stream token, reconnect), useToast, useConfirm, useTheme
├── src/stores/         # Pinia: auth (token/role, refresh), switches (list, current switch, live status)
├── src/i18n/           # 12 language files (en, fr, zh, es, pt, ar, de, ru, ja, ko, tr, it), all keys in every file
└── nginx.conf          # Serves frontend + proxies /api to uvicorn

backend/ (Python 3.12 + FastAPI)
├── main.py             # All API routes + demo mode conditional logic
├── switch_client.py    # Xikestor HTTP API client (all switch communication)
├── auth.py             # JWT (PyJWT) + bcrypt (passwords cut to 72 bytes, as bcrypt 4 did; bcrypt 5 refuses longer)
├── db.py               # SQLite schema + OUI import
├── sse.py              # Server-Sent Events for live stats: one shared reading (_Feed) per switch
├── demo.py             # Demo mode simulated data (branch: demo)
├── oui.csv             # IEEE OUI vendor database (39K entries)
└── requirements.txt

Docker: single container (nginx + supervisor + uvicorn)
```

## Key Technical Details

### Switch API
- Switch at http://SWITCH_IP:80, login via GET /authorize with MD5 hashed credentials
- All config via JSON POST endpoints (port_vlan_cfg.json, tag_vlan_cfg.json, etc.)
- Port mapping: on 1.0.0.x firmware the SFP+ ports 9 and 10 are SWAPPED relative to the firmware's JSON indexes, on 2.0.0.x they match (issue #3; `default_swap_sfp(fw_ver)` picks the default when a switch is added and in the migration). It is a per-switch setting (`switches.swap_sfp_9_10`, `PUT /api/switches/{id}/port-mapping`) applied only through `SwitchClient.to_internal()` / `to_user()`; never translate ports anywhere else
- Cookie-based session, auto-relogin on expiry
- Removed in 1.0.0.5+: time/SNTP and EEE (`_get(..., default=None)` -> None: empty body, 404, or on 1.0.0.6 `400` "Invalid request", its answer to any unknown endpoint; the API answers `{"supported": false}`)
- LAG groups are 0-15 on both firmware lines, group 0 included (groups made on the switch's own page can be in 0; `Lag.vue` keys groups by type and number)
- 1.0.0.x LAG (2.4.2): `_lag_body_v1` sends what its own page sends (link_aggregation.html, the same in 1.0.0.3/1.0.0.4/1.0.0.6, read in Xikestor's images): rows in front-panel order (`V1_LAG_PAGE_ROW`, index 10 before 9), each port's type, LACP timeout only for LACP, group for static LAG and LACP, `system_priority` last; no `portPriorityId` (not in the page nor in the switch's port_trunk.c). Any non-empty answer is a failure (the page's rule). The POST saves by itself (no save_*.json for LAG). Checked with `_write_checked(..., saved_by_write=True)`: read-back, put-back on a difference
- Load on the switch (2.3.3): every live stream of a switch reads one `sse._Feed` (one poll loop, run while a stream listens): port counters every 3 s, status and port settings every 30 s, after a write (`SwitchClient.writes`) and when a link changes. `/ping` answers from `recent_status()` when the switch answered within 10 s (`answered_at`). The page closes its stream and skips the ping while the tab is hidden. One tab = 0.4 request/s (was 1.1 per tab)

### Firmware 2.0.0.x (V2)
- A different web API for almost every setting; `SwitchClient.is_v2()` (from status.json `fw_ver`) picks the format. Formats follow the native web UI built into the official 2.0.0.x image (port settings also verified on a 2.0.0.3 unit)
- Writes are allowed per feature by `V2_WRITABLE` / `_require_writable` (501 before anything is sent); EEE and time/SNTP stay read-only. LAG and storm control were read-only in 2.3.1-2.3.2. LAG is writable again from 2.3.4: on tavalin's 2.0.0.3, 2.2.0's request (every key for every port, 891 bytes) was followed by a management outage until a power cycle (the switch kept forwarding), while the same changes from its own page (only each type's keys, 258/392 bytes) worked; `_lag_body_v2` sends the page's request byte for byte (test against that HAR). Storm control is writable again from 2.3.3 for 1-65 Mbps (`V2_STORM_MAX`): that unit keeps storm limits in 16 bits of kbit/s: read back = (Mbps × 1000 mod 65536) // 1000, exact up to 65 Mbps, wrapped above (500 → 41, 1000 → 16; 12 rates measured with its own page; the web app reads and writes 32 bits, the meter layer truncates; whether the hardware enforces the wrapped value is unknown; `v2_mock` wraps the same way). Seen working on that unit: ports, VLANs, STP, IGMP, storm control (set from SwitchPilot, read back on its own page)
- Every V2 write goes through `_write_checked` (or `_apply_vlans_v2`): the native request, a read-back (the firmware answers 200 even when it ignores a request), on a mismatch or an error the previous state put back and checked (502, nothing saved), else `save_all()` (`save_all_configs.json`, the only persistence on V2). Not read back: port settings, the management address, MAC table clear
- VLANs: one 802.1Q table (`tag_vlan.json`: GET is an SSE stream, POST `updatedVlans`/`deletedVlans`), PVID + frame type via `port_vlan.json`. STP: `stp_rstp_mode` + `psel_cbox<N>`, every POST resets enable/mode/edges. Loop detection is global (timers read 0 while off) and exclusive with STP. Storm control per port and type, JSON numbers, Mbps (1-65). IGMP reads `fast-leave`/`report-flood` (missing = off). Static MACs keyed by VLAN; the dynamic table comes 50 entries at a time. 2.0.0.3 sends the MAC tables as `data: [...]` lines, and an empty static table as no JSON at all (`_get(..., empty=[])`)
- Never on V2: `mac_save_static_mac_entries.json` (erases the saved static MACs), `logout.json` (logs out every session); never probe unknown URLs (`system_reboot.json`, `factory_reset.json` and `/exit` act on any method)
- One request at a time per V2 switch (`_gate`); MAC reads and `save_all()` share `_mac_lock` (one MAC read position per switch)
- 2.0.0.3 reads `port_states` back with 10 entries (entry 0 = port 1) instead of 11; its own page still writes 11 (entry p = port p). `vlan_write_layout()` confirms the write layout once per switch with a temporary VLAN (4094 or the highest free ID) before any real VLAN write
- Tests: `backend/tests/v2_mock.py` simulates the V2 handlers (`V2Vlans`, `V2L2`)

### Hardware Limits (MaxLinear MxL86282S)
- PVID/FID (native VLAN): 0-63 max on 1.0.0.x (2.0.0.x: any VLAN 1-4094)
- Tag VLAN entries: 111 max on 1.0.0.x (2.0.0.x: 100 VLANs, names of 16 bytes on the switch)
- SNTP: IP only (no hostnames - backend resolves DNS)
- No management VLAN support
- No syslog/event log
- Port descriptions not on hardware (stored in SQLite)
- Speed values: switch returns "2500MbpsFull" but POST expects "2500Mbps Full" (with space) - SPEED_READ_TO_WRITE mapping handles this
- Port config POST format: {"port_sts":"Enable","port_spd_duplex":"Auto","flow_ctrl":"On","port_num":1,"port_list":["1"]}

### Branches
- `master` - production, no demo mode
- `demo` - DEMO=true in docker-compose, simulated data, all logins accepted

### Database (SQLite)
Tables: users, switches, vlans, port_descriptions, lag_names, config_snapshots, oui, vlan_profiles, change_log, meta (`last_version`)
- Migrations in `db._migrate` (`SCHEMA_VERSION`, PRAGMA user_version; new switches columns listed in `NEW_COLUMNS`). Before a start that migrates or runs another version, `_backup_before_upgrade` copies the DB to `data/backups/` (0600, 5 kept, never migrates without it); `meta.backup_pending` marks the copy until the start completes, so retries of a failing start reuse it
- `switches.vlan_layout` = `"<fw_ver>:<layout>"` once `vlan_write_layout()` confirmed it (reused while the firmware is the same)

### i18n
- 12 languages, ~400 keys each; every key must exist in all 12 files (fallback to English is only for safety)
- Composable useI18n() with t('key', {params}) function; `{param}` placeholders, every occurrence replaced
- Technical terms (VLAN, LACP, STP, etc.) stay in English in all languages
- Arabic has RTL support: use logical utilities (ps-/pe-/ms-/me-/start/end), never left/right; the Faceplate keeps physical order (dir="ltr")
- Language stored in localStorage; `<html dir lang>` set at startup

### UI conventions
- Semantic colour utilities only (bg-surface, text-muted, border-line, text-ok…), never raw gray-*/indigo-* classes, so dark mode works
- Confirmations through useConfirm() (translated dialog), never window.confirm; feedback through useToast()
- Admin-only controls are hidden or disabled for viewers (auth.isAdmin); the backend enforces roles anyway
- Every user-facing string goes through t(); add new keys to all 12 i18n files

## Version
- One number, set in `backend/version.py` (served by `GET /api/version`, shown at the bottom of the side menu) and in `frontend/package.json` (built into the page as `__APP_VERSION__`; when the two differ the page offers a reload). Bump both, the README badge and a new CHANGELOG heading together: `tests/test_version.py` checks they agree

## Releases and CI
- `.github/workflows/ci.yml`: tests + frontend build + image build on every push to master (amd64 + arm64) and every PR (amd64); a tag `vX.Y.Z` (must equal `backend/version.py`) publishes `ghcr.io/altzone/switchpilot` (amd64, arm64; `X.Y`/`X`/`latest` move only for the newest version, `.github/scripts/moving_tags.py`), then the GitHub release from the CHANGELOG section. Routine in docs/release.md
- Stopping: supervisord stops the backend before nginx (priority; nginx stops gracefully with QUIT and would otherwise wait on the live streams). `main.end_streams_on_exit` (chained in front of uvicorn's SIGTERM handler) ends SSE streams at their next pause (`sse.stop_streams`) and cuts stragglers after 2 s (`AppStatus.should_exit`, polled by sse-starlette 3). It turns off sse-starlette's automatic drain, which would cut every stream mid-response on the signal itself ("ASGI callable returned without completing response"). uvicorn gives running requests 100 s (`--timeout-graceful-shutdown`); `FinishSwitchChanges` keeps non-GET `/api/switches…` requests running when uvicorn cancels them, still sends their own answer, and the lifespan waits `SWITCH_CHANGES_GRACE` for them. Keep supervisord `stopwaitsecs` (backend + nginx) under compose `stop_grace_period` (150 s)
- CI builds the web page natively and passes it to the image build as the `frontend-build` context (replaces that Dockerfile stage): Node crashes under QEMU on the runner (arm64 `npm ci`: Illegal instruction, then the build hangs). Jobs have `timeout-minutes`
- The image and compose carry `com.centurylinklabs.watchtower.enable=false`. The Dockerfile must stay buildable by the legacy builder (no BuildKit-only syntax such as `--platform=$BUILDPLATFORM`): Synology and Debian 12 still use Docker 20.10

## Build & Deploy
```bash
cd frontend && npm run build          # Build Vue app
cd .. && docker compose build --no-cache  # Rebuild Docker image
docker compose up -d                  # Deploy
```

## Common Pitfalls
- Changing port 1 settings may disconnect management (it's the management port)
- Save to flash (save_*.json) can timeout - caught gracefully
- DEMO=true in docker-compose.yml activates demo mode - remove for production
- The OUI CSV is imported on first startup (takes a few seconds)
- FastAPI route order matters - demo mode patches routes inline, not as overrides

## External Services
- Switch API: http://SWITCH_IP:80 (Xikestor native HTTP API)
- IEEE OUI database: downloaded from standards-oui.ieee.org (bundled in oui.csv)
- SNTP: resolves hostnames via Python socket.gethostbyname()

## Deployment
- Production: xike.altzone.net (nginx reverse proxy + Let's Encrypt)
- Docker port: 8880 mapped to container port 80
- GitHub: https://github.com/altzone/xike_manager
- Wiki: https://github.com/altzone/xike_manager/wiki
