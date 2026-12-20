#!/usr/bin/env bash
# Deploys the newest Rankrise release on the Pi (docs/pi-setup.md, "Automatic deploys").
# Lives in ~/rankrise next to compose.yaml and .env. rankrise-deploy.timer runs it
# every 30 minutes; run it now with `sudo systemctl start rankrise-deploy`.
# Does nothing while ~/rankrise/deploy.paused exists.
set -euo pipefail

repo=PurevsurenBy/rankrise
image=ghcr.io/purevsurenby/rankrise
label=org.opencontainers.image.source=https://github.com/$repo

cd "$(dirname "$(readlink -f "$0")")"

exec 9>.deploy.lock
if ! flock --nonblock 9; then
  echo "Another deploy is running."
  exit 0
fi

if [[ -e deploy.paused ]]; then
  echo "Paused: remove deploy.paused to resume automatic deploys."
  exit 0
fi

if ! grep -q '^RANKRISE_TAG=' .env; then
  echo "No RANKRISE_TAG line in .env." >&2
  exit 1
fi
current=$(sed -n 's/^RANKRISE_TAG=//p' .env)

# The newest release tag (vX.Y.Z) and its commit. Each commit on master has an image.
latest=$(git ls-remote --tags --refs "https://github.com/$repo.git" 'v*' |
  awk '{ sub("refs/tags/", "", $2); print $2, $1 }' | sort -V | tail -n 1)
if [[ -z $latest ]]; then
  echo "No releases found." >&2
  exit 1
fi
read -r release commit <<<"$latest"
target=sha-$commit

if [[ $current == "$target" ]]; then
  echo "Up to date: $release ($target)."
  exit 0
fi

echo "Deploying $release ($target), replacing ${current:-nothing}."
# Fails while CI is still publishing the image; the next run tries again.
docker pull --quiet "$image:$target"
curl -fsSL -o compose.yaml.new "https://raw.githubusercontent.com/$repo/$commit/deploy/compose.yaml"

cp -p .env .env.previous
cp -p compose.yaml compose.yaml.previous
sed -i "s/^RANKRISE_TAG=.*/RANKRISE_TAG=$target/" .env
mv compose.yaml.new compose.yaml

# `up` fails if migrate fails. Migrations run in one transaction, so the schema is
# unchanged and the previous version can run again.
if ! docker compose up --detach --quiet-pull --remove-orphans; then
  echo "Deploy of $release failed; restoring ${current:-the previous files}." >&2
  mv .env.previous .env
  mv compose.yaml.previous compose.yaml
  docker compose up --detach --quiet-pull --remove-orphans || echo "Restore failed too." >&2
  exit 1
fi

# Remove Rankrise images no container uses; other apps' images are left alone.
docker image prune --all --force --filter "label=$label" >/dev/null
echo "Deployed $release."
