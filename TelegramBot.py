# EduKCBot
# N_ku_bot - название бота

import modelses, services, database
import telebot
from telebot import types
import logging
from fastapi import HTTPException
from modelses.user import User
from modelses.event import Event
from modelses.models import PredictionResult
from services.balance import BalanceService
from database.databases import get_session, init_db
from sqlmodel import Session
import random
from sqlmodel import SQLModel, Session, create_engine
from database.config import get_settings
from sqlalchemy.exc import OperationalError
from contextlib import contextmanager
import json
from datetime import datetime


# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Инициализация бота
bot = telebot.TeleBot('8195124348:AAGfNoGnVMbykwfYycRZMfKP0U8h1LlSNuw')

# Цвета для предсказаний
COLORS = ["красный", "синий", "желтый", "зеленый", "фиолетовый", "розовый"]

user_balances = {}
user_data = {}

engine = create_engine(url=get_settings().DATABASE_URL_pymysql,
                       echo=True,
                       pool_size=5,
                       max_overflow=10)

# Обработка запуска бота
@bot.message_handler(commands=['start'])
def handle_start(message):
    chat_id = message.chat.id
    user_data[chat_id] = {}  # создаем запись для пользователя
    welcome_text = (
        f"<b>{message.from_user.first_name}</b>, добро пожаловать!\n"
        "Пожалуйста, зарегистрируйтесь, чтобы продолжить."
    )
    bot.send_message(chat_id, welcome_text, parse_mode='HTML')
    start_registration(message)


def start_registration(message):
    chat_id = message.chat.id
    msg = bot.send_message(chat_id, "Для начала работы необходимо зарегистрироваться.\nВведите ваш логин:")
    bot.register_next_step_handler(msg, process_username)


def process_username(message):
    chat_id = message.chat.id
    username = message.text.strip()
    user_data[chat_id]['username'] = username

    msg = bot.send_message(chat_id, "Введите ваш email:")
    bot.register_next_step_handler(msg, process_email)


def process_email(message):
    chat_id = message.chat.id
    email = message.text.strip()

    if '@' not in email or '.' not in email:
        msg = bot.send_message(chat_id, "Некорректный формат email. Попробуйте еще раз:")
        bot.register_next_step_handler(msg, process_email)
        return

    user_data[chat_id]['email'] = email

    msg = bot.send_message(chat_id, "Введите пароль (минимум 8 символов):")
    bot.register_next_step_handler(msg, process_password)

def process_password(message):
    chat_id = message.chat.id
    password = message.text.strip()

    if len(password) < 8:
        msg = bot.send_message(chat_id, "Пароль должен содержать минимум 8 символов. Попробуйте еще раз:")
        bot.register_next_step_handler(msg, process_password)
        return

    user_data[chat_id]['password'] = password

    # сохранить данные в БД
    save_user_to_db(chat_id)


def save_user_to_db(chat_id):
    user_info = user_data.get(chat_id)
    if not user_info:
        return

    # Хеширование пароля (пример с bcrypt)
    import bcrypt
    hashed_password = bcrypt.hashpw(user_info['password'].encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

    new_user = User(
         chat_id=chat_id,
         username=user_info.get('username'),
         email=user_info.get('email'),
         password_hash=hashed_password  # Храним хешированный пароль
    )

    try:
       with Session(engine) as session:
            session.add(new_user)
            session.commit()
       # Регистрация завершена успешно
       bot.send_message(chat_id, "Регистрация завершена.")

       # После регистрации показываем опцию пополнения баланса
       # show_balance_top_up(chat_id)

       # Можно сразу показать главное меню или предложить выбрать действия.
       show_main_menu(chat_id, "Выберите действие:")

    except Exception as e:
         logger.error(f"Ошибка при сохранении пользователя: {e}")
         bot.send_message(chat_id, "Произошла ошибка при сохранении данных. Попробуйте позже.")


def show_main_menu(chat_id, text):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add('Баланс', 'Предсказание')
    bot.send_message(chat_id, text, parse_mode='html', reply_markup=markup)

@bot.message_handler(func=lambda m: m.text == 'Баланс')
def handle_balance(message):
    chat_id = message.chat.id

    balance_value = user_balances.get(chat_id, 0.0)

    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton('Пополнить на 10', callback_data='deposit_10'))

    bot.send_message(
        chat_id,
        f"Ваш баланс: <b>{balance_value}</b>",
        parse_mode='html',
        reply_markup=markup
    )


@bot.callback_query_handler(func=lambda call: call.data == 'deposit_10')
def handle_deposit(call):
    chat_id = call.message.chat.id

    # Пополнение на 10 — увеличиваем баланс в памяти.

    current_balance = user_balances.get(chat_id, 0.0)
    new_balance_value = current_balance + 10

    # Обновляем баланс в памяти.

    user_balances[chat_id] = new_balance_value

    # Обновляем сообщение с балансом.

    bot.edit_message_text(
        chat_id=call.message.chat.id,
        message_id=call.message.message_id,
        text=f"Ваш баланс: <b>{new_balance_value}</b>",
        parse_mode='html'
    )


@bot.message_handler(func=lambda m: m.text == 'Предсказание')
def handle_prediction(message):
    user_chat_id = message.chat.id

    balance = user_balances.get(user_chat_id, 0.0)

    if balance >= 10:
        color_choice = random.choice(COLORS)

        new_balance_value = balance - 10  # списываем за предсказание

        # Обновляем баланс в памяти.
        user_balances[user_chat_id] = new_balance_value

        bot.send_message(
            message.chat.id,
            f"Предсказание:\nЦвет: <b>{color_choice}</b>\nТекущий баланс: <b>{new_balance_value}</b>",
            parse_mode='html'
        )
    else:
        bot.send_message(message.chat.id, "Недостаточно средств для предсказания.")


if __name__ == '__main__':
     init_db()

     print("Бот запущен")

     try:
         bot.polling(none_stop=True)

     except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"Ошибка при запуске бота: {e}")