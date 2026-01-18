"""
多模态服务 - 支持图像、语音、文件处理
"""
import os
import uuid
import aiofiles
import structlog
from typing import Dict, Any, Optional, List
from fastapi import UploadFile
from PIL import Image
import pytesseract
import speech_recognition as sr
from pydub import AudioSegment
import tempfile
import asyncio
import base64
import json
import threading
import time
import wave
import requests
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.redis_client import RedisClient

logger = structlog.get_logger()

# 尝试导入阿里云DashScope（用于语音识别）
DASHSCOPE_AVAILABLE = False
dashscope = None
OmniRealtimeConversation = None
OmniRealtimeCallback = None
MultiModality = None
AudioFormat = None
TranscriptionParams = None

try:
    import dashscope as dashscope_sdk  # type: ignore
    dashscope = dashscope_sdk
    try:
        from dashscope.audio.qwen_omni import (  # type: ignore
            OmniRealtimeConversation,
            OmniRealtimeCallback,
            MultiModality,
            AudioFormat,
            TranscriptionParams,
        )
        DASHSCOPE_AVAILABLE = True
        logger.info("✅ DashScope Qwen-ASR实时语音模块已加载")
    except ImportError as import_error:
        DASHSCOPE_AVAILABLE = False
        logger.warning(f"⚠️ 当前DashScope版本不支持Qwen-ASR-Realtime: {import_error}")
except ImportError as dashscope_import_error:
    DASHSCOPE_AVAILABLE = False
    logger.warning(f"⚠️ DashScope未安装，语音识别将使用离线方法或fallback: {dashscope_import_error}")


