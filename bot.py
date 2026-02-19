import logging
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
import config
import database

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO
)
logger = logging.getLogger(__name__)

database.init_db()

MIN_VOICE_DURATION = 5

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    welcome_text = (
        "приветствую тебя, ты чудо!\n\n"
        "здесь можно послушать голосовые сообщения от совершенно незнакомых людей(или овощей xD p.s. its joke)\n\n"
        "здесь всё анонимно: никто не узнает ваши данные, ни ваше имя, ни ваш аккаунт!\n"
        "(так что можно не стесняться высказываться и говорить что угодно)\n\n"
        "если вы нашли интересное голосовое сообщение, то смело можете на него ответить своим голосовым сообщением, и тот кому вы ответили увидит ваш ответ и сможет ответить вам!\n\n"
        f"важно: голосовые сообщения должны быть длиной не менее {MIN_VOICE_DURATION} секунд\n\n"
        "голосовые сообщения записанные другими пользователями можно послушать командой /play"
    )
    await update.message.reply_text(welcome_text)

async def play(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    voice = database.get_random_unheard_voice(user_id)
    
    if voice:
        voice_id, file_id = voice
        # отправляем голосовое
        sent_message = await update.message.reply_voice(voice=file_id)
        # запоминаем, что отправили это сообщение
        database.add_sent_message(sent_message.message_id, voice_id, user_id)
        # отмечаем, что пользователь его прослушал
        database.mark_as_listened(user_id, voice_id)
    else:
        total_voices = database.get_total_voices()
        if total_voices == 0:
            await update.message.reply_text(
                "нет доступных голосовых сообщений, но ты можешь исправить это и записать первое голосовое сообщение"
            )
        else:
            await update.message.reply_text(
                "когда появятся новые голосовые сообщения, сможешь послушать их командой /play"
            )

async def handle_voice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    voice = update.message.voice
    file_id = voice.file_id
    duration = voice.duration  # длительность в секундах
    
    # проверка на пересланные сообщения
    if update.message.forward_date or update.message.forward_from or update.message.forward_from_chat:
        await update.message.reply_text(
            "нельзя пересылать голосовые сообщения, записывай свой голос, не бойся"
        )
        return

    # проверка на повторные голосовые
    if database.is_voice_duplicate(file_id, user_id):
        await update.message.reply_text(
            "повторные голосовые сообщения не принимаются, запиши новое голосовое, шалунишка"
        )
        return
        
    # проверка на минимальную длительность
    if duration < MIN_VOICE_DURATION:
        await update.message.reply_text(
            f"голосовое сообщение должно быть не менее {MIN_VOICE_DURATION} секунд.\n"
            f"твоё сообщение длится всего {duration} сек. попробуй ещё раз у тебя обязательно получится, я в тебя верю!"
        )
        return

    # проверяем, не ответил ли пользователь на какое-то сообщение бота
    if update.message.reply_to_message:
        replied_msg_id = update.message.reply_to_message.message_id
        # узнаём, на какое голосовое он ответил
        sent_info = database.get_voice_by_sent_message(replied_msg_id)
        if sent_info:
            original_voice_id, target_user_id = sent_info
            # отправляем ответ автору голосового
            author_id = database.get_voice_author(original_voice_id)
            if author_id:
                try:
                    await context.bot.send_voice(
                        chat_id=author_id,
                        voice=file_id,
                        caption="👤 вам поступил ответ"
                    )
                    await update.message.reply_text("✅ ваш ответ отправлен")
                except Exception as e:
                    logger.error(f"не удалось доставить ответ: {e}")
                    await update.message.reply_text(
                        "не удалось доставить ответ, так как пользователь заблокировал бота или удалил аккаунт."
                    )
            return  # завершаем, чтобы не отправлять новое голосовое в ответ

    voice_id = database.add_voice(file_id, user_id, duration)
    
    # отправляем подтверждение о сохранении
    await update.message.reply_text(
        "поздравляю 👏\n"
        "теперь другие пользователи смогут прослушать твоё гс"
    )

    # после сохранения своего голосового, пытаемся отправить одно случайное непрослушанное голосовое из базы
    voice_to_send = database.get_random_unheard_voice(user_id)
    if voice_to_send:
        new_voice_id, new_file_id = voice_to_send
        sent_message = await update.message.reply_voice(
            voice=new_file_id
        )
        database.add_sent_message(sent_message.message_id, new_voice_id, user_id)
        database.mark_as_listened(user_id, new_voice_id)
    else:
        # если в базе нет других голосовых (кроме только что своего записанного)
        await update.message.reply_text(
            "когда появятся новые голосовые сообщения, сможешь послушать их командой /play"
        )

async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    logger.error(msg="Exception while handling an update:", exc_info=context.error)
    # отправляем сообщение пользователю в случае ошибки
    if update and update.effective_message:
        await update.effective_message.reply_text(
            "ошибка, я сломался, но скоро починюсь, не переживай"
        )
        
async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "я не знаю к счастью или к сожалению, но я принимаю только голосовые сообщения.."
    )
    
def main():
    try:
        # создаем приложение
        application = Application.builder().token(config.TOKEN).build()

        # Регистрируем обработчики
        application.add_handler(CommandHandler("start", start))
        application.add_handler(CommandHandler("play", play))
        application.add_handler(MessageHandler(filters.VOICE & ~filters.COMMAND, handle_voice))
        application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

        # обработчик ошибок
        application.add_error_handler(error_handler)

        # запускаем бота
        print("бот запущен...")
        application.run_polling(allowed_updates=Update.ALL_TYPES)
        
    except Exception as e:
        logger.error(f"ошибка при запуске бота: {e}")
        print(f"произошла ошибка: {e}")

if __name__ == '__main__':
    main()