# Deployment Instructions: Daily Auto-Sync Feature

## Summary of Changes

This deployment adds:
- Automatic sync every 30 minutes via systemd timer (`server/garmin-sync.timer`)
- Last sync timestamps displayed in Dashboard and Stream pages
- Jan 1, 2026 cutoff - only activities from 2026 onwards are fetched
- Data cleanup to remove pre-2026 activities
- Manual sync still available via Stream page

## Files Modified

- `lib/database.py` - Added migration for last_synced_at column
- `lib/cache.py` - Changed sync logic to 2026-01-01 cutoff
- `lib/garmin.py` - Updated get_activities signature
- `pages/dashboard.py` - Display last sync times
- `pages/stream.py` - Display last sync times in status line

## Files Created

- `scripts/cleanup_pre2026.py` - One-time cleanup script
- `scripts/daily_sync.py` - Daily sync daemon
- `server/garmin-sync.service` - Systemd service unit
- `server/garmin-sync.timer` - Systemd timer unit

---

## Deployment Steps

### Step 1: Deploy Code

The database migration will run automatically when the app starts:

```bash
./deploy.sh
```

### Step 2: Run Cleanup Script

Remove all pre-2026 activities from the database:

```bash
ssh web-nebluda "cd /opt/garmin-explorer && /usr/local/bin/uv run python scripts/cleanup_pre2026.py"
```

### Step 3: Install Systemd Timer

Install and enable the sync timer. `./deploy.sh` copies the timer file to the server but does not install it, so repeat this step (with `restart` instead of `start`) whenever `server/garmin-sync.timer` changes:

```bash
# Copy service files
ssh web-nebluda "sudo cp /opt/garmin-explorer/server/garmin-sync.service /etc/systemd/system/"
ssh web-nebluda "sudo cp /opt/garmin-explorer/server/garmin-sync.timer /etc/systemd/system/"

# Reload systemd and enable timer
ssh web-nebluda "sudo systemctl daemon-reload"
ssh web-nebluda "sudo systemctl enable garmin-sync.timer"
ssh web-nebluda "sudo systemctl start garmin-sync.timer"
```

### Step 4: Verify Timer is Active

```bash
ssh web-nebluda "systemctl list-timers garmin-sync.timer"
```

Expected output should show:
- Timer is active and waiting
- Next trigger time at the next full or half hour

---

## Testing & Verification

### Test Manual Trigger

Test the sync service manually:

```bash
ssh web-nebluda "sudo systemctl start garmin-sync.service"
ssh web-nebluda "journalctl -u garmin-sync --since '1 minute ago'"
```

### Check Database Migration

Verify the last_synced_at column was added:

```bash
ssh web-nebluda "cd /opt/garmin-explorer && sqlite3 data/garmin.db 'PRAGMA table_info(users)' | grep last_synced_at"
```

### Verify Cleanup

Confirm no pre-2026 activities remain:

```bash
ssh web-nebluda "cd /opt/garmin-explorer && sqlite3 data/garmin.db 'SELECT COUNT(*) FROM cached_activities WHERE start_time < \"2026-01-01\"'"
```

Should return: 0

### Check UI Changes

1. Visit https://www.nebluda.com/fake-sporter/
2. Dashboard should show "Last Sync" section in left sidebar with timestamps
3. Stream page should show sync times in the status line (e.g., "Anto (2h ago)")

The bare nebluda.com hostname redirects to www.nebluda.com and preserves the path and query string.

Caddy serves the independent GPX viewer at /routes/ from /srv/nebluda/gpx-viewer. Its static files are separate from the Garmin code and database. The page runs the GPX parser in WebAssembly and opens the swisstopo map around a loaded GPX. Map tiles are requested for the displayed area. Live location uses browser permission and stays on the device.

Cloudflare uses Full (strict) and Caddy renews its public origin certificates. Keep the published Cloudflare IPv4 and IPv6 ranges allowed to reach origin ports 80 and 443. Host port 80 serves redirects and certificate validation. The Garmin services run as the garmin user with a private file-creation mask. Keep manually restored data directories at 0700 and data files at 0600. Connect to the personal Tailscale network before running the SSH and deployment commands. The web-nebluda SSH alias uses the server’s Tailscale address with its existing pinned host key. UFW permits key-based SSH on tailscale0 only. The public dashboard and activity stream are read-only. The systemd timer still syncs Garmin accounts. Account management is available from a private Streamlit instance with GARMIN_PUBLIC_READ_ONLY unset.

---

## Monitoring

### View Sync Logs

```bash
# Follow live logs
ssh web-nebluda "journalctl -u garmin-sync -f"

# View recent logs
ssh web-nebluda "journalctl -u garmin-sync --since today"
```

### Check Next Scheduled Run

```bash
ssh web-nebluda "systemctl status garmin-sync.timer"
```

### Verify Automatic Runs

```bash
ssh web-nebluda "journalctl -u garmin-sync --since '1 hour ago'"
```

---

## Rollback

If needed, disable the timer and revert code:

```bash
# Stop and disable timer
ssh web-nebluda "sudo systemctl stop garmin-sync.timer"
ssh web-nebluda "sudo systemctl disable garmin-sync.timer"

# Revert code changes
git revert HEAD
./deploy.sh
```

Note: The database migration is backward compatible (just adds a nullable column), so no database rollback is needed.

---

## Troubleshooting

### Timer not triggering

Check timer status:
```bash
ssh web-nebluda "systemctl status garmin-sync.timer"
```

### Service fails

Check logs:
```bash
ssh web-nebluda "journalctl -u garmin-sync -n 50"
```

### No sync timestamps in UI

1. Verify database migration ran: `PRAGMA table_info(users)`
2. Trigger manual sync via Stream page
3. Check that last_synced_at is populated: `SELECT name, last_synced_at FROM users`
