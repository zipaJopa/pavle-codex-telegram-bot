"""
Multi-Model Telegram Coding Agent
Supports: OpenAI, Claude, GLM-4.6, DeepSeek - switch with /model command
"""

import os
import json
import asyncio
from pathlib import Path
from dataclasses import dataclass, asdict
from typing import Optional, Literal

from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
import httpx

# ========================================
# Configuration
# ========================================

TELEGRAM_TOKEN = os.getenv('TELEGRAM_TOKEN', '8408316661:AAFUByKeL_QLQaV3_zUEB63BMY11tYPtsXE')

# Model API Keys
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY', '')  # Your Tier 3 API key
ANTHROPIC_API_KEY = os.getenv('ANTHROPIC_API_KEY', '')
GLM_API_KEY = os.getenv('GLM_API_KEY', 'sk-EzGhIwMZDZTVMVMUF95e3bB2A5F74e0d93C48c05A4D8F1Ab')
DEEPSEEK_API_KEY = os.getenv('DEEPSEEK_API_KEY', '')

# Session storage
SESSIONS_DIR = Path('./telegram_sessions')
SESSIONS_DIR.mkdir(exist_ok=True)

# Workspace for projects
WORKSPACE_DIR = Path('./workspace')
WORKSPACE_DIR.mkdir(exist_ok=True)

# ========================================
# Model Configurations
# ========================================

MODELS = {
    'gpt4o': {
        'name': 'GPT-4o (Your Tier 3 API)',
        'endpoint': 'https://api.openai.com/v1/chat/completions',
        'model': 'gpt-4o',
        'api_key': OPENAI_API_KEY,
        'cost': '$2.50/$10 per 1M tokens',
        'best_for': 'General coding, fastest'
    },
    'claude': {
        'name': 'Claude Sonnet 4',
        'endpoint': 'https://api.anthropic.com/v1/messages',
        'model': 'claude-sonnet-4-20250514',
        'api_key': ANTHROPIC_API_KEY,
        'cost': '$3/$15 per 1M tokens',
        'best_for': 'Complex reasoning, best quality'
    },
    'glm': {
        'name': 'GLM-4.6 (Free, Unlimited)',
        'endpoint': 'https://api.z.ai/api/anthropic/v1/messages',
        'model': 'claude-sonnet-4-20250514',  # GLM-4.6 as Claude drop-in
        'api_key': GLM_API_KEY,
        'cost': 'FREE (unlimited)',
        'best_for': 'Cost-free experimentation'
    },
    'deepseek': {
        'name': 'DeepSeek Coder V3',
        'endpoint': 'https://api.deepseek.com/v1/chat/completions',
        'model': 'deepseek-coder',
        'api_key': DEEPSEEK_API_KEY,
        'cost': '$0.14/$0.28 per 1M tokens',
        'best_for': 'Coding tasks, ultra cheap'
    }
}

# ========================================
# User Session Management
# ========================================

@dataclass
class UserSession:
    user_id: int
    username: Optional[str]
    current_model: str = 'glm'  # Default to free model
    cwd: str = ''
    conversation_history: list = None

    def __post_init__(self):
        if self.conversation_history is None:
            self.conversation_history = []
        if not self.cwd:
            self.cwd = str(WORKSPACE_DIR / f"user_{self.user_id}")
            Path(self.cwd).mkdir(parents=True, exist_ok=True)

def load_session(user_id: int, username: str = None) -> UserSession:
    session_path = SESSIONS_DIR / f"user_{user_id}.json"

    if session_path.exists():
        with open(session_path, 'r') as f:
            data = json.load(f)
            return UserSession(**data)

    return UserSession(user_id=user_id, username=username)

def save_session(session: UserSession):
    session_path = SESSIONS_DIR / f"user_{session.user_id}.json"
    with open(session_path, 'w') as f:
        json.dump(asdict(session), f, indent=2)

# ========================================
# LLM API Calls
# ========================================

async def call_openai_compatible(endpoint: str, model: str, api_key: str, messages: list, system_prompt: str) -> str:
    """Call OpenAI-compatible APIs (OpenAI, DeepSeek, GLM via z.ai)"""
    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(
            endpoint,
            headers={
                'Authorization': f'Bearer {api_key}',
                'Content-Type': 'application/json'
            },
            json={
                'model': model,
                'messages': [{'role': 'system', 'content': system_prompt}] + messages,
                'temperature': 0.7,
                'max_tokens': 4000
            }
        )
        response.raise_for_status()
        return response.json()['choices'][0]['message']['content']

async def call_anthropic(endpoint: str, model: str, api_key: str, messages: list, system_prompt: str) -> str:
    """Call Anthropic Claude API"""
    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(
            endpoint,
            headers={
                'x-api-key': api_key,
                'anthropic-version': '2023-06-01',
                'Content-Type': 'application/json'
            },
            json={
                'model': model,
                'system': system_prompt,
                'messages': messages,
                'max_tokens': 4000
            }
        )
        response.raise_for_status()
        return response.json()['content'][0]['text']

async def call_model(model_key: str, messages: list, system_prompt: str) -> str:
    """Route to appropriate API based on model"""
    config = MODELS[model_key]

    if model_key == 'claude':
        return await call_anthropic(config['endpoint'], config['model'], config['api_key'], messages, system_prompt)
    else:
        return await call_openai_compatible(config['endpoint'], config['model'], config['api_key'], messages, system_prompt)

# ========================================
# System Prompt
# ========================================

SYSTEM_PROMPT = """You are a remote coding agent accessed via Telegram.

Working with: Pavle (Senior AdOps @ YourBow.com)
Tech stack: Python, TypeScript, FastAPI, React, Next.js, GAM 360
Infrastructure: Proxmox with Archon MCP, Skyvern browser automation

Your capabilities:
- Write, read, modify code in user's workspace
- Execute shell commands (describe what you'll run)
- Explain technical concepts clearly
- Debug and optimize code

Communication style:
- Concise, Telegram-friendly formatting
- Use markdown code blocks
- Provide working code, not just explanations
- Ask clarifying questions when needed

When user requests code:
1. Understand requirements
2. Write complete, working code
3. Explain what it does
4. Suggest testing approach

Current working directory: {cwd}
"""

# ========================================
# Telegram Bot
# ========================================

class MultiModelBot:
    def __init__(self):
        self.app = Application.builder().token(TELEGRAM_TOKEN).build()
        self.setup_handlers()

    def setup_handlers(self):
        self.app.add_handler(CommandHandler('start', self.cmd_start))
        self.app.add_handler(CommandHandler('model', self.cmd_model))
        self.app.add_handler(CommandHandler('models', self.cmd_list_models))
        self.app.add_handler(CommandHandler('reset', self.cmd_reset))
        self.app.add_handler(CommandHandler('cwd', self.cmd_cwd))
        self.app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_message))

    async def cmd_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.effective_user.id
        username = update.effective_user.username
        session = load_session(user_id, username)
        save_session(session)

        current_model = MODELS[session.current_model]

        await update.message.reply_text(
            f"🤖 **Multi-Model Coding Agent**\n\n"
            f"Current model: **{current_model['name']}**\n"
            f"Cost: {current_model['cost']}\n"
            f"Workspace: `{session.cwd}`\n\n"
            f"**Commands:**\n"
            f"/models - List all available models\n"
            f"/model <name> - Switch model (gpt4o, claude, glm, deepseek)\n"
            f"/cwd - Show/change working directory\n"
            f"/reset - Clear conversation history\n\n"
            f"Just message me with coding tasks!",
            parse_mode='Markdown'
        )

    async def cmd_list_models(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.effective_user.id
        session = load_session(user_id)

        models_text = "**Available Models:**\n\n"
        for key, config in MODELS.items():
            marker = "✅" if session.current_model == key else "○"
            models_text += f"{marker} **{key}** - {config['name']}\n"
            models_text += f"   Cost: {config['cost']}\n"
            models_text += f"   Best for: {config['best_for']}\n\n"

        models_text += f"Switch with: `/model <name>`"

        await update.message.reply_text(models_text, parse_mode='Markdown')

    async def cmd_model(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.effective_user.id
        session = load_session(user_id)

        if not context.args:
            await self.cmd_list_models(update, context)
            return

        model_key = context.args[0].lower()

        if model_key not in MODELS:
            await update.message.reply_text(
                f"❌ Unknown model: {model_key}\n\nAvailable: {', '.join(MODELS.keys())}"
            )
            return

        session.current_model = model_key
        session.conversation_history = []  # Reset conversation on model change
        save_session(session)

        config = MODELS[model_key]
        await update.message.reply_text(
            f"✅ Switched to **{config['name']}**\n\n"
            f"Cost: {config['cost']}\n"
            f"Best for: {config['best_for']}\n\n"
            f"Conversation history cleared.",
            parse_mode='Markdown'
        )

    async def cmd_reset(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.effective_user.id
        session = load_session(user_id)
        session.conversation_history = []
        save_session(session)
        await update.message.reply_text("✅ Conversation history cleared")

    async def cmd_cwd(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.effective_user.id
        session = load_session(user_id)

        if context.args:
            new_cwd = ' '.join(context.args)
            if not Path(new_cwd).is_absolute():
                new_cwd = str(Path(session.cwd) / new_cwd)
            Path(new_cwd).mkdir(parents=True, exist_ok=True)
            session.cwd = new_cwd
            session.conversation_history = []
            save_session(session)
            await update.message.reply_text(f"✅ Working directory: `{session.cwd}`", parse_mode='Markdown')
        else:
            try:
                files = list(Path(session.cwd).iterdir())[:10]
                file_list = "\n".join([f"{'📁' if f.is_dir() else '📄'} {f.name}" for f in files])
                await update.message.reply_text(
                    f"📂 **Current Directory:**\n`{session.cwd}`\n\n{file_list}",
                    parse_mode='Markdown'
                )
            except:
                await update.message.reply_text(f"📂 `{session.cwd}`", parse_mode='Markdown')

    async def handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.effective_user.id
        username = update.effective_user.username
        message_text = update.message.text

        session = load_session(user_id, username)

        await update.message.chat.send_action('typing')

        try:
            # Build messages
            session.conversation_history.append({'role': 'user', 'content': message_text})

            # Keep last 10 messages
            if len(session.conversation_history) > 20:
                session.conversation_history = session.conversation_history[-20:]

            # Call LLM
            system_prompt = SYSTEM_PROMPT.format(cwd=session.cwd)
            response = await call_model(
                session.current_model,
                session.conversation_history,
                system_prompt
            )

            # Save response
            session.conversation_history.append({'role': 'assistant', 'content': response})
            save_session(session)

            # Send to user (split if too long)
            if len(response) > 4000:
                for i in range(0, len(response), 4000):
                    await update.message.reply_text(response[i:i+4000])
            else:
                await update.message.reply_text(response)

        except Exception as e:
            await update.message.reply_text(f"❌ Error: {str(e)}")

    def run(self):
        print('🤖 Starting Multi-Model Coding Agent...')
        print(f'Available models: {", ".join(MODELS.keys())}')
        self.app.run_polling()

if __name__ == '__main__':
    bot = MultiModelBot()
    bot.run()
