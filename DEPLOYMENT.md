# Deployment Guide — Neural Nexus AI Institute

> **Important:** Static hosting such as GitHub Pages cannot permanently store student enquiries, download records, or uploaded PDFs. Deploy both the FastAPI backend and persistent disk storage (or a managed PostgreSQL database + object storage).

## Recommended Production Stack
- **Compute**: Render, Railway, Fly.io, DigitalOcean App Platform, or an Ubuntu VPS (with Nginx + HTTPS/Certbot).
- **Persistent Storage**: Mount a persistent volume at `/app/data` (SQLite DB) and `/app/storage` (uploaded PDFs, cover images, backups).
- **HTTPS**: Terminate TLS at your reverse proxy or hosting platform and set `SESSION_COOKIE_SECURE=true` in `.env`.

## Environment Variables
| Variable | Purpose | Production Recommendation |
|---|---|---|
| `SECRET_KEY` | Cryptographic secret | Random 64-hex string |
| `ADMIN_INITIAL_USERNAME` | One-time bootstrap username | Set before first boot |
| `ADMIN_INITIAL_PASSWORD` | One-time bootstrap password | Change immediately on first login |
| `SESSION_COOKIE_SECURE` | HTTPS-only session cookie | `true` |
| `SESSION_TIMEOUT_MINUTES` | Inactivity auto-logout | `30` |
| `DATABASE_PATH` | SQLite file path | `/var/data/neural_nexus/neural_nexus.db` |
| `MANUALS_STORAGE_DIR` | Uploaded PDF directory | `/var/data/neural_nexus/manuals` |
| `COVERS_STORAGE_DIR` | Cover image directory | `/var/data/neural_nexus/covers` |
| `HOST` / `PORT` | Server bind address | `0.0.0.0` / `8000` |

## Example VPS Deployment (systemd + Nginx)
1. Install Python 3.11+, Nginx, and Certbot.
2. Clone/copy this project to `/opt/neural_nexus_ai` and install `requirements.txt` inside `.venv`.
3. Create `/opt/neural_nexus_ai/.env` with `SESSION_COOKIE_SECURE=true` and persistent paths.
4. Run Uvicorn with systemd:
   ```ini
   [Unit]
   Description=Neural Nexus AI Institute
   After=network.target

   [Service]
   WorkingDirectory=/opt/neural_nexus_ai
   ExecStart=/opt/neural_nexus_ai/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
   Restart=always

   [Install]
   WantedBy=multi-user.target
   ```
5. Reverse-proxy Nginx to `http://127.0.0.1:8000` with `client_max_body_size 30M;` and enable SSL with `certbot --nginx`.

## Backup & Recovery
- Use the **Download DB Backup** button inside the Admin Dashboard sidebar regularly.
- Back up the `storage/manuals` and `storage/covers` folders alongside the `.db` file.
- To restore: stop the server, replace `data/neural_nexus.db` with your backup copy, and restart.
