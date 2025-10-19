#!/usr/bin/env python3
import asyncio
import os
import yaml
import json
import random
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
from dotenv import load_dotenv

# Загружаем переменные окружения
load_dotenv()

from models.district import District, Street, Building, Fact, Post
from services.perplexity_service import PerplexityService
from services.gpt_service import GPTService
from services.image_service import ImageService
from services.image_processing_service import ImageProcessingService

class MoscowHistoryContentServer:
    def __init__(self):
        self.districts: List[District] = []
        self.streets: List[Street] = []
        self.buildings: List[Building] = []
        self.published_posts: set = set()
        
        # Инициализация сервисов
        self.perplexity = PerplexityService()
        self.gpt = GPTService()
        self.image = ImageService()
        self.image_processor = ImageProcessingService()
        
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
                'content': {
                    'daily_posts': 24,
                    'min_interval_minutes': 25,
                    'max_interval_minutes': 45,
                    'min_facts_required': 3,
                    'text_limits': {'min_chars': 900, 'max_chars': 1000}
                }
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
            print(f"   • Image Processing: {'✅ настроен' if self.image_processor.api_key else '⚠️  не настроен'}")
        except Exception as e:
            print(f"❌ Ошибка инициализации данных: {e}")
            # Используем тестовые данные
            self.districts = [District(id="test_district", name="Тестовый район")]
            self.streets = [Street(id="test_street", name="Тестовая улица")]
            self.buildings = [Building(id="test_building", address="Тестовый адрес")]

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
                "openai": bool(self.gpt.api_key),
                "image_processing": bool(self.image_processor.api_key)
            },
            "published_posts": len(self.published_posts)
        }

    async def get_objects_info(self) -> Dict[str, Any]:
        """Получение информации об объектах"""
        try:
        return {
            "districts": [{"id": d.id, "name": d.name} for d in self.districts],
                "streets": [{"id": s.id, "name": s.name} for s in self.streets],
                "buildings": [{"id": b.id, "name": b.address} for b in self.buildings]
            }
        except Exception as e:
            return {
                "error": str(e),
                "districts": [],
                "streets": [],
                "buildings": []
            }
    
    async def collect_facts_for_object(self, object_type: str, object_name: str) -> Dict[str, Any]:
        """Этап 2: Сбор информации через Perplexity"""
        prompt = f"""Собери краткую сводку фактов про {object_type} "{object_name}", Москва. 
        Нужны интересные истории, исторические факты, легенды, байки, заметные личности, архитектурные особенности. 
        Верни 5–12 фактов (1–3 предложения каждый) с годом/периодом, и ссылками на источники. 
        Отсекай общие описания без конкретики."""
        
        result = await self.perplexity.get_historical_facts(object_type, object_name)
        
        if result.get('success') and len(result.get('facts', [])) >= 3:
            return {
                "success": True,
                "facts": result['facts'],
                "source": result.get('source', 'perplexity'),
                "count": len(result['facts'])
            }
        else:
        return {
                "success": False,
                "error": "Недостаточно фактов для публикации (минимум 3)",
                "facts": result.get('facts', []),
                "count": len(result.get('facts', []))
            }
    
    async def generate_post_text(self, object_name: str, facts: List[str], object_type: str) -> Dict[str, Any]:
        """Этап 3: Создание текста через GPT"""
        facts_text = "\n".join([f"- {fact}" for fact in facts])
        
        prompt = f"""Ты — супер редактор с 20 летним стажем Telegram-канала об истории Москвы. 
        На входе — плотная выжимка фактов об объекте ({object_type} "{object_name}"). 
        Напиши пост для подписи к фото, чтобы он был читаемым, увлекательным, чтобы люди задерживались на нем (не сухой текст).

        Требования:
        - Используй максимально доступный лимит символов, но уложись в 900–1000 символов.
        - Структура:
          * Цепляющее первое предложение (крючок, вопрос, контраст).
          * 2–4 коротких абзаца с фактами, без воды.
          * Финал — лёгкий «зацеп» или мысль, которая заставит задуматься.
        - Стиль: Живой, эмоциональный, но без кликбейта и императивов.
        - Запрещено: Эмодзи и ссылки.
        - Результат: Текст должен читаться как мини-история, которую хочется дочитать до конца.

        Факты:
        {facts_text}"""
        
        result = await self.gpt.generate_post(object_name, facts)
        
        if result.get('success'):
            text = result.get('text', '')
            char_count = len(text)
            
            # Проверка лимитов символов
            if 900 <= char_count <= 1000:
                return {
                    "success": True,
                    "text": text,
                    "character_count": char_count,
                    "ready_for_publication": True
                }
            else:
        return {
                    "success": False,
                    "error": f"Неподходящая длина текста: {char_count} символов (требуется 900-1000)",
                    "text": text,
                    "character_count": char_count,
                    "ready_for_publication": False
                }
        else:
            return result
    
    async def generate_image_prompt(self, object_type: str, object_name: str, 
                                  source_image_url: Optional[str] = None) -> Dict[str, Any]:
        """Этап 4: Подготовка изображения"""
        if object_type == "district":
            # Для районов используем герб
            return {
                "success": True,
                "image_type": "coat_of_arms",
                "prompt": f"Официальный герб района {object_name}, Москва",
                "style": "official",
                "image_size": "1:1",
                "output_format": "png"
            }
        else:
            # Для улиц и домов - архитектурная иллюстрация
            styles = [
                "архитектурная акварель в духе Jean-Jacques Sempé",
                "Sempé + pastel illustration"
            ]
            selected_style = random.choice(styles)
            
            result = {
                "success": True,
                "image_type": "architectural_illustration",
                "prompt": f"Сделай фото рисованным, четко повторяя, ничего не изменяя. Стиль — \"{selected_style}\". Фото: {object_name}, Москва",
                "style": selected_style,
                "image_size": "1:1",
                "output_format": "png"
            }
            
            # Если есть исходное изображение, обрабатываем его
            if source_image_url:
                processing_result = await self.image_processor.process_image_with_style(
                    source_image_url, object_name, object_type
                )
                if processing_result["success"]:
                    result["processed_image_url"] = processing_result["processed_image_url"]
                    result["task_id"] = processing_result["task_id"]
                    result["processing_success"] = True
                else:
                    result["processing_error"] = processing_result["error"]
                    result["processing_success"] = False
            
            return result
    
    async def quality_control(self, post_data: Dict[str, Any]) -> Dict[str, Any]:
        """Этап 5: Контроль качества"""
        checks = {
            "text_length": False,
            "facts_count": False,
            "uniqueness": False,
            "no_emojis": False,
            "no_links": False
        }
        
        # Проверка длины текста
        text = post_data.get('text', '')
        char_count = len(text)
        checks["text_length"] = 900 <= char_count <= 1000
        
        # Проверка количества фактов
        facts_count = post_data.get('facts_used', 0)
        checks["facts_count"] = facts_count >= 3
        
        # Проверка уникальности (простая проверка по ID объекта)
        object_id = f"{post_data.get('object_type', '')}_{post_data.get('object_id', '')}"
        checks["uniqueness"] = object_id not in self.published_posts
        
        # Проверка на эмодзи и ссылки
        checks["no_emojis"] = not any(ord(char) > 127 for char in text)
        checks["no_links"] = "http" not in text.lower() and "www" not in text.lower()
        
        all_passed = all(checks.values())
        
        return {
            "passed": all_passed,
            "checks": checks,
            "ready_for_publication": all_passed
        }
    
    async def generate_complete_post(self, object_type: str, object_id: str) -> Dict[str, Any]:
        """Полная генерация поста согласно инструкции"""
        try:
            # Находим объект
        if object_type == "district":
                obj = next((d for d in self.districts if d.id == object_id), None)
                obj_name = obj.name if obj else "Unknown"
            elif object_type == "street":
                obj = next((s for s in self.streets if s.id == object_id), None)
                obj_name = obj.name if obj else "Unknown"
            elif object_type == "building":
                obj = next((b for b in self.buildings if b.id == object_id), None)
                obj_name = obj.address if obj else "Unknown"
            else:
                return {"success": False, "error": "Неизвестный тип объекта"}
            
            if not obj:
                return {"success": False, "error": "Объект не найден"}
            
            # Этап 2: Сбор фактов
            facts_result = await self.collect_facts_for_object(object_type, obj_name)
            if not facts_result['success']:
                return facts_result
            
            # Этап 3: Генерация текста
            text_result = await self.generate_post_text(obj_name, facts_result['facts'], object_type)
            if not text_result['success']:
                return text_result
            
            # Этап 4: Подготовка изображения
            # Получаем URL исходного изображения (можно добавить в данные объектов)
            source_image_url = getattr(obj, 'image_url', None)
            image_result = await self.generate_image_prompt(object_type, obj_name, source_image_url)
            
            # Этап 5: Контроль качества
            post_data = {
                "object_type": object_type,
                "object_id": object_id,
                "text": text_result['text'],
                "facts_used": facts_result['count'],
                "character_count": text_result['character_count']
            }
            
            quality_result = await self.quality_control(post_data)
            
            # Формируем итоговый результат
            result = {
                "success": True,
                "object": {"type": object_type, "id": object_id, "name": obj_name},
                "post": {
                    "text": text_result['text'],
                    "character_count": text_result['character_count'],
                    "ready_for_publication": text_result['ready_for_publication'] and quality_result['ready_for_publication']
                },
                "facts": {
                    "used": facts_result['count'],
                    "source": facts_result['source'],
                    "list": facts_result['facts']
                },
                "image": image_result,
                "quality_control": quality_result,
                "generated_at": datetime.now().isoformat()
            }
            
            # Добавляем в опубликованные посты
            if quality_result['ready_for_publication']:
                self.published_posts.add(f"{object_type}_{object_id}")
            
            return result
            
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    async def get_daily_workflow(self) -> Dict[str, Any]:
        """Ежедневный рабочий процесс"""
        # Выбираем район дня
        district = random.choice(self.districts) if self.districts else None
        
        if not district:
            return {"success": False, "error": "Нет доступных районов"}
        
        # Получаем улицы и дома этого района
        district_streets = [s for s in self.streets if getattr(s, 'district_id', '') == district.id]
        district_buildings = [b for b in self.buildings if getattr(b, 'district_id', '') == district.id]
        
        workflow = {
            "district_of_day": {
                "id": district.id,
                "name": district.name
            },
            "available_objects": {
                "streets": [{"id": s.id, "name": s.name} for s in district_streets],
                "buildings": [{"id": b.id, "name": b.address} for b in district_buildings]
            },
            "recommended_order": [
                {"type": "district", "id": district.id, "name": district.name},
                *[{"type": "street", "id": s.id, "name": s.name} for s in district_streets[:5]],
                *[{"type": "building", "id": b.id, "name": b.address} for b in district_buildings[:5]]
            ]
        }
        
        return {"success": True, "workflow": workflow}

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

