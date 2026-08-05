#!/bin/bash
# Send notification to expert via Telegram Bot API
# Usage: ./notify_expert.sh "Notification text"
# The bot token is read from .env

ENV_FILE="/c/Users/user/AppData/Local/hermes/profiles/nika-sales/.env"
TOKEN=$(grep -oP 'TELEGRAM_BOT_TOKEN=\K.*' "$ENV_FILE" 2>/dev/null || 
        python3 -c "
import re
with open('$ENV_FILE', 'r') as f:
    for line in f:
        m = re.match(r'TELEGRAM_BOT_TOKEN=(.+)', line)
        if m: print(m.group(1).strip())
       ")

if [ -z "$TOKEN" ]; then
    echo "ERROR: Could not read bot token"
    exit 1
fi

TEXT="$1"
CHAT_ID="803705194"

python3 -c "
import urllib.request, urllib.parse, json, sys
token = '$TOKEN'
text = '''$TEXT'''
data = urllib.parse.urlencode({'chat_id': '$CHAT_ID', 'text': text}).encode()
req = urllib.request.Request(f'https://api.telegram.org/bot{token}/sendMessage', data=data)
try:
    resp = urllib.request.urlopen(req)
    result = json.loads(resp.read().decode())
    if result.get('ok'):
        print('OK')
    else:
        print('FAIL:', result)
except Exception as e:
    print('ERROR:', e)
    sys.exit(1)
"
