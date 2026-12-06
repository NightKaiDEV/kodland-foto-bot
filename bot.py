from telebot import TeleBot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
from logic import *
import schedule
import threading
import time
import os
import cv2
from config import *

bot = TeleBot(API_TOKEN)


def gen_markup(id):
    """
    Клавиатура с одной кнопкой «Получить!». В callback_data лежит id приза
    """
    markup = InlineKeyboardMarkup()
    markup.row_width = 1
    markup.add(InlineKeyboardButton("Получить!", callback_data=id))
    return markup


@bot.message_handler(commands=['rating'])
def handle_rating(message):
    """
    Хендлер для команды /rating: выводит таблицу из 10 лучших пользователей по количеству призов
    """
    res = manager.get_rating()
    res = [f'| @{str(x[0]):<11} | {x[1]:<11}|\n{"_"*26}' for x in res]
    res = '\n'.join(res)
    res = f'|USER_NAME    |COUNT_PRIZE|\n{"_"*26}\n' + res
    bot.send_message(message.chat.id, res)


@bot.message_handler(commands=['my_score'])
def get_my_score(message):
    """
    Хендлер для команды /my_score: отправляет коллаж со всеми призами

    Полученные пользователем картинки показываются в оригинале,
    а те, которые он не получил, остаются зашифрованными.
    """
    user_id = message.chat.id
    prizes = [x[0] for x in manager.get_winners_img(user_id)]  # файлы, которые получил пользователь

    all_images = sorted(x for x in os.listdir('img') if x.lower().endswith(('.jpg', '.jpeg', '.png')))
    if not all_images:
        bot.send_message(user_id, 'Пока нет ни одной картинки для коллажа.')
        return

    os.makedirs('hidden_img', exist_ok=True)
    image_paths = []
    for name in all_images:
        if name in prizes:
            image_paths.append(f'img/{name}')
        else:
            if not os.path.exists(f'hidden_img/{name}'):
                hide_img(name)  # зашифрованной копии ещё нет (картинку не рассылали), создаём
            image_paths.append(f'hidden_img/{name}')

    collage = create_collage(image_paths)
    collage_path = f'collage_{user_id}.jpg'
    cv2.imwrite(collage_path, collage)
    with open(collage_path, 'rb') as photo:
        bot.send_photo(user_id, photo, caption=f'Твои достижения: {len(prizes)} из {len(all_images)} 🏆')
    os.remove(collage_path)  # временный файл больше не нужен


@bot.callback_query_handler(func=lambda call: True)
def callback_query(call):
    """
    Хендлер для кнопки «Получить!»: приз получают только первые три пользователя

    Если победителей меньше трёх, пользователь записывается в победители и получает
    расшифрованную картинку (повторно получить её нельзя). Остальным бот отвечает,
    что они не успели.
    """
    prize_id = call.data
    user_id = call.message.chat.id

    if manager.get_winners_count(prize_id) < 3:
        res = manager.add_winner(user_id, prize_id)
        if res:
            img = manager.get_prize_img(prize_id)
            with open(f'img/{img}', 'rb') as photo:
                bot.send_photo(user_id, photo, caption="Поздравляем! Ты получил картинку!")
        else:
            bot.send_message(user_id, 'Ты уже получил картинку!')
    else:
        bot.send_message(user_id, "К сожалению, ты не успел получить картинку! Попробуй в следующий раз!)")


def send_message():
    """
    Рассылка: берёт случайный неиспользованный приз, шифрует его и отправляет всем пользователям
    """
    try:
        prize_id, img = manager.get_random_prize()[:2]
    except IndexError:
        return  # неиспользованных призов не осталось
    manager.mark_prize_used(prize_id)
    hide_img(img)
    for user in manager.get_users():
        try:
            with open(f'hidden_img/{img}', 'rb') as photo:
                bot.send_photo(user, photo, reply_markup=gen_markup(id=prize_id))
        except Exception as e:
            print(f'Не удалось отправить пользователю {user}: {e}')  # например, пользователь заблокировал бота


def shedule_thread():
    """
    Поток планировщика: запускает рассылку по расписанию
    """
    schedule.every().minute.do(send_message)  # Здесь ты можешь задать периодичность отправки картинок
    while True:
        schedule.run_pending()
        time.sleep(1)


@bot.message_handler(commands=['start'])
def handle_start(message):
    """
    Хендлер для команды /start: регистрирует нового пользователя
    """
    user_id = message.chat.id
    if user_id in manager.get_users():
        bot.reply_to(message, "Ты уже зарегистрирован!")
    else:
        manager.add_user(user_id, message.from_user.username)
        bot.reply_to(message, """Привет! Добро пожаловать!
Тебя успешно зарегистрировали!
Каждый час тебе будут приходить новые картинки и у тебя будет шанс их получить!
Для этого нужно быстрее всех нажать на кнопку 'Получить!'

Только три первых пользователя получат картинку!)""")


def polling_thread():
    """
    Поток бота: принимает сообщения и нажатия на кнопки
    """
    bot.polling(none_stop=True)


if __name__ == '__main__':
    manager = DatabaseManager(DATABASE)
    manager.create_tables()

    polling_thread = threading.Thread(target=polling_thread)
    polling_shedule = threading.Thread(target=shedule_thread)

    polling_thread.start()
    polling_shedule.start()