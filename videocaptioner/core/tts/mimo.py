"""Mimo TTS 实现

Mimo 是一个提供中文 TTS 服务的 API，支持多种音色和自定义提示词。
API 文档: 参考 ref_tts.py 中的示例代码
"""

import base64
from typing import List

from openai import OpenAI

from videocaptioner.core.tts.base import BaseTTS
from videocaptioner.core.tts.tts_data import TTSConfig, TTSDataSeg
from videocaptioner.core.utils.logger import setup_logger

logger = setup_logger("tts.mimo")


class MimoTTS(BaseTTS):
    """Mimo TTS API 实现

    支持中文 TTS 服务，提供多种音色和自定义提示词风格。
    """

    # 预定义音色
    VOICES = {
        "冰糖": "冰糖",
        "茉莉": "茉莉",
        "苏打": "苏打",
        "白桦": "白桦",
    }

    # 预定义提示词模板
    PROMPT_TEMPLATES = {
        "natural": "Natural and conversational voice with clear pronunciation.",
        "professional": "Professional and formal tone, suitable for business presentations.",
        "friendly": "Warm and friendly tone, like talking to a friend.",
        "storyteller": "Expressive and engaging, perfect for storytelling.",
        "news": "Clear and authoritative, like a news anchor.",
        "casual": "Relaxed and informal, everyday conversation style.",
        "excited": "Bright, bouncy, slightly sing-song tone — like bursting with good news.",
    }

    def __init__(self, config: TTSConfig):
        """初始化

        Args:
            config: TTS 配置
                - api_key: API 密钥（必需）
                - base_url: API 基础地址（必需，默认使用 https://api.xiaomimimo.com/v1）
                - voice: 音色选择 (冰糖, 茉莉, 苏打, 白桦)
                - custom_prompt: 自定义提示词（可选）
        """
        super().__init__(config)

        # 验证必需参数
        if not config.api_key:
            raise ValueError("API key is required for Mimo TTS")
        if not config.base_url:
            config.base_url = "https://api.xiaomimimo.com/v1"

        # 默认音色
        if not config.voice:
            config.voice = "冰糖"

        # 初始化 OpenAI 客户端
        self.client = OpenAI(
            api_key=config.api_key,
            base_url=config.base_url,
        )

    def _synthesize(self, segment: TTSDataSeg, output_path: str) -> None:
        """合成语音的核心实现

        Args:
            segment: TTS 数据段
            output_path: 输出音频路径
        """
        # 构建提示词
        prompt = self._build_prompt()

        # 音色选择
        voice_to_use = segment.voice or self.config.voice or "冰糖"

        logger.debug(
            f"调用 Mimo TTS API: {segment.text[:50]}... (voice={voice_to_use})"
        )

        # 调用 API（参考 ref_tts.py 的方式）
        completion = self.client.chat.completions.create(
            model="mimo-v2.5-tts",
            messages=[
                {
                    "role": "user",
                    "content": prompt,
                },
                {
                    "role": "assistant",
                    "content": segment.text,
                },
            ],
            audio={
                "format": "wav",
                "voice": voice_to_use,
            },
        )

        # 解码并保存音频
        audio_bytes = base64.b64decode(completion.choices[0].message.audio.data)
        with open(output_path, "wb") as f:
            f.write(audio_bytes)

        logger.debug(f"TTS success: {output_path}")

        # 更新 segment
        segment.audio_path = output_path
        segment.voice = voice_to_use

    def _build_prompt(self) -> str:
        """构建提示词

        Returns:
            提示词字符串
        """
        # 如果配置中有自定义提示词，直接使用
        if self.config.custom_prompt:
            return self.config.custom_prompt

        # 使用默认提示词
        return self.PROMPT_TEMPLATES["natural"]

    @staticmethod
    def get_available_voices() -> List[str]:
        """获取可用音色列表

        Returns:
            音色列表
        """
        return list(MimoTTS.VOICES.keys())

    @staticmethod
    def get_prompt_templates() -> dict:
        """获取预定义提示词模板

        Returns:
            提示词模板字典
        """
        return MimoTTS.PROMPT_TEMPLATES.copy()
