#!/bin/bash

# Moscow History MCP Server Deployment Script
# Для сервера 147.45.241.161

echo "🚀 Начинаем развертывание Moscow History MCP Server..."

# Обновление системы
echo "📦 Обновление системы..."
apt update && apt upgrade -y

# Установка Docker
echo "🐳 Установка Docker..."
curl -fsSL https://get.docker.com -o get-docker.sh
sh get-docker.sh
rm get-docker.sh

# Установка Docker Compose
echo "🔧 Установка Docker Compose..."
apt install docker-compose -y

# Создание директории проекта
echo "📁 Создание директории проекта..."
mkdir -p /opt/moscow-history-mcp
cd /opt/moscow-history-mcp

# Клонирование проекта
echo "📥 Клонирование проекта с GitHub..."
git clone https://github.com/semen243/MoscowHistoryMCP2.git .

# Создание .env файла
echo "🔑 Создание .env файла..."
cat > .env << 'EOF'
OPENAI_API_KEY=your_openai_api_key_here
PERPLEXITY_API_KEY=your_perplexity_api_key_here
IMAGE_PROCESSING_API_KEY=your_image_processing_api_key_here
MIN_FACTS_REQUIRED=3
MAX_POSTS_PER_DAY=30
MCP_SERVER_HOST=0.0.0.0
MCP_SERVER_PORT=8000
EOF

# Создание директорий
echo "📂 Создание директорий..."
mkdir -p logs output
chmod 755 logs output

# Запуск через Docker
echo "🚀 Запуск сервера через Docker..."
docker-compose up -d --build

# Проверка статуса
echo "✅ Проверка статуса..."
sleep 10
docker-compose ps

# Проверка доступности
echo "🌐 Проверка доступности..."
curl -f http://localhost:8000 && echo "✅ Сервер работает!" || echo "❌ Сервер не отвечает"

echo "🎉 Развертывание завершено!"
echo "📊 Статус: docker-compose ps"
echo "📋 Логи: docker-compose logs -f"
echo "🌐 Доступ: http://147.45.241.161:8000"

