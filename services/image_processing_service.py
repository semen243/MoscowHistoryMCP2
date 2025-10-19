#!/usr/bin/env python3
import asyncio
import aiohttp
import json
import os
from typing import Dict, Any, List, Optional
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

class ImageProcessingService:
    def __init__(self):
        self.api_key = os.getenv('IMAGE_PROCESSING_API_KEY', '5fb1c9714b1e8d89852629d86765cd50')
        self.base_url = "https://api.kie.ai/api/v1"
        self.model = "google/nano-banana-edit"
        
    async def create_image_task(self, prompt: str, image_urls: List[str], 
                               output_format: str = "png", image_size: str = "1:1",
                               callback_url: Optional[str] = None) -> Dict[str, Any]:
        """Создание задачи для обработки изображения"""
        try:
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}"
            }
            
            payload = {
                "model": self.model,
                "input": {
                    "prompt": prompt,
                    "image_urls": image_urls,
                    "output_format": output_format,
                    "image_size": image_size
                }
            }
            
            if callback_url:
                payload["callBackUrl"] = callback_url
            
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{self.base_url}/jobs/createTask",
                    headers=headers,
                    json=payload
                ) as response:
                    if response.status == 200:
                        result = await response.json()
                        return {
                            "success": True,
                            "task_id": result.get("data", {}).get("taskId"),
                            "response": result
                        }
                    else:
                        error_text = await response.text()
                        return {
                            "success": False,
                            "error": f"API error {response.status}: {error_text}",
                            "response": error_text
                        }
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }
    
    async def get_task_status(self, task_id: str) -> Dict[str, Any]:
        """Получение статуса задачи"""
        try:
            headers = {
                "Authorization": f"Bearer {self.api_key}"
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{self.base_url}/jobs/recordInfo",
                    headers=headers,
                    params={"taskId": task_id}
                ) as response:
                    if response.status == 200:
                        result = await response.json()
                        data = result.get("data", {})
                        
                        return {
                            "success": True,
                            "task_id": data.get("taskId"),
                            "state": data.get("state"),
                            "result_urls": self._extract_result_urls(data.get("resultJson", "")),
                            "fail_code": data.get("failCode"),
                            "fail_msg": data.get("failMsg"),
                            "complete_time": data.get("completeTime"),
                            "create_time": data.get("createTime"),
                            "update_time": data.get("updateTime"),
                            "response": result
                        }
                    else:
                        error_text = await response.text()
                        return {
                            "success": False,
                            "error": f"API error {response.status}: {error_text}",
                            "response": error_text
                        }
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }
    
    def _extract_result_urls(self, result_json: str) -> List[str]:
        """Извлечение URL результатов из JSON строки"""
        try:
            if result_json:
                result_data = json.loads(result_json)
                return result_data.get("resultUrls", [])
            return []
        except json.JSONDecodeError:
            return []
    
    async def wait_for_completion(self, task_id: str, max_wait_time: int = 300, 
                                 check_interval: int = 10) -> Dict[str, Any]:
        """Ожидание завершения задачи"""
        start_time = datetime.now()
        
        while (datetime.now() - start_time).seconds < max_wait_time:
            status = await self.get_task_status(task_id)
            
            if not status["success"]:
                return status
            
            state = status["state"]
            
            if state == "success":
                return {
                    "success": True,
                    "task_id": task_id,
                    "result_urls": status["result_urls"],
                    "complete_time": status["complete_time"],
                    "message": "Task completed successfully"
                }
            elif state == "fail":
                return {
                    "success": False,
                    "task_id": task_id,
                    "error": f"Task failed: {status['fail_msg']}",
                    "fail_code": status["fail_code"]
                }
            elif state in ["waiting", "queuing", "generating"]:
                await asyncio.sleep(check_interval)
                continue
            else:
                return {
                    "success": False,
                    "task_id": task_id,
                    "error": f"Unknown state: {state}"
                }
        
        return {
            "success": False,
            "task_id": task_id,
            "error": f"Task timeout after {max_wait_time} seconds"
        }
    
    async def process_image_with_style(self, image_url: str, object_name: str, 
                                     object_type: str) -> Dict[str, Any]:
        """Обработка изображения с применением стиля согласно инструкции"""
        
        # Выбираем стиль согласно инструкции
        styles = [
            "архитектурная акварель в духе Jean-Jacques Sempé",
            "Sempé + pastel illustration"
        ]
        selected_style = styles[0]  # Можно рандомизировать
        
        # Формируем промт согласно инструкции
        if object_type == "district":
            prompt = f"Официальный герб района {object_name}, Москва, в высоком качестве"
        else:
            prompt = f"Сделай фото рисованным, четко повторяя, ничего не изменяя. Стиль — \"{selected_style}\". Фото: {object_name}, Москва"
        
        # Создаем задачу
        task_result = await self.create_image_task(
            prompt=prompt,
            image_urls=[image_url],
            output_format="png",
            image_size="1:1"
        )
        
        if not task_result["success"]:
            return task_result
        
        task_id = task_result["task_id"]
        
        # Ждем завершения
        completion_result = await self.wait_for_completion(task_id)
        
        if completion_result["success"]:
            return {
                "success": True,
                "task_id": task_id,
                "processed_image_url": completion_result["result_urls"][0] if completion_result["result_urls"] else None,
                "style": selected_style,
                "prompt": prompt,
                "object_name": object_name,
                "object_type": object_type,
                "complete_time": completion_result["complete_time"]
            }
        else:
            return completion_result
    
    async def get_available_styles(self) -> List[str]:
        """Получение доступных стилей"""
        return [
            "архитектурная акварель в духе Jean-Jacques Sempé",
            "Sempé + pastel illustration"
        ]
    
    async def test_api_connection(self) -> Dict[str, Any]:
        """Тестирование подключения к API"""
        try:
            headers = {
                "Authorization": f"Bearer {self.api_key}"
            }
            
            # Простой запрос для проверки API
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{self.base_url}/jobs/recordInfo",
                    headers=headers,
                    params={"taskId": "test"}
                ) as response:
                    if response.status in [200, 400, 404]:  # 400/404 тоже нормально для тестового ID
                        return {
                            "success": True,
                            "message": "API connection successful",
                            "status_code": response.status
                        }
                    else:
                        return {
                            "success": False,
                            "error": f"API connection failed with status {response.status}"
                        }
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }
