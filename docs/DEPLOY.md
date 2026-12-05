# Deploying to one cloud VM, and building the app

The API stack runs on a single Linux VM with Docker (Backend Guide §14): nginx (HTTPS), API, worker, Postgres
with PostGIS, Redis, OpenTripPlanner, ml-serving and the language service. Only ports 80 and 443 are open.

**What has been tried.** The production compose file was run on a development PC under another project name,
spare ports and a self-signed certificate: migrations, data loading for the three cities, nginx redirect,
headers and blocked paths, demo login, plans and the stream over HTTPS, rate limits, metrics. **Not tried:** a
real VM, certificate issuance by Let's Encrypt (needs a domain), the language service in this stack, building
the graph on a VM, any EAS build.

## 1. VM size

| | Without voice | With voice (ASR, translation, espeak) | With Parler-TTS |
|---|---|---|---|
| vCPU | 4 | 8 | 8, a GPU helps a lot |
| RAM | **8 GB** | **16 GB** | 16 GB or more |
| Disk (SSD) | 40 GB | 60 GB | 80 GB |

Measured memory on the development PC: OTP with the three-city graph 1.3-1.5 GB while serving (about 1.7 GB peak
while building, with a 3 GB heap), API 130 MB, worker 135 MB, Postgres with all data 105 MB, ml-serving 40-90 MB,
Redis and nginx about 20 MB together; the language service needs about 3 GB without Parler-TTS and 6-7 GB with
it. The compose memory limits add up to about 6.5 GB without voice. The CPU figures are a recommendation, not a
measurement: with the route engine limited to 1.5 CPUs, plans still answered but took about 1.2 s
(`docs/PERFORMANCE.md`). Add 4 GB of swap. A region in India keeps latency and data close to users.

## 2. Prepare the VM

