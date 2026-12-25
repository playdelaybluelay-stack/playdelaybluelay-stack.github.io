#!/bin/sh
# 맥미니에 이력서 승인 봇을 설치한다. 여러 번 실행해도 된다. 봇을 켜지는 않는다.
# 쓰는 법: sh install_resume_bot.sh <디스코드 사용자 ID> <채널 ID> <원본 파일> [브랜치]
# 먼저 ~/.ssh/blog_resume_deploy 공개키를 저장소의 쓰기 가능한 배포 키로 등록한다.
set -eu

USER_ID=$1 CHANNEL_ID=$2 SOURCE=$3 BRANCH=${4:-main}
REPO=playdelaybluelay-stack/playdelaybluelay-stack.github.io
DATA="$HOME/.local/share/blog-resume"
CONFIG="$HOME/.config/blog-resume"
KEY="$HOME/.ssh/blog_resume_deploy"
LABEL=com.blog.resume-bot
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
export PATH="/opt/homebrew/bin:/usr/bin:/bin"

case "$USER_ID$CHANNEL_ID" in *[!0-9]*) echo "ID는 숫자여야 한다"; exit 1 ;; esac
[ -f "$SOURCE" ] || { echo "원본 파일이 없다"; exit 1; }
umask 077
mkdir -p "$DATA" "$CONFIG" "$HOME/Library/LaunchAgents"

# GitHub 서버 키는 HTTPS로 받아 이 봇만 쓰는 파일에 둔다
curl -fsS https://api.github.com/meta |
  python3 -c 'import json,sys; [print("github.com", k) for k in json.load(sys.stdin)["ssh_keys"]]' > "$DATA/known_hosts"
SSH="ssh -i $KEY -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile=$DATA/known_hosts"

[ -d "$DATA/site/.git" ] || GIT_SSH_COMMAND=$SSH git clone -q "git@github.com:$REPO.git" "$DATA/site"
cd "$DATA/site"
git config core.sshCommand "$SSH"
git config user.name playdelaybluelay-stack
git config user.email 227557280+playdelaybluelay-stack@users.noreply.github.com
git fetch -q origin
git checkout -q -f --detach "origin/$BRANCH"

[ -x "$DATA/venv/bin/python" ] || python3 -m venv "$DATA/venv"
"$DATA/venv/bin/pip" install -q --disable-pip-version-check -r scripts/requirements-bot.txt

cat > "$CONFIG/config.json" <<JSON
{
  "user_id": $USER_ID,
  "channel_id": $CHANNEL_ID,
  "source": "$SOURCE",
  "site": "~/.local/share/blog-resume/site",
  "state": "~/.local/share/blog-resume/state.json"
}
JSON

cat > "$PLIST" <<XML
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$DATA/venv/bin/python</string>
    <string>$DATA/site/scripts/resume_bot.py</string>
  </array>
  <key>EnvironmentVariables</key>
  <dict><key>PATH</key><string>$PATH</string></dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>60</integer>
  <key>StandardOutPath</key><string>$HOME/Library/Logs/blog-resume-bot.log</string>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/blog-resume-bot.log</string>
</dict>
</plist>
XML
plutil -lint -s "$PLIST"
"$DATA/venv/bin/python" scripts/resume_bot.py --check
