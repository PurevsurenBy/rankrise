# Raspberry Pi setup

How to run Rankrise on a Raspberry Pi with Docker Compose. The bot only makes
outgoing connections (long polling), so the Pi needs no open ports or domain.

The Pi can be shared with other apps. Each app gets its own folder and Compose
project (Rankrise lives in `~/rankrise`), and the bot is capped at 256 MB of RAM
and one CPU core.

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

If `homepi.local` does not resolve (common from WSL), find the Pi's IP
address in your router's device list and use `ssh <user>@<ip>`. Then:

```bash
sudo apt update && sudo apt full-upgrade -y
sudo reboot
```

## 3. Install Docker

```bash
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker "$USER"
exit                      # log out and back in so the group applies
docker run --rm hello-world
```

Cap container logs for every app on the Pi, so none of them fills the SD card:

```bash
echo '{"log-driver": "json-file", "log-opts": {"max-size": "10m", "max-file": "3"}}' \
  | sudo tee /etc/docker/daemon.json
sudo systemctl restart docker
```

## 4. Run the bot

```bash
mkdir -p ~/rankrise && cd ~/rankrise
curl -fsSLO https://raw.githubusercontent.com/PurevsurenBy/rankrise/master/deploy/compose.yaml
curl -fsSL -o .env https://raw.githubusercontent.com/PurevsurenBy/rankrise/master/deploy/.env.example
chmod 600 .env
nano .env                 # fill in RANKRISE_TAG, TELEGRAM_BOT_TOKEN and ADMIN_TELEGRAM_USER_ID
docker compose pull
docker compose up -d
docker compose logs -f    # look for "telegram.polling"; Ctrl+C stops following, not the bot
```

Send `/start` to the Pi's bot. The reply ends with the build line, e.g.
`build 0.1.0 (1488675)`.

The bot restarts on its own after a crash or a reboot (`restart: unless-stopped`).

## Deploy a new version

Each merge to `master` publishes `ghcr.io/purevsurenby/rankrise:sha-<commit>`.
To run one:

```bash
cd ~/rankrise
nano .env                 # set RANKRISE_TAG=sha-<full commit>
docker compose pull && docker compose up -d
docker image prune -f     # remove old images
```

To roll back, set the previous tag and run the same commands.

## Everyday commands

| Task | Command (in `~/rankrise`) |
|---|---|
| Follow logs | `docker compose logs -f` |
| Status | `docker compose ps` |
| Restart | `docker compose restart` |
| Stop | `docker compose down` |
| Memory and CPU of every app | `docker stats --no-stream` |
