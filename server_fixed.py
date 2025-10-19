#!/usr/bin/env python3
import asyncio
import os
import yaml
import json
from typing import List, Dict, Any
from datetime import datetime, timedelta
from dotenv import load_dotenv

# Загружаем переменные окружения
load_dotenv()

from models.district import District, Street, Building, Fact, Post
from services.perplexity_service import PerplexityService
from services.gpt_service import GPTService
from services.image_service import ImageService

class MoscowHistoryContentServer:
    def __init__(self):
        self.districts: List[District] = []
        self.streets: List[Street] = []
        self.buildings: List[Building] = []
        
        # Инициализация сервисов
        self.perplexity = PerplexityService()
        self.gpt = GPTService()
        self.image = ImageService()
        
        # Загрузка конфигурации
        self.config = self._load_config()
        
        print("✅ Конфигурация загружена")
    
    def _load_config(self) -> Dict[str, Any]:
        """Загрузка конфигурации из YAML файла"""
        try:
            with open('config/mcp_config.yaml', 'r', encoding='utf-8') as f:
                return yaml.safe_load(f)
        except FileNotFoundError:
            print("⚠️  Файл конфигурации не найден, используем значения по умолчанию")
            return {
                'server': {'name': 'moscow-history-pipeline', 'version': '1.0.0'},
                'content': {'daily_posts': 24, 'min_interval_minutes': 25, 'max_interval_minutes': 45}
            }
    
    async def initialize_data(self):
        """Инициализация данных"""
        try:
            # Загрузка данных
            self.districts = District.load_all()
            self.streets = Street.load_all()
            self.buildings = Building.load_all()
            
            print("✅ Данные загружены:")
            print(f"   • Районов: {len(self.districts)}")
            print(f"   • Улиц: {len(self.streets)}")
            print(f"   • Дома: {len(self.buildings)}")
            
            # Проверка API
            print("🔍 Проверка API:")
            print(f"   • Perplexity: {'✅ настроен' if self.perplexity.api_key else '⚠️  не настроен (используем резервные варианты)'}")
            print(f"   • OpenAI GPT: {'✅ настроен' if self.gpt.api_key else '⚠️  не настроен (используем резервные варианты)'}")
        except Exception as e:
            print(f"❌ Ошибка инициализации данных: {e}")
            # Используем тестовые данные
            self.districts = [District(id="test_district", name="Тестовый район")]
            self.streets = [Street(id="test_street", name="Тестовая улица")]
            self.buildings = [Building(id="test_building", name="Тестовое здание")]
    
    async def get_server_info(self) -> Dict[str, Any]:
        """Получение информации о сервере"""
        return {
            "name": self.config['server']['name'],
            "version": self.config['server']['version'],
            "description": self.config['server'].get('description', 'MCP сервер для генерации исторического контента о Москве'),
            "objects_loaded": {
                "districts": len(self.districts),
                "streets": len(self.streets),
                "buildings": len(self.buildings)
            },
            "api_status": {
                "perplexity": bool(self.perplexity.api_key),
                "openai": bool(self.gpt.api_key)
            }
        }
    
    async def get_objects_info(self) -> Dict[str, Any]:
        """Получение информации об объектах"""
        return {
            "districts": [{"id": d.id, "name": d.name} for d in self.districts],
            "streets": [{"id": s.id, "name": s.name} for s in self.streets],
            "buildings": [{"id": b.id, "name": b.name} for b in self.buildings]
        }
    
    async def generate_complete_post(self, object_type: str, object_id: str) -> Dict[str, Any]:
        """Генерация полного поста для объекта"""
        try:
            # Находим объект
            if object_type == "district":
                obj = next((d for d in self.districts if d.id == object_id), None)
            elif object_type == "street":
                obj = next((s for s in self.streets if s.id == object_id), None)
            elif object_type == "building":
                obj = next((b for b in self.buildings if b.id == object_id), None)
            else:
                return {"success": False, "error": "Неизвестный тип объекта"}
            
            if not obj:
                return {"success": False, "error": "Объект не найден"}
            
            # Генерируем факты
            facts_result = await self.perplexity.get_historical_facts(
                object_type, obj.name
            )
            
            # Генерируем пост
            post_result = await self.gpt.generate_post(
                obj.name, facts_result.get('facts', [])
            )
            
            return {
                "success": True,
                "object": {"type": object_type, "id": object_id, "name": obj.name},
                "post": post_result,
                "facts_used": len(facts_result.get('facts', [])),
                "facts_source": facts_result.get('source', 'unknown')
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

from aiohttp import web
import json

async def handle_info(request):
    """Обработчик для /info"""
    try:
        server = MoscowHistoryContentServer()
        await server.initialize_data()
        info = await server.get_server_info()
        return web.json_response(info)
    except Exception as e:
        return web.json_response({"error": str(e)}, status=500)

async def handle_objects(request):
    """Обработчик для /objects"""
    try:
        server = MoscowHistoryContentServer()
        await server.initialize_data()
        objects = await server.get_objects_info()
        return web.json_response(objects)
    except Exception as e:
        return web.json_response({"error": str(e)}, status=500)

async def handle_generate(request):
    """Обработчик для /generate"""
    try:
        data = await request.json()
        server = MoscowHistoryContentServer()
        await server.initialize_data()
        result = await server.generate_complete_post(
            data.get('object_type', 'street'),
            data.get('object_id', 'arbat_street')
        )
        return web.json_response(result)
    except Exception as e:
        return web.json_response({"error": str(e)}, status=500)

async def init_app():
    """Инициализация приложения"""
    app = web.Application()
    app.router.add_get('/info', handle_info)
    app.router.add_get('/objects', handle_objects)
    app.router.add_post('/generate', handle_generate)
    return app

async def main():
    """Основная функция"""
    app = await init_app()
    port = int(os.getenv('MCP_SERVER_PORT', 8000))
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, '0.0.0.0', port)
    await site.start()
    print(f"🚀 MCP сервер запущен на порту {port}")
    print(f"📡 Доступен по адресу: http://0.0.0.0:{port}")
    print("🔧 Доступные эндпоинты:")
    print("   GET  /info - информация о сервере")
    print("   GET  /objects - список объектов")
    print("   POST /generate - генерация поста")
    
    # Держим сервер запущенным
    try:
        while True:
            await asyncio.sleep(1)
    except KeyboardInterrupt:
        print("🛑 Остановка сервера...")
        await runner.cleanup()

if __name__ == "__main__":
    asyncio.run(main())
