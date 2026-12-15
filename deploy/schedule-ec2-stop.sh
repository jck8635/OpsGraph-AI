#!/usr/bin/env bash
set -euo pipefail

deadline=${1:-}
if [[ $EUID != 0 || $# != 1 || ! $deadline =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}\ [0-9]{2}:[0-9]{2}:[0-9]{2}\ UTC$ ]]; then
    echo "Usage: sudo bash deploy/schedule-ec2-stop.sh 'YYYY-MM-DD HH:MM:SS UTC'" >&2
    exit 2
fi

deadline_epoch=$(date --date="$deadline" +%s)
if (( deadline_epoch <= $(date +%s) )); then
    echo 'The stop time must be in the future.' >&2
    exit 2
fi
systemd-analyze calendar "$deadline"

cat > /etc/systemd/system/opsgraph-demo-stop.service <<'EOF'
[Unit]
Description=Power off the OpsGraph demo EC2 instance

[Service]
Type=oneshot
ExecStart=/usr/bin/systemctl --no-block poweroff
EOF

cat > /etc/systemd/system/opsgraph-demo-stop.timer <<EOF
[Unit]
Description=Stop the OpsGraph demo EC2 instance at the scheduled time

[Timer]
OnCalendar=$deadline
AccuracySec=1s

[Install]
WantedBy=timers.target
EOF

systemctl daemon-reload
systemctl enable opsgraph-demo-stop.timer
systemctl restart opsgraph-demo-stop.timer
systemctl list-timers --all opsgraph-demo-stop.timer