class MultimodalService:
    """多模态处理服务"""
    
    def __init__(self, db: AsyncSession, redis: RedisClient):
        self.db = db
        self.redis = redis
        self.upload_path = settings.UPLOAD_PATH
        
        # 确保上传目录存在
        os.makedirs(self.upload_path, exist_ok=True)
        os.makedirs(os.path.join(self.upload_path, "images"), exist_ok=True)
        os.makedirs(os.path.join(self.upload_path, "audio"), exist_ok=True)
        os.makedirs(os.path.join(self.upload_path, "files"), exist_ok=True)
    
    async def process_file(
        self,
        file: UploadFile,
        message: str = ""
    ) -> str:
        """处理上传的文件"""
        try:
            # 验证文件
            if not self._validate_file(file):
                raise ValueError("不支持的文件类型或文件过大")
            
            # 保存文件
            file_path = await self._save_file(file)
            
            # 根据文件类型进行处理
            content_type = file.content_type
            processed_content = message
            
            if content_type.startswith("image/"):
                # 图像处理
                image_text = await self._process_image(file_path)
                if image_text:
                    processed_content += f"\n\n[图像识别内容]: {image_text}"
                else:
                    processed_content += f"\n\n[用户上传了图片: {file.filename}]"
                    
            elif content_type.startswith("audio/"):
                # 语音处理
                audio_text = await self._process_audio(file_path)
                if audio_text:
                    processed_content = audio_text if not message else f"{message}\n\n[语音转文字]: {audio_text}"
                else:
                    processed_content += f"\n\n[用户上传了音频文件: {file.filename}]"
                    
            elif content_type == "application/pdf":
                # PDF处理
                pdf_text = await self._process_pdf(file_path)
                if pdf_text:
                    processed_content += f"\n\n[PDF内容摘要]: {pdf_text[:500]}..."
                else:
                    processed_content += f"\n\n[用户上传了PDF文件: {file.filename}]"
                    
            else:
                # 其他文件类型
                processed_content += f"\n\n[用户上传了文件: {file.filename}]"
            
            # 缓存处理结果
            if self.redis:
                cache_key = f"file_processed:{os.path.basename(file_path)}"
                await self.redis.set(cache_key, {
                    "original_filename": file.filename,
                    "file_path": file_path,
                    "content_type": content_type,
                    "processed_content": processed_content
                }, expire=3600)
            
            return processed_content
            
        except Exception as e:
            logger.error("文件处理失败", error=str(e), filename=file.filename)
            return f"{message}\n\n[文件处理失败: {str(e)}]"
    
    def _validate_file(self, file: UploadFile) -> bool:
        """验证文件"""
        # 检查文件大小
        if file.size and file.size > settings.MAX_FILE_SIZE:
            return False
        
        # 检查文件类型
        if file.content_type not in settings.ALLOWED_FILE_TYPES:
            return False
        
        return True
    
    async def _save_file(self, file: UploadFile) -> str:
        """保存文件"""
        try:
            # 生成唯一文件名
            file_extension = os.path.splitext(file.filename)[1]
            unique_filename = f"{uuid.uuid4()}{file_extension}"
            
            # 根据文件类型选择子目录
            if file.content_type.startswith("image/"):
                subdir = "images"
            elif file.content_type.startswith("audio/"):
                subdir = "audio"
            else:
                subdir = "files"
            
            file_path = os.path.join(self.upload_path, subdir, unique_filename)
            
            # 保存文件
            async with aiofiles.open(file_path, "wb") as f:
                content = await file.read()
                await f.write(content)
            
            logger.info("文件保存成功", 
                       original_filename=file.filename,
                       saved_path=file_path)
            
            return file_path
            
        except Exception as e:
            logger.error("文件保存失败", error=str(e))
            raise
    
    async def save_multiple_files(
        self,
        files: List[UploadFile],
        upload_base_dir: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        保存多个文件
        返回: List[Dict] - 每个元素包含: {file, content, path, url, absolute_path, filename}
        """
        import logging
        from pathlib import Path
        logger = logging.getLogger(__name__)
        
        saved_files = []
        
        # 确定上传目录
        if upload_base_dir:
            base_dir = Path(upload_base_dir)
        else:
            base_dir = Path(self.upload_path).parent if hasattr(self, 'upload_path') else Path.cwd()
        
        for file in files:
            try:
                # 根据文件类型选择不同的上传目录
                if file.content_type.startswith('audio/'):
                    upload_dir = base_dir / "uploads" / "audio"
                elif file.content_type.startswith('image/'):
                    upload_dir = base_dir / "uploads" / "images"
                else:
                    upload_dir = base_dir / "uploads" / "documents"
                
                upload_dir.mkdir(parents=True, exist_ok=True)
                
                # 生成唯一文件名
                file_extension = Path(file.filename).suffix if file.filename else ""
                unique_filename = f"{uuid.uuid4()}{file_extension}"
                file_path = upload_dir / unique_filename
                
                # 异步保存文件
                file_content = await file.read()
                async with aiofiles.open(file_path, 'wb') as f:
                    await f.write(file_content)
                
                # 获取绝对路径用于后续处理
                absolute_file_path = file_path.resolve()
                
                # 根据文件类型生成URL
                if file.content_type.startswith('audio/'):
                    file_url = f"/uploads/audio/{unique_filename}"
                elif file.content_type.startswith('image/'):
                    file_url = f"/uploads/images/{unique_filename}"
                else:
                    file_url = f"/uploads/documents/{unique_filename}"
                
                file_info = {
                    'file': file,
                    'content': file_content,
                    'path': file_path,
                    'url': file_url,
                    'absolute_path': absolute_file_path,
                    'filename': unique_filename
                }
                saved_files.append(file_info)
                
                logger.info(f"文件已保存: {absolute_file_path}, URL: {file_url}")
                
            except Exception as e:
                logger.error(f"保存文件失败 ({file.filename}): {e}", exc_info=True)
                raise
        
        return saved_files
    
    async def _process_image(self, file_path: str) -> Optional[str]:
        """处理图像文件 - OCR文字识别"""
        try:
            # 在线程池中运行OCR
            loop = asyncio.get_event_loop()
            text = await loop.run_in_executor(
                None,
                self._extract_text_from_image,
                file_path
            )
            
            if text and text.strip():
                logger.info("图像文字识别成功", file_path=file_path, text_length=len(text))
                return text.strip()
            
            return None
            
        except Exception as e:
            logger.error("图像处理失败", error=str(e), file_path=file_path)
            return None
    
    def _extract_text_from_image(self, file_path: str) -> str:
        """从图像中提取文字"""
        try:
            # 打开图像
            image = Image.open(file_path)
            
            # 预处理图像（可选）
            # 转换为RGB模式
            if image.mode != 'RGB':
                image = image.convert('RGB')
            
            # 使用pytesseract进行OCR
            # 设置中文识别
            text = pytesseract.image_to_string(
                image,
                lang='chi_sim+eng',  # 中文简体+英文
                config='--oem 3 --psm 6'
            )
            
            return text
            
        except Exception as e:
            logger.error("OCR文字提取失败", error=str(e))
            return ""
    
    async def process_audio(self, file_path: str) -> Optional[str]:
        """处理音频文件 - 语音转文字（公共方法）"""
        return await self._process_audio(file_path)
    
    async def _process_audio(self, file_path: str) -> Optional[str]:
        """处理音频文件 - 语音转文字"""
        try:
            logger.info(f"开始处理音频文件: {file_path}")
            
            # 检查文件是否存在
            if not os.path.exists(file_path):
                logger.error(f"音频文件不存在: {file_path}")
                return None
            
            # 在线程池中运行语音识别
            loop = asyncio.get_event_loop()
            text = await loop.run_in_executor(
                None,
                self._speech_to_text,
                file_path
            )
            
            if text and text.strip():
                logger.info("语音识别成功", file_path=file_path, text_length=len(text), text_preview=text[:50])
                return text.strip()
            else:
                logger.warning("语音识别未返回内容", file_path=file_path)
                return None
            
        except Exception as e:
            logger.error("音频处理失败", error=str(e), error_type=type(e).__name__, file_path=file_path, exc_info=True)
            return None
    
    def _speech_to_text(self, file_path: str) -> str:
        """语音转文字"""
        wav_path = None
        try:
            logger.info(f"🎤 开始语音转文字: {file_path}")
            logger.info(f"   文件路径类型: {type(file_path)}")
            logger.info(f"   文件是否存在: {os.path.exists(file_path) if file_path else False}")
            
            # 检查文件大小
            file_size = os.path.getsize(file_path) if os.path.exists(file_path) else 0
            logger.info(f"📊 音频文件大小: {file_size} 字节")
            if file_size == 0:
                logger.error("❌ 音频文件为空")
                return ""
            if file_size > 10 * 1024 * 1024:  # 10MB限制
                logger.error(f"❌ 音频文件过大: {file_size} 字节")
                return ""
            
            # 初始化语音识别器
            recognizer = sr.Recognizer()
            
            # 检查文件格式，决定是否需要转换
            file_ext = os.path.splitext(file_path)[1].lower()
            needs_conversion = file_ext not in ['.wav', '.flac', '.aiff']
            
            # 对于DashScope，可以直接处理多种格式（如果可用）
            # 如果是webm等格式且DashScope可用，可以直接使用DashScope处理，跳过转换
            if needs_conversion and DASHSCOPE_AVAILABLE and file_ext in ['.webm', '.mp3', '.ogg', '.m4a']:
                logger.info(f"⚠️ 文件格式为{file_ext}，但DashScope支持直接处理，跳过转换步骤")
                # 直接使用原文件调用DashScope API（在后面的逻辑中）
                wav_path = file_path  # 使用原文件路径
            else:
                # 转换音频格式为WAV（如果需要）
                logger.info(f"🔄 转换音频格式为WAV: {file_path}")
                try:
                    wav_path = self._convert_to_wav(file_path)
                    if not wav_path:
                        logger.error("❌ 音频格式转换返回None")
                        # 如果转换失败但DashScope可用，尝试直接处理原文件
                        if DASHSCOPE_AVAILABLE:
                            logger.warning("⚠️ 转换失败，尝试使用DashScope直接处理原文件")
                            wav_path = file_path
                        else:
                            return ""
                    if not os.path.exists(wav_path):
                        logger.error(f"❌ 转换后的WAV文件不存在: {wav_path}")
                        # 如果文件不存在但DashScope可用，尝试直接处理原文件
                        if DASHSCOPE_AVAILABLE:
                            logger.warning("⚠️ WAV文件不存在，尝试使用DashScope直接处理原文件")
                            wav_path = file_path
                        else:
                            return ""
                    else:
                        wav_size = os.path.getsize(wav_path)
                        logger.info(f"✅ WAV文件转换成功，大小: {wav_size} 字节")
                except Exception as convert_error:
                    logger.error(f"❌ 音频格式转换失败: {str(convert_error)}", exc_info=True)
                    # 如果转换失败但DashScope可用，尝试直接处理原文件
                    if DASHSCOPE_AVAILABLE:
                        logger.warning("⚠️ 转换异常，尝试使用DashScope直接处理原文件")
                        wav_path = file_path
                    else:
                        return ""
            
            # 如果使用DashScope，先尝试DashScope识别（支持多种格式）
            # 这样即使没有转换也能识别
            if DASHSCOPE_AVAILABLE:
                logger.info(f"🇨🇳 优先使用DashScope识别（支持{file_ext}格式）: {wav_path}")
                # DashScope识别逻辑在下面，这里先跳过speech_recognition读取
            
            logger.info(f"📖 读取音频文件: {wav_path}")
            # 读取音频文件（仅用于speech_recognition，如果DashScope失败才使用）
            try:
                # 检查文件是否是WAV格式，只有WAV格式才能用speech_recognition读取
                if not wav_path.lower().endswith('.wav'):
                    logger.warning(f"⚠️ 文件不是WAV格式({file_ext})，speech_recognition可能无法读取")
                    logger.info("💡 将直接使用DashScope API识别")
                    # 跳过speech_recognition，直接使用DashScope
                    audio_data = None
                else:
                    with sr.AudioFile(wav_path) as source:
                        # 检查音频文件信息
                        audio_info = source.DURATION
                        logger.info(f"📊 音频时长: {audio_info} 秒")
                        
                        if audio_info == 0:
                            logger.error("❌ 音频时长为0，无法识别")
                            return ""
                        if audio_info > 60:
                            logger.warning(f"⚠️ 音频时长较长({audio_info}秒)，可能影响识别速度")
                        
                        # 调整环境噪声（减少时间以提高速度）
                        logger.info("🔊 调整环境噪声...")
                        recognizer.adjust_for_ambient_noise(source, duration=0.3)
                        
                        # 读取音频数据
                        logger.info("📥 读取音频数据...")
                        audio_data = recognizer.record(source)
                        # 计算音频时长（使用AudioData的属性）
                        try:
                            duration = len(audio_data.frame_data) / audio_data.sample_rate if hasattr(audio_data, 'frame_data') and hasattr(audio_data, 'sample_rate') else 0
                            logger.info(f"✅ 音频数据读取完成，时长: {duration:.2f} 秒，采样率: {audio_data.sample_rate if hasattr(audio_data, 'sample_rate') else 'unknown'}Hz")
                        except:
                            logger.info(f"✅ 音频数据读取完成")
            except Exception as read_error:
                error_msg = str(read_error)
                logger.error(f"❌ 读取音频文件失败: {error_msg}", exc_info=True)
                # 如果读取失败但DashScope可用，继续尝试DashScope识别
                if DASHSCOPE_AVAILABLE and ("could not be read" in error_msg.lower() or "format" in error_msg.lower()):
                    logger.warning("⚠️ speech_recognition无法读取，但DashScope可能支持，继续尝试")
                    audio_data = None  # 标记为None，跳过speech_recognition，直接使用DashScope
                else:
                    return ""
            
            # 方法1: 优先使用离线识别（如果配置为offline，不依赖外网）
            if settings.SPEECH_RECOGNITION_TYPE == "offline":
                logger.info("🔍 尝试使用离线语音识别(Sphinx)...")
                # 检查audio_data是否可用（如果为None，说明文件格式不支持speech_recognition）
                if audio_data is None:
                    logger.warning("⚠️ 音频数据不可用（可能是非WAV格式），尝试转换后再识别")
                    # 如果audio_data为None，可能是因为文件格式问题，尝试重新读取
                    if wav_path and os.path.exists(wav_path) and wav_path.lower().endswith('.wav'):
                        try:
                            with sr.AudioFile(wav_path) as source:
                                recognizer.adjust_for_ambient_noise(source, duration=0.3)
                                audio_data = recognizer.record(source)
                                logger.info("✅ 重新读取音频数据成功")
                        except Exception as reread_error:
                            logger.warning(f"⚠️ 重新读取音频失败: {reread_error}")
                
                if audio_data is not None:
                    try:
                        # 检查是否安装了Sphinx
                        text = recognizer.recognize_sphinx(audio_data, language='zh-CN')
                        if text and text.strip():
                            logger.info(f"✅ Sphinx离线语音识别成功: {text[:100]}...")
                            return text.strip()
                        else:
                            logger.warning("⚠️ Sphinx返回空结果")
                    except LookupError:
                        logger.warning("⚠️ Sphinx中文语言包未安装")
                        logger.info("💡 安装方法:")
                        logger.info("   Windows: pip install pocketsphinx")
                        logger.info("   Linux/Mac: pip install pocketsphinx")
                        logger.info("💡 中文语言包下载:")
                        logger.info("   https://github.com/wangzhe3224/Chinese_speech_recognition")
                        logger.info("   或使用 speech_recognition 的离线模型")
                    except Exception as sphinx_error:
                        error_msg = str(sphinx_error)
                        logger.warning(f"⚠️ Sphinx识别失败: {error_msg}")
                        logger.info("💡 提示: 离线语音识别需要安装 pocketsphinx 和中文语言模型")
                        logger.info("💡 如果无法安装，可以配置 SPEECH_RECOGNITION_TYPE=dashscope 使用在线识别")
                else:
                    logger.warning("⚠️ 无法读取音频数据，离线识别失败")
            
            # 方法2: 使用阿里云DashScope语音识别（仅内网，仅在配置为dashscope时使用）
            elif settings.SPEECH_RECOGNITION_TYPE == "dashscope" and DASHSCOPE_AVAILABLE:
                logger.info("🇨🇳 尝试使用阿里云Qwen-ASR实时语音识别模型...")
                try:
                    if not settings.MODEL_API_KEY:
                        logger.error("❌ DashScope API密钥未配置（MODEL_API_KEY），无法进行语音识别")
                        raise ValueError("MODEL_API_KEY未配置")
                    
                    api_endpoint = None
                    if getattr(settings, "USE_DASHSCOPE_VPC", False):
                        endpoint = getattr(settings, "DASHSCOPE_VPC_ENDPOINT", None)
                        if endpoint:
                            api_endpoint = endpoint
                            logger.info(f"✅ 使用VPC内网端点: {api_endpoint}")
                        else:
                            logger.warning("⚠️ USE_DASHSCOPE_VPC=True 但未配置 DASHSCOPE_VPC_ENDPOINT，将使用公网端点")
                    else:
                        logger.info("ℹ️ 使用DashScope公网端点")
                    
                    dashscope.api_key = settings.MODEL_API_KEY
                    logger.info("✅ DashScope API密钥已配置")

                    if not os.path.exists(wav_path):
                        logger.error(f"❌ 音频文件不存在: {wav_path}")
                        raise FileNotFoundError(f"音频文件不存在: {wav_path}")
                    
                    file_size = os.path.getsize(wav_path)
                    logger.info(f"📦 音频文件大小: {file_size} 字节 ({file_size/1024:.2f} KB)")
                    
                    if OmniRealtimeConversation is None or OmniRealtimeCallback is None or MultiModality is None or AudioFormat is None:
                        logger.warning("⚠️ 当前DashScope版本缺少Qwen-ASR实时所需组件，回退至HTTP识别接口")
                        fallback_text = self._dashscope_http_asr(wav_path, api_endpoint)
                        if fallback_text:
                            return fallback_text
                        raise ImportError("DashScope SDK不支持Qwen-ASR-Realtime，且HTTP识别失败")

                    logger.info("🎚️ 准备解码音频为PCM 16k单声道...")
                    pcm_data = self._decode_audio_to_pcm(wav_path)
                    if not pcm_data:
                        raise ValueError("解码后的PCM数据为空")
                    logger.info(f"🎛️ PCM数据长度: {len(pcm_data)} 字节")
                    if not pcm_data:
                        logger.error("❌ PCM数据为空，无法识别")
                        raise ValueError("PCM数据为空")

                    logger.info(f"🎛️ 已转换为PCM 16k单声道，样本数: {len(pcm_data) // 2}")

                    class _QwenAsrRealtimeCallback(OmniRealtimeCallback):
                        def __init__(self, log):
                            self.logger = log
                            self.transcript_segments: List[str] = []
                            self.partial_segments: List[str] = []
                            self.error: Optional[Any] = None
                            self.completed = threading.Event()

                        def on_open(self) -> None:
                            self.logger.debug("🔌 Qwen-ASR实时连接已建立")

                        def on_close(self, close_status_code, close_msg) -> None:
                            self.logger.debug(f"🔌 Qwen-ASR连接已关闭: {close_status_code}, {close_msg}")

                        def _extract_from_output(self, output: Any) -> List[str]:
                            texts: List[str] = []
                            if isinstance(output, list):
                                for item in output:
                                    if isinstance(item, dict):
                                        contents = item.get("content")
                                        if isinstance(contents, list):
                                            for content in contents:
                                                if isinstance(content, dict) and content.get("type") == "text":
                                                    text_value = content.get("text")
                                                    if isinstance(text_value, str) and text_value.strip():
                                                        texts.append(text_value.strip())
                            return texts

                        def on_event(self, message: str) -> None:
                            self.logger.debug(f"📨 Qwen-ASR事件: {message}")
                            try:
                                payload = json.loads(message)
                            except json.JSONDecodeError:
                                self.logger.warning(f"⚠️ 无法解析Qwen-ASR事件: {message}")
                                return

                            event_type = payload.get("type") or payload.get("event")
                            if not event_type:
                                return

                            if "failed" in event_type or payload.get("code") == "error":
                                self.error = payload
                                self.completed.set()
                                return

                            texts: List[str] = []

                            transcript = payload.get("transcript")
                            if isinstance(transcript, str) and transcript.strip():
                                texts.append(transcript.strip())

                            delta = payload.get("delta")
                            if isinstance(delta, dict):
                                for key in ("text", "content"):
                                    value = delta.get(key)
                                    if isinstance(value, str) and value.strip():
                                        texts.append(value.strip())

                            response = payload.get("response")
                            if isinstance(response, dict):
                                texts.extend(self._extract_from_output(response.get("output")))

                            output = payload.get("output")
                            if isinstance(output, list):
                                texts.extend(self._extract_from_output(output))

                            if event_type.endswith("delta"):
                                if texts:
                                    self.partial_segments.extend(texts)
                            elif event_type.endswith("completed"):
                                if not texts and self.partial_segments:
                                    texts = ["".join(self.partial_segments)]
                                if texts:
                                    self.transcript_segments.extend(texts)
                                self.completed.set()
                            if texts:
                                self.partial_segments.extend(texts)
                                return texts

                        def wait_for_result(self, timeout: float = 30.0) -> str:
                            finished = self.completed.wait(timeout)
                            if not finished:
                                raise TimeoutError("Qwen-ASR实时识别超时")
                            if self.error:
                                raise Exception(self.error)
                            if not self.transcript_segments and self.partial_segments:
                                self.transcript_segments.append("".join(self.partial_segments))
                            return " ".join(self.transcript_segments).strip()

                    callback = _QwenAsrRealtimeCallback(logger)
                    conversation = None
                    recognized_text = ""
                    try:
                        conversation = OmniRealtimeConversation(
                            model="qwen-asr-realtime",
                            callback=callback
                        )
                        conversation.connect()

                        update_kwargs: Dict[str, Any] = {
                            "output_modalities": [MultiModality.TEXT],
                            "input_audio_format": getattr(AudioFormat, "PCM_16000HZ_MONO_16BIT", None) or AudioFormat.PCM_16000HZ_MONO_16BIT,
                            "enable_turn_detection": False,
                        }

                        if TranscriptionParams:
                            try:
                                transcription_params = TranscriptionParams(
                                    language=settings.DEFAULT_LANGUAGE or "zh-CN",
                                    sample_rate=16000,
                                    input_audio_format="pcm"
                                )
                                update_kwargs["transcription_params"] = transcription_params
                            except Exception as param_error:
                                logger.warning(f"⚠️ 构造TranscriptionParams失败: {param_error}")

                        try:
                            conversation.update_session(**update_kwargs)
                        except TypeError as update_error:
                            logger.warning(f"⚠️ update_session参数不兼容: {update_error}，将移除transcription_params重试")
                            update_kwargs.pop("transcription_params", None)
                            conversation.update_session(**update_kwargs)

                        chunk_size = 6400
                        for start in range(0, len(pcm_data), chunk_size):
                            chunk = pcm_data[start:start + chunk_size]
                            if not chunk:
                                continue
                            audio_base64 = base64.b64encode(chunk).decode("utf-8")
                            conversation.append_audio(audio_base64)
                            time.sleep(0.02)

                        conversation.commit()
                        recognized_text = callback.wait_for_result(timeout=30.0)
                    finally:
                        if conversation is not None:
                            try:
                                conversation.close()
                            except Exception:
                                pass

                    if recognized_text:
                        logger.info(f"✅ Qwen-ASR实时语音识别成功: {recognized_text[:100]}...")
                        return recognized_text
                    else:
                        logger.warning("⚠️ Qwen-ASR实时识别返回空结果")
                except Exception as dashscope_error:
                    logger.error(f"❌ 阿里云语音识别异常: {str(dashscope_error)}", exc_info=True)
                    fallback_text = self._dashscope_http_asr(wav_path, api_endpoint)
                    if fallback_text:
                        return fallback_text
                    # 继续尝试其他方法
            
            # 方法3: 使用百度语音识别（如果配置了）
            elif settings.SPEECH_RECOGNITION_TYPE == "baidu" and settings.BAIDU_SPEECH_API_KEY:
                logger.info("🇨🇳 尝试使用百度语音识别API...")
                try:
                    # 百度语音识别需要token和API调用
                    # 这里需要安装baidu-aip库: pip install baidu-aip
                    try:
                        from aip import AipSpeech  # type: ignore
                    except ImportError:
                        logger.warning("⚠️ 百度语音识别SDK未安装（pip install baidu-aip）")
                        raise
                    
                    client = AipSpeech(
                        settings.BAIDU_SPEECH_APP_ID or '',
                        settings.BAIDU_SPEECH_API_KEY or '',
                        settings.BAIDU_SPEECH_SECRET_KEY or ''
                    )
                    # 读取音频文件
                    with open(wav_path, 'rb') as f:
                        audio_bytes = f.read()
                    
                    # 调用百度API
                    result = client.asr(audio_bytes, 'wav', 16000, {'dev_pid': 1537})  # 1537为中文普通话
                    
                    if result.get('err_no') == 0:
                        text = ''.join(result.get('result', [])).strip()
                        if text:
                            logger.info(f"✅ 百度语音识别成功: {text[:100]}...")
                            return text
                    else:
                        logger.error(f"❌ 百度语音识别失败: {result.get('err_msg', '未知错误')}")
                except ImportError:
                    # 已在try块中处理
                    pass
                except Exception as baidu_error:
                    logger.error(f"❌ 百度语音识别异常: {str(baidu_error)}", exc_info=True)
            
            # 如果所有方法都失败，返回空字符串（调用方会处理）
            logger.error("❌ 所有语音识别方法均失败")
            logger.error(f"   请检查: 1)SPEECH_RECOGNITION_TYPE={settings.SPEECH_RECOGNITION_TYPE}")
            logger.error(f"   2)MODEL_API_KEY={'已配置' if settings.MODEL_API_KEY else '❌未配置'}")
            logger.error(f"   3)文件格式: {os.path.splitext(file_path)[1] if file_path else 'N/A'}")
            logger.error(f"   4)网络连接和DashScope服务状态")
            return ""
            
        except Exception as e:
            logger.error(f"❌ 语音转文字过程发生异常: {str(e)}", error_type=type(e).__name__, exc_info=True)
            return ""
        finally:
            # 清理临时文件
            if wav_path and wav_path != file_path:
                try:
                    if os.path.exists(wav_path):
                        os.remove(wav_path)
                        logger.info(f"🗑️ 已清理临时文件: {wav_path}")
                except Exception as cleanup_error:
                    logger.warning(f"⚠️ 清理临时文件失败: {cleanup_error}")
    
    def _decode_audio_to_pcm(self, file_path: str, prefer_av: bool = False) -> bytes:
        """将任意音频解码为16kHz/16bit单声道PCM"""
        last_error: Optional[Exception] = None

        if not prefer_av:
            try:
                audio = AudioSegment.from_file(file_path, format=None)
                audio = audio.set_frame_rate(16000).set_channels(1).set_sample_width(2)
                pcm_data = audio.raw_data
                if not pcm_data:
                    raise ValueError("解码后的PCM数据为空")
                logger.info(f"🎛️ 通过pydub解码PCM成功，长度 {len(pcm_data)} 字节")
                return pcm_data
            except Exception as pydub_error:
                last_error = pydub_error
                logger.warning(f"⚠️ pydub解码失败: {pydub_error}")

        try:
            import av  # type: ignore
            from av.audio.resampler import AudioResampler  # type: ignore

            container = av.open(file_path)
            audio_stream = next((s for s in container.streams if s.type == "audio"), None)
            if audio_stream is None:
                raise ValueError("未找到音频流")

            resampler = AudioResampler(format="s16", layout="mono", rate=16000)
            pcm_chunks: List[bytes] = []

            for frame in container.decode(audio_stream):
                resampled_frames = resampler.resample(frame)
                if resampled_frames is None:
                    continue
                if not isinstance(resampled_frames, list):
                    resampled_frames = [resampled_frames]
                for resampled in resampled_frames:
                    plane = getattr(resampled, "planes", [None])[0]
                    if plane is not None and hasattr(plane, "to_bytes"):
                        pcm_chunks.append(plane.to_bytes())
                    else:
                        pcm_chunks.append(resampled.to_ndarray().tobytes())

            if hasattr(resampler, "flush"):
                flush_frames = resampler.flush()
                if flush_frames:
                    if not isinstance(flush_frames, list):
                        flush_frames = [flush_frames]
                    for resampled in flush_frames:
                        plane = getattr(resampled, "planes", [None])[0]
                        if plane is not None and hasattr(plane, "to_bytes"):
                            pcm_chunks.append(plane.to_bytes())
                        else:
                            pcm_chunks.append(resampled.to_ndarray().tobytes())

            container.close()

            if not pcm_chunks:
                raise ValueError("无法从音频中解码PCM数据")

            pcm_data = b"".join(pcm_chunks)
            logger.info(f"🎛️ 使用PyAV解码PCM成功，长度 {len(pcm_data)} 字节")
            return pcm_data
        except ImportError as av_missing:
            logger.error("❌ 未安装PyAV，无法解码音频。请运行 `pip install av`。")
            raise av_missing
        except Exception as av_error:
            logger.error(f"❌ PyAV解码失败: {av_error}", exc_info=True)
            if last_error:
                raise last_error
            raise av_error

    def _dashscope_http_asr(self, wav_path: str, api_endpoint: Optional[str]) -> Optional[str]:
        """使用DashScope通用HTTP接口进行语音识别（paraformer模型）"""
        try:
            with open(wav_path, 'rb') as f:
                audio_data = f.read()

            mime_type_map = {
                '.wav': 'audio/wav',
                '.webm': 'audio/webm',
                '.mp3': 'audio/mpeg',
                '.ogg': 'audio/ogg',
                '.m4a': 'audio/mp4',
                '.flac': 'audio/flac',
                '.aac': 'audio/aac',
                '.amr': 'audio/amr'
            }
            file_ext_for_api = os.path.splitext(wav_path)[1].lower()
            mime_type = mime_type_map.get(file_ext_for_api, 'audio/wav')

            base_url = api_endpoint.rstrip('/') if api_endpoint else 'https://dashscope.aliyuncs.com'
            api_url = f"{base_url}/api/v1/services/audio/asr/transcription"

            headers = {
                'Authorization': f'Bearer {settings.MODEL_API_KEY}',
                'Content-Type': 'application/json'
            }

            audio_base64 = base64.b64encode(audio_data).decode('utf-8')
            payload = {
                'model': 'paraformer-realtime-v2',
                'audio': f'data:{mime_type};base64,{audio_base64}'
            }

            response = requests.post(api_url, headers=headers, json=payload, timeout=30)
            if response.status_code != 200:
                logger.warning(f"⚠️ DashScope HTTP识别返回 {response.status_code}: {response.text[:200]}")
                return None

            result_data = response.json()
            logger.debug(f"📥 DashScope HTTP响应: {result_data}")

            text = None
            if isinstance(result_data, dict):
                output = result_data.get('output', {})
                if isinstance(output, dict):
                    text = output.get('text', '').strip()
                    if not text and 'sentences' in output:
                        sentences = output.get('sentences', [])
                        text_parts: List[str] = []
                        for sentence in sentences:
                            if isinstance(sentence, dict) and 'text' in sentence:
                                text_parts.append(sentence['text'])
                            elif isinstance(sentence, str):
                                text_parts.append(sentence)
                        if text_parts:
                            text = ' '.join(text_parts).strip()
                elif isinstance(output, str):
                    text = output.strip()
                elif 'text' in result_data:
                    text = str(result_data.get('text', '')).strip()

                if not text:
                    for key in ['text', 'result', 'transcription', 'content']:
                        if key in result_data:
                            value = str(result_data[key]).strip()
                            if value:
                                text = value
                                break

            if text:
                logger.info(f"✅ DashScope HTTP语音识别成功: {text[:100]}...")
                return text

            logger.warning("⚠️ DashScope HTTP识别返回空结果")
            return None
        except Exception as http_error:
            logger.error(f"❌ DashScope HTTP识别异常: {http_error}", exc_info=True)
            return None
    
    def _convert_to_wav(self, file_path: str) -> str:
        """转换音频文件为WAV格式"""
        try:
            # 如果已经是WAV格式，直接返回
            if file_path.lower().endswith('.wav'):
                logger.info(f"✅ 文件已是WAV格式，无需转换")
                return file_path
            
            logger.info(f"🔄 开始转换音频格式: {file_path}")
            
            try:
                audio = AudioSegment.from_file(file_path, format=None)
                logger.info(f"📊 音频信息: 时长={len(audio)/1000:.2f}秒, 采样率={audio.frame_rate}Hz, 声道数={audio.channels}")

                temp_wav = tempfile.NamedTemporaryFile(suffix='.wav', delete=False)
                temp_wav.close()
                
                audio.set_frame_rate(16000).set_channels(1).export(temp_wav.name, format="wav")
                
                if os.path.exists(temp_wav.name):
                    wav_size = os.path.getsize(temp_wav.name)
                    logger.info(f"✅ WAV转换成功，文件大小: {wav_size} 字节")
                    return temp_wav.name
                else:
                    logger.error(f"❌ WAV文件导出后不存在: {temp_wav.name}")
                    return file_path

            except Exception as load_error:
                error_msg = str(load_error)
                logger.error(f"❌ 使用pydub转换音频失败: {error_msg}")

                if "ffmpeg" in error_msg.lower() or "avconv" in error_msg.lower() or "winerror 2" in error_msg.lower():
                    logger.warning("⚠️ 未检测到ffmpeg，将尝试使用PyAV进行解码。也可安装ffmpeg以获得更好的兼容性。")

                try:
                    pcm_data = self._decode_audio_to_pcm(file_path, prefer_av=True)
                    temp_wav = tempfile.NamedTemporaryFile(suffix='.wav', delete=False)
                    temp_wav.close()
                    with wave.open(temp_wav.name, 'wb') as wav_writer:
                        wav_writer.setnchannels(1)
                        wav_writer.setsampwidth(2)
                        wav_writer.setframerate(16000)
                        wav_writer.writeframes(pcm_data)
                    wav_size = os.path.getsize(temp_wav.name)
                    logger.info(f"✅ 使用PyAV解码并生成WAV成功，文件大小: {wav_size} 字节")
                    return temp_wav.name
                except ImportError:
                    logger.error("❌ 未安装PyAV，无法转换音频格式。请运行 `pip install av` 或安装ffmpeg。")
                    return file_path
                except Exception as fallback_error:
                    logger.error(f"❌ 使用PyAV转换音频失败: {fallback_error}", exc_info=True)
                    return file_path
            
        except Exception as e:
            logger.error(f"❌ 音频格式转换失败: {str(e)}", exc_info=True)
            return file_path
    
    async def _process_pdf(self, file_path: str) -> Optional[str]:
        """处理PDF文件"""
        try:
            # 在线程池中运行PDF处理
            loop = asyncio.get_event_loop()
            text = await loop.run_in_executor(
                None,
                self._extract_text_from_pdf,
                file_path
            )
            
            if text and text.strip():
                logger.info("PDF文本提取成功", file_path=file_path, text_length=len(text))
                return text.strip()
            
            return None
            
        except Exception as e:
            logger.error("PDF处理失败", error=str(e), file_path=file_path)
            return None
    
    def _extract_text_from_pdf(self, file_path: str) -> str:
        """从PDF中提取文字"""
        try:
            import PyPDF2
            
            text = ""
            with open(file_path, 'rb') as file:
                pdf_reader = PyPDF2.PdfReader(file)
                
                # 提取前几页的文本（避免处理过大的PDF）
                max_pages = min(5, len(pdf_reader.pages))
                
                for page_num in range(max_pages):
                    page = pdf_reader.pages[page_num]
                    text += page.extract_text() + "\n"
            
            return text
            
        except Exception as e:
            logger.error("PDF文本提取失败", error=str(e))
            return ""
    
    async def get_file_info(self, file_path: str) -> Dict[str, Any]:
        """获取文件信息"""
        try:
            if not os.path.exists(file_path):
                return {}
            
            stat = os.stat(file_path)
            
            return {
                "file_path": file_path,
                "file_name": os.path.basename(file_path),
                "file_size": stat.st_size,
                "created_at": stat.st_ctime,
                "modified_at": stat.st_mtime
            }
            
        except Exception as e:
            logger.error("获取文件信息失败", error=str(e))
            return {}
    
    async def delete_file(self, file_path: str) -> bool:
        """删除文件"""
        try:
            if os.path.exists(file_path):
                os.remove(file_path)
                logger.info("文件删除成功", file_path=file_path)
                return True
            return False
            
        except Exception as e:
            logger.error("文件删除失败", error=str(e), file_path=file_path)
            return False
    
    async def cleanup_old_files(self, days: int = 7):
        """清理旧文件"""
        try:
            import time
            current_time = time.time()
            cutoff_time = current_time - (days * 24 * 60 * 60)
            
            deleted_count = 0
            
            for root, dirs, files in os.walk(self.upload_path):
                for file in files:
                    file_path = os.path.join(root, file)
                    try:
                        if os.path.getctime(file_path) < cutoff_time:
                            os.remove(file_path)
                            deleted_count += 1
                    except Exception as e:
                        logger.warning("删除旧文件失败", file_path=file_path, error=str(e))
            
            logger.info("清理旧文件完成", deleted_count=deleted_count, days=days)
            return deleted_count
            
        except Exception as e:
            logger.error("清理旧文件失败", error=str(e))
            return 0
    
    async def process_multiple_files(
        self,
        saved_files: List[Dict[str, Any]],
        user_message: str = ""
    ) -> Dict[str, Any]:
        """
        处理多个文件并提取内容
        返回: {
            'image_files': [...],  # 图片文件信息
            'audio_files': [...],  # 音频文件信息
            'document_files': [...],  # 文档文件信息
            'document_excerpts': [...],  # 所有文档的提取内容
            'file_descriptions': {...},  # 文件描述信息
        }
        """
        import logging
        logger = logging.getLogger(__name__)
        
        image_files = []
        audio_files = []
        document_files = []
        document_excerpts = []
        file_descriptions = {}
        
        for file_info in saved_files:
            file = file_info.get('file')
            file_path = file_info.get('absolute_path')
            if not file or not file_path:
                continue
            
            content_type = file.content_type
            filename = file.filename
            
            try:
                if content_type.startswith('image/'):
                    image_files.append({
                        'file': file,
                        'path': file_path,
                        'filename': filename,
                        'type': content_type
                    })
                    file_descriptions[filename] = f"图片: {filename}"
                    
                elif content_type.startswith('audio/'):
                    audio_files.append({
                        'file': file,
                        'path': file_path,
                        'filename': filename,
                        'type': content_type
                    })
                    file_descriptions[filename] = f"语音: {filename}"
                    
                    # 尝试提取音频文本（如果没有用户消息或消息是默认的）
                    if not user_message or user_message.strip() in ["这是一段语音消息", "发送了一段语音消息", "[语音消息]"]:
                        try:
                            audio_text = await self._process_audio(str(file_path))
                            if audio_text and audio_text.strip():
                                file_descriptions[filename] += f" (识别内容: {audio_text[:50]}...)"
                                logger.info(f"✅ 音频识别成功: {filename}, 内容: {audio_text[:50]}")
                        except Exception as audio_error:
                            logger.warning(f"⚠️ 音频识别失败 ({filename}): {audio_error}")
                    
                elif content_type == 'application/pdf' or content_type.startswith('text/'):
                    document_files.append({
                        'file': file,
                        'path': file_path,
                        'filename': filename,
                        'type': content_type,
                        'content': file_info.get('content', b'')
                    })
                    file_descriptions[filename] = f"{'PDF' if content_type == 'application/pdf' else '文本'}文件: {filename}"
                    
                    # 提取文档内容
                    try:
                        if content_type == 'application/pdf':
                            pdf_text = await self._process_pdf(str(file_path))
                            if pdf_text and pdf_text.strip():
                                document_excerpts.append({
                                    'filename': filename,
                                    'content': pdf_text.strip(),
                                    'type': 'pdf'
                                })
                                logger.info(f"✅ PDF内容提取成功: {filename}, 长度: {len(pdf_text)}")
                        elif content_type.startswith('text/'):
                            content = file_info.get('content', b'')
                            if content:
                                try:
                                    text_content = content.decode('utf-8', errors='ignore').strip()
                                    if text_content:
                                        document_excerpts.append({
                                            'filename': filename,
                                            'content': text_content,
                                            'type': 'text'
                                        })
                                        logger.info(f"✅ 文本文件内容提取成功: {filename}, 长度: {len(text_content)}")
                                except Exception as text_error:
                                    logger.warning(f"⚠️ 文本文件解码失败 ({filename}): {text_error}")
                    except Exception as doc_error:
                        logger.warning(f"⚠️ 文档内容提取失败 ({filename}): {doc_error}")
                else:
                    # 其他文件类型
                    file_descriptions[filename] = f"文件: {filename}"
                    
            except Exception as e:
                logger.error(f"❌ 处理文件失败 ({filename}): {e}", exc_info=True)
        
        # 合并所有文档摘要
        combined_excerpt = ""
        if document_excerpts:
            excerpt_parts = []
            for excerpt in document_excerpts:
                excerpt_parts.append(f"文件「{excerpt['filename']}」的内容：\n{excerpt['content'][:1000]}")
            combined_excerpt = "\n\n".join(excerpt_parts)
            # 限制总长度
            max_total = 3000
            if len(combined_excerpt) > max_total:
                combined_excerpt = combined_excerpt[:max_total] + "..."
        
        return {
            'image_files': image_files,
            'audio_files': audio_files,
            'document_files': document_files,
            'document_excerpts': document_excerpts,
            'combined_excerpt': combined_excerpt,
            'file_descriptions': file_descriptions,
            'total_files': len(saved_files)
        }
    
    async def generate_ai_response_for_files(
        self,
        file_analysis: Dict[str, Any],
        user_message: str = "",
        conversation_history: str = "",
        kb_context: str = ""
    ) -> Dict[str, Any]:
        """
        基于文件分析结果生成AI回复
        返回: {
            'response': str,  # AI回复内容
            'processing_time': float,  # 处理时间
            'used_vision_model': bool,  # 是否使用了视觉模型
        }
        """
        import logging
        import time
        from app.core.model_manager import get_llm, get_vision_llm
        
        logger = logging.getLogger(__name__)
        start_time = time.time()
        
        image_files = file_analysis.get('image_files', [])
        audio_files = file_analysis.get('audio_files', [])
        document_files = file_analysis.get('document_files', [])
        combined_excerpt = file_analysis.get('combined_excerpt', '')
        file_descriptions = file_analysis.get('file_descriptions', {})
        
        ai_response = None
        used_vision_model = False
        
        try:
            # 情况1: 有图片文件，使用视觉模型处理
            if image_files:
                try:
                    vision_llm = get_vision_llm()
                    used_vision_model = True
                    
                    # 判断用户是否有具体问题
                    default_prompts = ["请帮我看看这张图片", "查看图片", "分析图片", "请查看这个文件", "请帮我看看这"]
                    has_specific_question = (user_message and 
                                           user_message.strip() and 
                                           user_message.strip() not in default_prompts and
                                           len(user_message.strip()) > 3)
                    
                    if len(image_files) > 1:
                        # 多张图片处理
                        logger.info(f"📷 处理多张图片（共{len(image_files)}张）")
                        image_descriptions = []
                        all_ocr_texts = []
                        
                        for idx, img_info in enumerate(image_files):
                            img_path = img_info['path']
                            filename = img_info['filename']
                            logger.info(f"  处理图片{idx+1}/{len(image_files)}: {filename}")
                            
                            try:
                                if has_specific_question:
                                    img_desc = vision_llm.analyze_image(str(img_path), user_question=user_message)
                                    image_descriptions.append(f"图片{idx+1}（{filename}）: {img_desc}")
                                else:
                                    desc = vision_llm.describe_image(str(img_path))
                                    ocr = vision_llm.ocr_image(str(img_path))
                                    image_descriptions.append(f"图片{idx+1}（{filename}）: {desc}")
                                    if ocr and ocr.strip() and "未检测到文字" not in ocr and "没有文字" not in ocr and "无法识别" not in ocr:
                                        all_ocr_texts.append(f"图片{idx+1}中的文字: {ocr}")
                            except Exception as img_error:
                                logger.error(f"❌ 处理图片{idx+1}失败: {img_error}")
                                image_descriptions.append(f"图片{idx+1}（{filename}）: 处理失败")
                        
                        # 合并分析结果
                        combined_desc = "\n\n".join(image_descriptions)
                        if all_ocr_texts:
                            combined_desc += "\n\n" + "\n\n".join(all_ocr_texts)
                        
                        # 调用LLM生成回复
                        if has_specific_question:
                            analysis_prompt = f"""基于以下{len(image_files)}张图片的分析结果，回答用户的问题。

图片分析结果：
{combined_desc}

用户问题：{user_message}

请根据上述图片分析结果，详细回答用户的问题。如果图片分析结果与问题相关，请重点说明。请用友好、专业的语气回答。如果问题与图片内容不直接相关，也请基于图片内容给出相关的回答或建议。"""
                        else:
                            analysis_prompt = f"""以下是{len(image_files)}张图片的详细分析结果：

{combined_desc}

请基于这些图片分析结果，给出专业的综合分析和建议。如果有多张图片，请对比分析它们的异同点、共同主题或关联性。请用友好、专业的语气，详细描述图片内容，并提供有价值的见解和建议。"""
                        
                        llm = get_llm()
                        ai_response = llm._call(analysis_prompt)
                        
                    else:
                        # 单张图片处理
                        img_path = image_files[0]['path']
                        if has_specific_question:
                            ai_response = vision_llm.analyze_image(str(img_path), user_question=user_message)
                        else:
                            description = vision_llm.describe_image(str(img_path))
                            ocr_text = vision_llm.ocr_image(str(img_path))
                            if "未检测到文字" in ocr_text or "没有文字" in ocr_text or "无法识别" in ocr_text:
                                ai_response = f"📷 图片描述：{description}\n\n📝 图片中未检测到文字内容。"
                            else:
                                ai_response = f"📷 图片描述：{description}\n\n📝 图片中的文字内容：{ocr_text}"
                    
                    # 确保响应不为空
                    if not ai_response or not isinstance(ai_response, str) or not ai_response.strip():
                        logger.warning("⚠️ 视觉模型返回空响应")
                        ai_response = f"我收到了您上传的{len(image_files)}张图片，但分析过程中出现了问题。请尝试重新上传或描述您的问题。"
                    
                    logger.info(f"✅ 图片处理完成，响应长度: {len(ai_response) if ai_response else 0}")
                    
                except Exception as vision_error:
                    logger.error(f"❌ 视觉模型调用失败: {vision_error}", exc_info=True)
                    # 降级到文本模型处理
                    used_vision_model = False
                    ai_response = None
            
            # 情况2: 没有图片或视觉模型失败，使用文本模型处理（音频、文档等）
            if not ai_response or not used_vision_model:
                llm = get_llm()
                
                # 构建prompt
                prompt_parts = []
                
                # 添加对话历史
                if conversation_history:
                    prompt_parts.append(f"以下是本次对话的历史记录：\n{conversation_history}\n")
                    prompt_parts.append("请基于对话历史来理解和回答当前问题。")
                
                # 添加知识库上下文
                if kb_context:
                    prompt_parts.append(f"\n基于以下知识库信息回答用户问题：\n{kb_context}\n")
                
                # 添加文件描述和内容
                if image_files and not used_vision_model:
                    # 视觉模型失败，降级处理
                    image_names = [f['filename'] for f in image_files]
                    prompt_parts.append(f"\n用户上传了{len(image_files)}张图片：{', '.join(image_names[:3])}{'等' if len(image_files) > 3 else ''}")
                
                if audio_files:
                    audio_names = [f['filename'] for f in audio_files]
                    prompt_parts.append(f"\n用户上传了{len(audio_files)}段语音消息：{', '.join(audio_names[:2])}{'等' if len(audio_files) > 2 else ''}")
                
                if document_files:
                    doc_names = [f['filename'] for f in document_files]
                    prompt_parts.append(f"\n用户上传了{len(document_files)}个文档：{', '.join(doc_names[:3])}{'等' if len(document_files) > 3 else ''}")
                    
                    if combined_excerpt:
                        prompt_parts.append("\n以下是文档内容摘录：")
                        prompt_parts.append(combined_excerpt)
                
                # 添加用户消息
                if user_message and user_message.strip():
                    prompt_parts.append(f"\n用户问题：{user_message}")
                    prompt_parts.append("\n请根据上述文件内容和用户问题，给出专业、详细的回答。")
                else:
                    prompt_parts.append("\n用户没有提供具体问题，请主动分析文件内容并给出有用的信息和建议。")
                    if combined_excerpt:
                        prompt_parts.append("\n请基于文档内容，主动分析主要信息、关键点、核心内容，并给出有价值的见解、总结和建议。")
                    else:
                        prompt_parts.append("\n请基于文件名和文件类型，给出专业、友好的回复，询问用户是否需要特定的帮助。")
                
                prompt_parts.append("\n请用友好、专业的语气回答。")
                
                base_prompt = "\n".join(prompt_parts)
                logger.info(f"调用文本模型，prompt长度: {len(base_prompt)}")
                
                try:
                    ai_response = llm._call(base_prompt)
                except Exception as llm_error:
                    logger.error(f"❌ 文本模型调用失败: {llm_error}", exc_info=True)
                    ai_response = None
            
            # 确保响应不为空
            if not ai_response or not isinstance(ai_response, str) or not ai_response.strip():
                logger.warning("⚠️ AI响应为空，使用fallback")
                file_type_desc = []
                if image_files:
                    file_type_desc.append(f"{len(image_files)}张图片")
                if audio_files:
                    file_type_desc.append(f"{len(audio_files)}段语音")
                if document_files:
                    file_type_desc.append(f"{len(document_files)}个文档")
                
                file_desc_str = "、".join(file_type_desc) if file_type_desc else "文件"
                if user_message and user_message.strip():
                    ai_response = f"您好！我收到了您上传的{file_desc_str}。关于您的问题\"{user_message}\"，我暂时无法提供详细回答。请稍后重试或提供更多信息。"
                else:
                    ai_response = f"您好！我收到了您上传的{file_desc_str}。请问有什么可以帮助您的吗？您可以描述文件的主要内容或您的问题，我会尽力为您提供帮助。"
            
            # 确保响应是字符串
            if hasattr(ai_response, 'content'):
                ai_response = ai_response.content
            elif isinstance(ai_response, dict):
                ai_response = ai_response.get('content', str(ai_response))
            elif not isinstance(ai_response, str):
                ai_response = str(ai_response)
            
            processing_time = time.time() - start_time
            
            return {
                'response': ai_response.strip(),
                'processing_time': processing_time,
                'used_vision_model': used_vision_model
            }
            
        except Exception as e:
            logger.error(f"❌ 生成AI回复失败: {e}", exc_info=True)
            processing_time = time.time() - start_time
            
            # 返回fallback响应
            file_count = file_analysis.get('total_files', 0)
            fallback_response = f"您好！我收到了您上传的{file_count}个文件，但由于技术问题暂时无法处理。请稍后重试或联系客服。"
            
            return {
                'response': fallback_response,
                'processing_time': processing_time,
                'used_vision_model': False
            }