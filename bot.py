"""
Telegram VPN-subscription bot.

Architecture
────────────
• python-telegram-bot (polling, async)  — handles all Telegram commands.
• Flask (sync, daemon thread)           — serves GET /sub/<secret> so Hiddify
  can pull the subscription over HTTP.

Environment variables (see .env.example):
  BOT_TOKEN, ADMIN_IDS, BASE_URL, SUB_SECRET, WEB_HOST, WEB_PORT, DATABASE_PATH
"""

import asyncio
import io
import logging
import threading

import qrcode
from flask import Flask, Response
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

import database as db
from config import ADMIN_IDS, BASE_URL, BOT_TOKEN, SUB_SECRET, WEB_HOST, WEB_PORT
from subscription import build_subscription

logging.basicConfig(
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ── Flask web server ───────────────────────────────────────────────────────────

flask_app = Flask(__name__)


@flask_app.route(f"/sub/<token>")
def serve_subscription(token: str):
    if token != SUB_SECRET:
        return Response("Not found", status=404)
    encoded = asyncio.run(build_subscription())
    return Response(
        encoded,
        status=200,
        mimetype="text/plain",
        headers={
            "Content-Disposition": "inline; filename=subscription.txt",
            "profile-update-interval": "12",  # hint for Hiddify auto-refresh (hours)
        },
    )


def _run_flask():
    flask_app.run(host=WEB_HOST, port=WEB_PORT, debug=False, use_reloader=False)


# ── Access-control helpers ─────────────────────────────────────────────────────

def _is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


def _has_access(user_id: int) -> bool:
    return _is_admin(user_id) or db.is_user_allowed(user_id)


# ── Decorators ─────────────────────────────────────────────────────────────────

def admin_only(func):
    async def wrapper(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        if not _is_admin(update.effective_user.id):
            await update.message.reply_text("⛔ Эта команда только для администраторов.")
            return
        return await func(update, ctx)

    wrapper.__name__ = func.__name__
    return wrapper


def access_required(func):
    async def wrapper(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        if not _has_access(update.effective_user.id):
            await update.message.reply_text(
                "⛔ У вас нет доступа к боту.\n"
                "Обратитесь к администратору, чтобы он добавил вас командой /add_user."
            )
            return
        return await func(update, ctx)

    wrapper.__name__ = func.__name__
    return wrapper


# ── /start ─────────────────────────────────────────────────────────────────────

async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not _has_access(uid):
        await update.message.reply_text(
            "⛔ У вас нет доступа.\n"
            "Сообщите администратору ваш Telegram ID: "
            f"<code>{uid}</code>",
            parse_mode="HTML",
        )
        return

    if _is_admin(uid):
        await update.message.reply_text(
            "👋 Привет, администратор!\n\n"
            "<b>Управление серверами</b>\n"
            "/add_server &lt;название&gt; &lt;url&gt; — добавить сервер\n"
            "/remove_server &lt;id&gt; — удалить сервер\n"
            "/list_servers — список серверов\n"
            "/generate_subscription — получить ссылку-подписку\n\n"
            "<b>Управление пользователями</b>\n"
            "/add_user &lt;telegram_id&gt; [username] — разрешить доступ\n"
            "/remove_user &lt;telegram_id&gt; — закрыть доступ\n"
            "/list_users — список пользователей\n\n"
            "<b>VPN</b>\n"
            "/get_vpn — получить QR-код и ссылку подписки",
            parse_mode="HTML",
        )
    else:
        await update.message.reply_text(
            "👋 Привет!\n\nИспользуй /get_vpn, чтобы получить ссылку на VPN-подписку."
        )


# ── Admin: server management ───────────────────────────────────────────────────

@admin_only
async def cmd_add_server(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """
    Usage: /add_server <name> <url>
    The name may NOT contain spaces (use underscores). URL is the second token.
    """
    if len(ctx.args) < 2:
        await update.message.reply_text(
            "Использование:\n"
            "<code>/add_server Название https://example.com/sub/xxxx</code>\n"
            "или\n"
            "<code>/add_server MyVless vless://...</code>\n\n"
            "Название не должно содержать пробелов.",
            parse_mode="HTML",
        )
        return

    name = ctx.args[0]
    url = ctx.args[1]

    if db.add_server(name, url, update.effective_user.id):
        await update.message.reply_text(f"✅ Сервер <b>{name}</b> добавлен.", parse_mode="HTML")
    else:
        await update.message.reply_text("⚠️ Сервер с таким URL уже существует.")


@admin_only
async def cmd_remove_server(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not ctx.args:
        await update.message.reply_text(
            "Использование: <code>/remove_server &lt;id&gt;</code>\n"
            "Список ID: /list_servers",
            parse_mode="HTML",
        )
        return

    try:
        server_id = int(ctx.args[0])
    except ValueError:
        await update.message.reply_text("ID должен быть числом.")
        return

    if db.remove_server(server_id):
        await update.message.reply_text(f"✅ Сервер <b>#{server_id}</b> удалён.", parse_mode="HTML")
    else:
        await update.message.reply_text(f"⚠️ Сервер #{server_id} не найден.")


@admin_only
async def cmd_list_servers(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    servers = db.get_all_servers()
    if not servers:
        await update.message.reply_text("Список серверов пуст. Добавьте первый: /add_server")
        return

    lines = ["<b>📋 Серверы в пуле:</b>\n"]
    for row in servers:
        short_url = row["url"][:70] + ("…" if len(row["url"]) > 70 else "")
        lines.append(
            f"<b>[{row['id']}]</b> {row['name']}\n"
            f"<code>{short_url}</code>\n"
            f"Добавлен: {row['added_at']}\n"
        )
    await update.message.reply_text("\n".join(lines), parse_mode="HTML")


@admin_only
async def cmd_generate_subscription(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    sub_url = f"{BASE_URL}/sub/{SUB_SECRET}"
    await update.message.reply_text(
        "✅ Ссылка-подписка (для передачи сотрудникам):\n\n"
        f"<code>{sub_url}</code>\n\n"
        "Сотрудник вставляет её в Hiddify → <i>Добавить профиль по ссылке</i>.",
        parse_mode="HTML",
    )


# ── Admin: user management ─────────────────────────────────────────────────────

@admin_only
async def cmd_add_user(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not ctx.args:
        await update.message.reply_text(
            "Использование: <code>/add_user &lt;telegram_id&gt; [username]</code>",
            parse_mode="HTML",
        )
        return

    try:
        tid = int(ctx.args[0])
    except ValueError:
        await update.message.reply_text("Telegram ID должен быть числом.")
        return

    username = ctx.args[1].lstrip("@") if len(ctx.args) > 1 else ""
    db.add_user(tid, username, update.effective_user.id)
    await update.message.reply_text(
        f"✅ Пользователь <code>{tid}</code>"
        + (f" (@{username})" if username else "")
        + " добавлен.",
        parse_mode="HTML",
    )


@admin_only
async def cmd_remove_user(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not ctx.args:
        await update.message.reply_text(
            "Использование: <code>/remove_user &lt;telegram_id&gt;</code>",
            parse_mode="HTML",
        )
        return

    try:
        tid = int(ctx.args[0])
    except ValueError:
        await update.message.reply_text("Telegram ID должен быть числом.")
        return

    if db.remove_user(tid):
        await update.message.reply_text(f"✅ Пользователь <code>{tid}</code> удалён.", parse_mode="HTML")
    else:
        await update.message.reply_text(f"⚠️ Пользователь {tid} не найден.")


@admin_only
async def cmd_list_users(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    users = db.get_all_users()
    if not users:
        await update.message.reply_text("Список разрешённых пользователей пуст.")
        return

    lines = ["<b>👥 Разрешённые пользователи:</b>\n"]
    for row in users:
        uname = f"@{row['username']}" if row["username"] else "—"
        lines.append(f"<code>{row['telegram_id']}</code>  {uname}  ({row['added_at']})")
    await update.message.reply_text("\n".join(lines), parse_mode="HTML")


# ── User: get VPN ──────────────────────────────────────────────────────────────

@access_required
async def cmd_get_vpn(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    servers = db.get_all_servers()
    if not servers:
        await update.message.reply_text(
            "⚠️ Пул серверов пока пуст. Обратитесь к администратору."
        )
        return

    sub_url = f"{BASE_URL}/sub/{SUB_SECRET}"

    # Generate QR code
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=10, border=4)
    qr.add_data(sub_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)

    caption = (
        "🔐 <b>Ваша VPN-подписка</b>\n\n"
        f"<code>{sub_url}</code>\n\n"
        "📱 <b>Как подключиться (Hiddify):</b>\n"
        "1. Откройте Hiddify\n"
        "2. Нажмите <b>+</b> → <i>Добавить профиль по ссылке</i>\n"
        "3. Вставьте ссылку выше или отсканируйте QR-код\n"
        "4. Нажмите <b>Обновить</b> — появятся все серверы\n"
        "5. Включите <b>автовыбор сервера</b>\n\n"
        f"В подписке серверов: <b>{len(servers)}</b>"
    )

    await update.message.reply_photo(photo=buf, caption=caption, parse_mode="HTML")


# ── Entry point ────────────────────────────────────────────────────────────────

def main():
    if not BOT_TOKEN:
        raise SystemExit("BOT_TOKEN is not set. Copy .env.example → .env and fill in the values.")

    db.init_db()

    # Flask in a background daemon thread
    flask_thread = threading.Thread(target=_run_flask, daemon=True, name="flask-sub")
    flask_thread.start()
    logger.info("Subscription server started on %s:%s", WEB_HOST, WEB_PORT)

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", cmd_start))

    # Admin — servers
    app.add_handler(CommandHandler("add_server", cmd_add_server))
    app.add_handler(CommandHandler("remove_server", cmd_remove_server))
    app.add_handler(CommandHandler("list_servers", cmd_list_servers))
    app.add_handler(CommandHandler("generate_subscription", cmd_generate_subscription))

    # Admin — users
    app.add_handler(CommandHandler("add_user", cmd_add_user))
    app.add_handler(CommandHandler("remove_user", cmd_remove_user))
    app.add_handler(CommandHandler("list_users", cmd_list_users))

    # All allowed users
    app.add_handler(CommandHandler("get_vpn", cmd_get_vpn))

    logger.info("Bot is running (polling)…")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