Ubuntu 24.04 LTS (or similar), Docker Engine with the compose plugin (<https://docs.docker.com/engine/install/>).

- DNS: an `A` record, for example `api.yourdomain.in`, pointing at the VM.
- Firewall: inbound 22 (your address only), 80 and 443. Nothing else.

```bash
git clone <your repository> /srv/travel-agent
sudo mkdir -p /srv/travel-data && sudo chown $USER /srv/travel-data
```

## 3. Copy the data that is not in Git

```
/srv/travel-data/
  routing/                 <- routing/all/ from the PC: build-config.json, router-config.json, *.gtfs.zip,
                              *.osm.pbf and, to skip the build, graph.obj
  ml-data/interim/gtfs/    <- ml/TravelAI/01_data/interim/gtfs/
  ml-data/processed/       <- ml/TravelAI/01_data/processed/
  models/03_models/        <- ml/TravelAI/03_models/
  models/06_serving_bundle/ <- ml/TravelAI/06_serving_bundle/
```

From the Windows PC, in the repository (PowerShell):

```powershell
$vm = "user@api.yourdomain.in"
ssh $vm "mkdir -p /srv/travel-data/routing /srv/travel-data/ml-data/interim /srv/travel-data/models"
scp -r routing/all/* "${vm}:/srv/travel-data/routing/"
scp -r ml/TravelAI/01_data/interim/gtfs "${vm}:/srv/travel-data/ml-data/interim/"
scp -r ml/TravelAI/01_data/processed "${vm}:/srv/travel-data/ml-data/"
scp -r ml/TravelAI/03_models ml/TravelAI/06_serving_bundle "${vm}:/srv/travel-data/models/"
```

Then on the VM: `chmod -R a+rX /srv/travel-data` (the containers run as other users).

Read `ml/TravelAI/01_data/LICENCES.md` first: parts of the data (Nashik bus timetables in particular) are not
cleared for public use.

## 4. Settings

```bash
cd /srv/travel-agent/deploy
cp env.prod.example .env.prod
chmod 600 .env.prod
openssl rand -hex 32     # run once per secret
```

Fill in `DOMAIN`, `LETSENCRYPT_EMAIL`, `DATA_DIR`, `POSTGRES_PASSWORD` (letters and digits) and the three
secrets. Login: read "Before going public" in `docs/SECURITY.md`. For a private demo set `DEMO_MODE=true`,
`ALLOW_DEMO_IN_PROD=true` and an 8-digit `DEMO_OTP`.

Without voice (the 8 GB VM): uncomment `ASR_URL=`, `TRANSLATE_URL=`, `TTS_URL=` (all empty) and add
`--scale lang-service=0` to every `up` below.

Every compose command needs the env file; this saves typing:

```bash
alias dc='docker compose --env-file .env.prod -f docker-compose.prod.yml'
```

## 5. Certificate, graph, start

```bash
DRY_RUN=1 ./init-letsencrypt.sh     # checks DNS and port 80
./init-letsencrypt.sh               # the certificate
dc build
dc --profile tools run --rm otp-build      # only if graph.obj was not copied
dc up -d                                    # add --scale lang-service=0 without voice
./load-data.sh                              # reference data; --demo-user for the demo account
```

OTP needs a minute or two to load the graph. Check:

```bash
dc ps
curl -s https://api.yourdomain.in/health      # status ok; lang false without voice
```

The certbot service renews the certificate; nginx reloads every 6 hours.

## 6. Operating it

**Update**: `git pull && dc build && dc up -d`. Migrations run first (the `migrate` service). The API restarts, so
expect a few seconds of 502; the app retries safely (the same `request_id`).

**Roll back**: build with `IMAGE_TAG=<name>` in `.env.prod` for each release and set it back. Check that no new
migration has to be undone.

**Backups** (the database is the only state that matters):

```bash
dc exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' > backup-$(date +%F).dump
# restore into an empty database:
dc exec -T postgres sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists' < backup.dump
```

Backups contain personal data: encrypt them and delete old ones (plan requests are kept 90 days).

**Logs**: `dc logs -f api` (JSON; filter by `request_id`). Rotated at 5 x 20 MB.

**Metrics**: `/metrics` is not public. A Prometheus container on the same network scrapes the API:

```yaml
scrape_configs:
  - job_name: travel-agent
    authorization: { credentials: <SERVICE_TOKEN> }
    static_configs: [{ targets: ["api:8000"] }]
```

Model health: `https://api.yourdomain.in/v1/models/status` (stub rate, error rate, latency per model).

**Trained models**: copy the approved folder into `models/06_serving_bundle`, update the registry, restart
ml-serving and follow `docs/MODEL_SWAP.md`.

**One API process.** The metrics counters and the wait of `/v1/book` for a plan still being saved live in the
process. Scaling out needs those moved to Redis first.

**Push notifications**: put the Firebase service-account file on the VM, mount it into `api` and `worker`, and
set `FCM_SERVICE_ACCOUNT_FILE` to the path inside the container.

## 7. Building the Android app (EAS)

`frontend/eas.json` has three profiles. `preview` and `production` refuse to build unless `API_BASE_URL` is the
deployed `https://` address.

| Profile | Result | Use |
|---|---|---|
| `development` | development client APK | native features (push, MMKV) with the dev server |
| `preview` | installable APK | testers |
| `production` | app bundle | Play Store |

Once, with an Expo account:

```powershell
cd frontend
npx eas-cli@latest login
npx eas-cli@latest init                      # creates the project and its id
npx eas-cli@latest env:create --environment preview --name API_BASE_URL --value https://api.yourdomain.in --visibility plaintext
npx eas-cli@latest env:create --environment production --name API_BASE_URL --value https://api.yourdomain.in --visibility plaintext
```

Also set per environment, when you have them: `GRIEVANCE_CONTACT` (a real, monitored address for the consent text;
until then it shows the placeholder `contact@example.com`), `MAP_STYLE_URL` (a tile provider: the public
OpenStreetMap tiles are for light use only) and `GOOGLE_SERVICES_FILE` (a file variable with `google-services.json`, for push). Never put
a secret in these: they ship inside the app.

```powershell
npx eas-cli@latest build --profile preview --platform android
npx eas-cli@latest build --profile production --platform android
npx eas-cli@latest build --profile development --platform android ; npm run start:dev-client
```

`npm start` still opens the app in Expo Go (`--go`).
