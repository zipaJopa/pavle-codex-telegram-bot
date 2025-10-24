# Codex Telegram Bot - Production Deployment

## What's Inside

- **Codex SDK**: Direct Claude 4.5 Sonnet access (OpenAI's latest)
- **Skyvern MCP**: Self-hosted browser automation (PCT-107:8000)
- **GitHub CLI**: Version control automation
- **Persistent Workspace**: All projects saved across restarts

## Deploy to PCT-110

```bash
# From Windows
scp -r codex-telegram-production/* root@192.168.0.50:/tmp/codex-prod/
ssh root@192.168.0.50 "pct push 110 /tmp/codex-prod /root/codex-telegram-bot && pct exec 110 -- bash -c 'cd /root/codex-telegram-bot && docker compose up -d'"
```

## Telegram Commands

- `/start` - Initialize bot
- `/setcwd <path>` - Change working directory
- `/getcwd` - Show current directory  
- `/searchcwd <pattern>` - Find files
- `/reset` - Clear conversation

## Features

✅ Per-user session isolation
✅ Workspace persistence (`/workspace`)
✅ Skyvern browser automation (self-hosted)
✅ Smart Telegram commands
✅ GitHub workflow automation
✅ Archon knowledge base integration (planned)
✅ Zero external costs (all self-hosted except Codex)
