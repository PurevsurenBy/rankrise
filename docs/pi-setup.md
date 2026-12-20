# Raspberry Pi setup

How to run Rankrise on a Raspberry Pi with Docker Compose. The bot only makes
outgoing connections (long polling), so the Pi needs no open ports or domain.

The Pi can be shared with other apps. Each app gets its own folder and Compose
project (Rankrise lives in `~/rankrise`). Rankrise runs Postgres, the bot and a
background worker, each capped at 512 MB of RAM and one CPU core.

## What you need

- A Raspberry Pi that runs a 64-bit OS: Pi 3, 4, 5 or Zero 2 W. The image is
  arm64 only, so Pi 1, Pi 2 and the original Zero will not work.
- A microSD card of 16 GB or more (A1 or A2 rated), and the official power
  supply (27 W USB-C for a Pi 5). A Pi 5 should have its active cooler or a
  case fan fitted.
- Network access for the Pi (Ethernet or Wi-Fi).
- On your computer: [Raspberry Pi Imager](https://www.raspberrypi.com/software/)
  and an SSH key (`ls ~/.ssh/id_ed25519.pub`; create one with `ssh-keygen -t ed25519`).
- A second Telegram bot from @BotFather for the Pi. Your dev bot stays on your
  computer; two processes polling one token conflict.

## 1. Flash the OS

Starter kits often ship a card with Raspberry Pi OS already on it. Reflash it
anyway: Imager is where you set up SSH keys, and Lite has no desktop using RAM.

1. In Raspberry Pi Imager choose your Pi model, then **Raspberry Pi OS Lite (64-bit)**
   (under "Raspberry Pi OS (other)"), then the SD card.
2. When asked about OS customisation, choose **Edit settings**:
   - Hostname: a name for the Pi rather than the app, e.g. `homepi`, since it
     will run other apps too
   - Username and password of your choice
   - Wi-Fi network, if not using Ethernet, and your country
   - Locale and timezone
   - Services: enable SSH with **public-key authentication only**, and paste
     the contents of `~/.ssh/id_ed25519.pub`
3. Write the card, put it in the Pi and power it on. The first boot takes a
   couple of minutes.

## 2. Connect and update

```bash
ssh <user>@homepi.local
```

WSL cannot resolve `.local` names. Get the IP from Windows instead: run
`ping -4 homepi.local` in PowerShell, or find the Pi in your router's device
list, then `ssh <user>@<ip>`. Reserve that IP for the Pi in the router (a DHCP
reservation) so it never changes, and add a shortcut to `~/.ssh/config`:

```
Host homepi
    HostName <ip>
    User <user>
```

After a reboot the Pi needs about a minute before SSH answers; "No route to
host" until then is normal. Then:

```bash
sudo apt update && sudo apt full-upgrade -y
sudo reboot
```

## 3. Install Docker

```bash
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker "$USER"
exit                      # log out and back in so the group applies
```

Reconnect, then check. "permission denied ... docker.sock" means the group has
not applied yet: log out and in again.

```bash
groups                    # must include docker
docker run --rm hello-world
```

Raspberry Pi OS turns off memory limits for containers by default, so Docker
would warn and ignore `mem_limit`. Turn them on (the file must stay one line):

```bash
sudo sed -i '1 s/$/ cgroup_enable=memory cgroup_memory=1/' /boot/firmware/cmdline.txt
cat /boot/firmware/cmdline.txt
sudo reboot
```

If the Pi does not boot afterwards, put the SD card in your computer, open
`cmdline.txt` on the `bootfs` drive and remove the two options.

Cap container logs for every app on the Pi, so none of them fills the SD card:

```bash
echo '{"log-driver": "json-file", "log-opts": {"max-size": "10m", "max-file": "3"}}' \
  | sudo tee /etc/docker/daemon.json
sudo systemctl restart docker
```

## 4. Run Rankrise

```bash
mkdir -p ~/rankrise && cd ~/rankrise
curl -fsSLO https://raw.githubusercontent.com/PurevsurenBy/rankrise/master/deploy/compose.yaml
curl -fsSL -o .env https://raw.githubusercontent.com/PurevsurenBy/rankrise/master/deploy/.env.example
chmod 600 .env
openssl rand -hex 24      # copy this for POSTGRES_PASSWORD
nano .env                 # fill in RANKRISE_TAG, POSTGRES_PASSWORD, TELEGRAM_BOT_TOKEN
                          # and ADMIN_TELEGRAM_USER_ID
docker compose pull
docker compose up -d      # Postgres, then migrate (runs once and exits), then bot and worker
docker compose logs -f    # look for "migrate.done" and "telegram.polling"; Ctrl+C stops following
```

Send `/start` to the Pi's bot. The first time it registers you ("Player
registered"); after that it says "Welcome back". The reply ends with the build
line, e.g. `build 0.2.0 (abc1234)`.

The database lives in the Docker volume `rankrise_postgres-data`. It survives
restarts, `docker compose down` and new versions; only `docker compose down -v`
deletes it.

Check the limits apply: `docker stats --no-stream` should show `512MiB` in the
LIMIT column. If it shows the whole Pi's memory, the container was created
before memory limits were on; run `docker compose up -d --force-recreate`.

The bot restarts on its own after a crash or a reboot (`restart: unless-stopped`).

## 5. Automatic deploys

Each release (merging the release-please PR) is deployed to the Pi within
30 minutes. A systemd timer runs `~/rankrise/deploy.sh`, which looks up the
newest release on GitHub. If the Pi runs something else, it pulls that image,
downloads the release's `compose.yaml`, sets `RANKRISE_TAG` and runs
`docker compose up -d`, which applies new migrations before the bot starts. If
`up` fails (usually a failed migration, which changes nothing), it restores the
previous version.

Install it once:

```bash
sudo apt install -y git   # the script asks GitHub for releases with git
cd ~/rankrise
base=https://raw.githubusercontent.com/PurevsurenBy/rankrise/master/deploy
curl -fsSLO "$base/deploy.sh" && chmod +x deploy.sh
curl -fsSL "$base/rankrise-deploy.service" | sed "s/^User=.*/User=$USER/" \
  | sudo tee /etc/systemd/system/rankrise-deploy.service
curl -fsSL "$base/rankrise-deploy.timer" | sudo tee /etc/systemd/system/rankrise-deploy.timer
sudo systemctl daemon-reload
sudo systemctl enable --now rankrise-deploy.timer
sudo systemctl start rankrise-deploy   # run it once now
journalctl -u rankrise-deploy -n 20    # "Up to date" or "Deployed vX.Y.Z"
```

Before merging a release that adds a required setting, add the setting to
`~/rankrise/.env`: nobody is there to edit it during the deploy. A release that
changes `deploy.sh` or the unit files says so; download them again as above.

| Task | Command |
|---|---|
| Deploy now instead of waiting | `sudo systemctl start rankrise-deploy` |
| Deploy history | `journalctl -u rankrise-deploy` |
| Next check | `systemctl list-timers rankrise-deploy.timer` |
| Pause automatic deploys | `touch ~/rankrise/deploy.paused` (remove the file to resume) |

### Roll back or run a specific version

Pause automatic deploys first, or the next check replaces your choice with the
newest release. Then:

```bash
cd ~/rankrise
touch deploy.paused
nano .env                 # set RANKRISE_TAG=sha-<full commit>
curl -fsSLO https://raw.githubusercontent.com/PurevsurenBy/rankrise/<full commit>/deploy/compose.yaml
docker compose pull && docker compose up -d
```

A rollback does not undo migrations, so only roll back to a version that works
with the newer schema. Remove `deploy.paused` to go back to the newest release.

## Upgrading from a bot-only install

Versions up to 0.1.0 ran only the bot. To move to a version with the database:

```bash
cd ~/rankrise
curl -fsSLO https://raw.githubusercontent.com/PurevsurenBy/rankrise/master/deploy/compose.yaml
openssl rand -hex 24      # copy this
nano .env                 # add POSTGRES_PASSWORD=<it> and DEFAULT_TIMEZONE=UTC,
                          # and set RANKRISE_TAG to the new version
docker compose pull && docker compose up -d
```

## Everyday commands

| Task | Command (in `~/rankrise`) |
|---|---|
| Follow logs | `docker compose logs -f` |
| Status | `docker compose ps` |
| Restart | `docker compose restart` |
| Stop | `docker compose down` |
| Memory and CPU of every app | `docker stats --no-stream` |
| Database shell | `docker compose exec postgres psql -U rankrise` |