async def handle_facts(request):
    """Обработчик для /facts - сбор фактов"""
    try:
        data = await request.json()
        server = MoscowHistoryContentServer()
        await server.initialize_data()
        result = await server.collect_facts_for_object(
            data.get('object_type', 'street'),
            data.get('object_name', 'Арбат')
        )
        return web.json_response(result)
    except Exception as e:
        return web.json_response({"error": str(e)}, status=500)

async def handle_generate(request):
    """Обработчик для /generate - полная генерация поста"""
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

async def handle_workflow(request):
    """Обработчик для /workflow - ежедневный рабочий процесс"""
    try:
        server = MoscowHistoryContentServer()
        await server.initialize_data()
        result = await server.get_daily_workflow()
        return web.json_response(result)
    except Exception as e:
        return web.json_response({"error": str(e)}, status=500)

async def handle_image_processing(request):
    """Обработчик для /image/process - обработка изображения"""
    try:
        data = await request.json()
        server = MoscowHistoryContentServer()
        await server.initialize_data()
        
        result = await server.image_processor.process_image_with_style(
            data.get('image_url'),
            data.get('object_name', 'Unknown'),
            data.get('object_type', 'street')
        )
        return web.json_response(result)
    except Exception as e:
        return web.json_response({"error": str(e)}, status=500)

