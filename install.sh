#!/bin/bash

# Скрипт установки Telegram бота как systemd сервиса

set -e

echo "🔧 Установка InstaVorBot..."

# 1. Создаем виртуальное окружение
echo "📦 Создание виртуального окружения..."
python3 -m venv venv

# 2. Активируем виртуальное окружение и устанавливаем зависимости
echo "📥 Установка зависимостей..."
source venv/bin/activate
pip install -r requirements.txt

# 3. Проверяем наличие токена
if grep -q "your_bot_token_here" .env; then
    echo "⚠️  ВНИМАНИЕ: Не забудьте указать BOT_TOKEN в файле .env!"
    echo "   Получить токен можно у @BotFather в Telegram"
fi

# 4. Копируем systemd сервис
echo "📋 Настройка systemd сервиса..."
cp instavorbot.service /etc/systemd/system/

# 5. Перезагружаем systemd и запускаем бота
echo "🚀 Запуск бота..."
systemctl daemon-reload
systemctl enable instavorbot
systemctl start instavorbot

# 6. Показываем статус
echo ""
echo "✅ Бот установлен и запущен!"
echo ""
echo "Полезные команды:"
echo "  systemctl status instavorbot  - статус бота"
echo "  systemctl restart instavorbot - перезапуск бота"
echo "  systemctl stop instavorbot    - остановка бота"
echo "  journalctl -u instavorbot -f  - логи бота"
echo ""
systemctl status instavorbot --no-pager
