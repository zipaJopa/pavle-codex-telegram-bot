FROM node:20-slim

WORKDIR /app

# Install dependencies
COPY package.json pnpm-lock.yaml* ./
RUN corepack enable && pnpm install --frozen-lockfile

# Copy application code
COPY . .

# Build TypeScript
RUN pnpm build

# Create workspace directory
RUN mkdir -p /workspace /app/telegram_sessions

# Default working directory for user projects
WORKDIR /workspace

# Copy global agent rules
COPY codex_config/agents.md /workspace/AGENTS.md

# Run the bot
CMD ["node", "/app/dist/index.js"]