async def handle_image_task_status(request):
    """Обработчик для /image/status - статус задачи обработки изображения"""
    try:
        task_id = request.query.get('task_id')
        if not task_id:
            return web.json_response({"error": "task_id parameter required"}, status=400)
        
        server = MoscowHistoryContentServer()
        await server.initialize_data()
        
        result = await server.image_processor.get_task_status(task_id)
        return web.json_response(result)
    except Exception as e:
        return web.json_response({"error": str(e)}, status=500)

async def handle_image_test(request):
    """Обработчик для /image/test - тест API обработки изображений"""
    try:
        server = MoscowHistoryContentServer()
        await server.initialize_data()
        
        result = await server.image_processor.test_api_connection()
        return web.json_response(result)
    except Exception as e:
        return web.json_response({"error": str(e)}, status=500)

async def init_app():
    """Инициализация приложения"""
    app = web.Application()
    app.router.add_get('/info', handle_info)
    app.router.add_get('/objects', handle_objects)
    app.router.add_post('/facts', handle_facts)
    app.router.add_post('/generate', handle_generate)
    app.router.add_get('/workflow', handle_workflow)
    app.router.add_post('/image/process', handle_image_processing)
    app.router.add_get('/image/status', handle_image_task_status)
    app.router.add_get('/image/test', handle_image_test)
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
    print("   POST /facts - сбор фактов для объекта")
    print("   POST /generate - полная генерация поста")
    print("   GET  /workflow - ежедневный рабочий процесс")
    print("   POST /image/process - обработка изображения")
    print("   GET  /image/status - статус задачи обработки")
    print("   GET  /image/test - тест API обработки изображений")
    
    # Держим сервер запущенным
    try:
        while True:
            await asyncio.sleep(1)
    except KeyboardInterrupt:
        print("🛑 Остановка сервера...")
        await runner.cleanup()

if __name__ == "__main__":
    asyncio.run(main())