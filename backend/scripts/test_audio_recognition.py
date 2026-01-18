#!/usr/bin/env python3
"""
音频识别功能测试脚本
用于诊断音频识别问题
"""
import os
import sys
import asyncio
from pathlib import Path

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent))

from app.core.config import settings
from app.services.multimodal_service import MultimodalService
from app.core.redis_client import RedisClient
from sqlalchemy.ext.asyncio import AsyncSession


async def test_audio_recognition(audio_file_path: str):
    """测试音频识别功能"""
    print("=" * 60)
    print("🎤 音频识别功能诊断")
    print("=" * 60)
    
    # 1. 检查配置
    print("\n1️⃣ 检查配置:")
    print(f"   SPEECH_RECOGNITION_TYPE: {settings.SPEECH_RECOGNITION_TYPE}")
    print(f"   MODEL_API_KEY: {'✅ 已配置' if settings.MODEL_API_KEY else '❌ 未配置'}")
    if settings.MODEL_API_KEY:
        print(f"   API密钥前6位: {settings.MODEL_API_KEY[:6]}...")
    
    # 2. 检查文件
    print("\n2️⃣ 检查音频文件:")
    if not os.path.exists(audio_file_path):
        print(f"   ❌ 文件不存在: {audio_file_path}")
        return
    print(f"   ✅ 文件存在: {audio_file_path}")
    file_size = os.path.getsize(audio_file_path)
    print(f"   文件大小: {file_size} 字节 ({file_size/1024:.2f} KB)")
    
    file_ext = os.path.splitext(audio_file_path)[1].lower()
    print(f"   文件格式: {file_ext}")
    
    # 3. 检查依赖
    print("\n3️⃣ 检查依赖:")
    try:
        import dashscope
        print("   ✅ dashscope 已安装")
        try:
            from dashscope import audio as dashscope_audio_module
            print("   ✅ dashscope.audio 模块可用")
        except ImportError:
            print("   ⚠️ dashscope.audio 模块不可用（将使用HTTP API）")
    except ImportError:
        print("   ❌ dashscope 未安装，请运行: pip install dashscope")
        return
    
    # 4. 尝试识别
    print("\n4️⃣ 尝试语音识别:")
    try:
        # 创建临时数据库会话（测试用）
        from app.core.database import get_async_session
        async_session = get_async_session()
        
        async with async_session() as session:
            redis_client = RedisClient()
            multimodal_service = MultimodalService(session, redis_client)
            
            print(f"   开始识别: {audio_file_path}")
            result = await multimodal_service.process_audio(audio_file_path)
            
            if result and result.strip():
                print(f"   ✅ 识别成功!")
                print(f"   识别内容: {result}")
            else:
                print(f"   ❌ 识别失败: 返回结果为空")
                print(f"   可能原因:")
                print(f"   1. 音频质量不佳或时长过短")
                print(f"   2. 网络连接问题")
                print(f"   3. DashScope API密钥无效")
                print(f"   4. 文件格式不支持")
    except Exception as e:
        print(f"   ❌ 识别过程出错: {str(e)}")
        print(f"   异常类型: {type(e).__name__}")
        import traceback
        traceback.print_exc()
    
    print("\n" + "=" * 60)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python test_audio_recognition.py <音频文件路径>")
        print("示例: python test_audio_recognition.py uploads/audio/test.webm")
        sys.exit(1)
    
    audio_path = sys.argv[1]
    asyncio.run(test_audio_recognition(audio_path))

