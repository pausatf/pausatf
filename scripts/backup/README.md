# Production backup

The tracked production backup timer schedules 09:20 UTC daily with up to 20 minutes randomized delay.
GitHub-hosted runners cannot reach the origin through the Cloudflare Access boundary.
The timer invokes `pausatf-db-backup.service`, whose tracked production drop-in overrides the
service command to run `pausatf-recovery-backup`. That wrapper first runs the encrypted database and legacy-data
backup, then archives deployment files, selected host configuration, and container images. It uploads the archives and
a recovery manifest to private DigitalOcean Spaces objects under `s3://pausatf/backups/recovery/`.

The database script supplies an invocation-specific receipt containing the exact uploaded database and legacy
objects, sizes, and hashes. The wrapper uses that receipt even when image archiving takes over an hour; it never
selects artifacts by newest modification time. Content-addressed recovery images have no current-version expiration:
new recovery sets can reference an old image. Remove unreferenced images only after checking all retained manifests.
The recovery wrapper disables the standalone database script's count-based remote pruning: database objects and
recovery sets use the 45-day Spaces lifecycle, so newer retained sets keep their referenced database objects.

The database and legacy artifacts are uploaded under `s3://pausatf/backups/prod/`. Their age private key stays
off-host. The recovery wrapper uses the public recipients from `/etc/pausatf-backup-recipients.txt`; keep that file
root-owned and provisioned out of band. The host-configuration archive includes sensitive files such as TLS private
keys and `/root/.s3cfg`, so it must remain age-encrypted and private. Never commit credentials, private keys, or
decrypted archives.

`/root/.s3cfg` must be a regular root-owned file with mode `0600`. It is provisioned out of band. The database backup
script passes it explicitly to `s3cmd`; the recovery wrapper runs as root and uses `s3cmd`'s default root config.

## Untracked media backup

The wrapper also needs `/usr/local/sbin/pausatf-media-backup`, its
`pausatf-media-backup.service` and `.timer` units and
`/var/lib/pausatf-ops/media-backup-success.json`. Neither the script nor the
units are tracked here, so a rebuilt host cannot create a recovery set until
they are restored. The wrapper names any that are missing and stops after the
database backup.

## Tracked service files

The repository contains the database backup script and systemd unit, the recovery wrapper, and the production service
drop-in. The base unit runs only the database/legacy backup; the drop-in selects the recovery wrapper.
A repository merge does not confirm those files are installed. Inspect `systemctl cat pausatf-db-backup.service`
and its journal before claiming the wrapper is active. The database dump client is pinned to `mysql:8.4`;
verify client/server compatibility and an isolated restore before production deployment.

To install or refresh the managed files on the production droplet:

```bash
sudo install -o root -g root -m 0700 scripts/backup/pausatf-db-backup.sh \
  /usr/local/sbin/pausatf-db-backup.sh
sudo install -o root -g root -m 0700 scripts/backup/pausatf-recovery-backup.sh \
  /usr/local/sbin/pausatf-recovery-backup
sudo install -o root -g root -m 0644 scripts/backup/pausatf-db-backup.service \
  /etc/systemd/system/pausatf-db-backup.service
sudo install -o root -g root -m 0644 scripts/backup/pausatf-db-backup.timer \
  /etc/systemd/system/pausatf-db-backup.timer
sudo install -d -o root -g root -m 0755 \
  /etc/systemd/system/pausatf-db-backup.service.d
sudo install -o root -g root -m 0644 \
  scripts/backup/pausatf-db-backup.service.d/recovery.conf \
  /etc/systemd/system/pausatf-db-backup.service.d/recovery.conf
sudo systemctl daemon-reload
sudo systemctl enable pausatf-db-backup.timer
```

Provision `/etc/pausatf-backup-recipients.txt` and `/root/.s3cfg` out of band before starting the service. Confirm the
timer and service after deployment:

```bash
sudo systemctl start pausatf-db-backup.timer
sudo systemctl list-timers pausatf-db-backup.timer
sudo systemctl start pausatf-db-backup.service
sudo systemctl status pausatf-db-backup.service
sudo s3cmd ls s3://pausatf/backups/prod/
sudo s3cmd ls s3://pausatf/backups/recovery/sets/
sudo cat /var/lib/pausatf-ops/backup-success.json
```

Before publishing `backup-success.json`, the recovery wrapper compares the exact Spaces keys and
byte counts for the database and legacy archives, deployment, host configuration, media inventory,
new container images and manifest. It also requires both archive receipts to have positive sizes,
well-formed SHA-256 digests, and matching storage prefixes and backup timestamps. That timestamp
can precede the recovery set timestamp. The wrapper validates each Docker image ID before it
looks for a cached archive. Invalid metadata leaves the previous success marker in place.
A failed listing stops the run even if it returned some matching output. A cached image needs a
positive byte count, since the wrapper has no local copy to compare.

A size check cannot establish content integrity. Verify the recorded SHA-256 hashes after download,
keep the age private key off-host and periodically test decryption and restoration in isolation.
Check the service journal and latest manifest after every backup code change.

## Encrypted recovery drill

Run `bash scripts/mysql-restore-drill.sh` with Docker, Bash, age (including `age-keygen`),
tar, gzip and `sha256sum` available. The same drill runs on pull requests and pushes to main that
change either backup script, either drill script or the drill workflow.

The drill generates a temporary age identity and encrypts a synthetic database dump and legacy
file archive. It checks both ciphertext hashes, restores the binary file and compares its SHA-256
digest, then confirms age rejects a truncated copy of each backup. Both compressed fixtures
exceed 64 KiB. The drill imports the dump into a fresh MySQL container and checks the three
synthetic WordPress tables. It compares the original and restored digests of 96 metadata rows
with multiline values and four-byte UTF-8 characters. A new row must receive ID 150, the next
ID set before the dump, even though the last stored ID was 96. Cleanup removes the containers,
volumes, temporary identity and files.

This exercise leaves production keys, data and Spaces downloads untested. Only an approved
manual run on main can start the billable DigitalOcean drill after Docker passes.
